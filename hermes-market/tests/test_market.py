"""Offline fixtures test behavior, never market performance or live prices."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import market

NOW = pd.Timestamp('2026-11-28T12:00:00Z')


@pytest.fixture
def bars():
    index = pd.date_range(end='2026-11-27', periods=100, freq='D', tz='UTC')
    price = np.arange(100, dtype=float) + 100
    return pd.DataFrame({'Open': price, 'High': price + 1, 'Low': price - 1,
                         'Close': price + .3, 'Volume': np.full(100, 1000.)}, index=index)


def test_validation_retains_closed_bars_and_utc(bars):
    result = market.validate_bars(bars, NOW, 'crypto')
    assert len(result) == 100
    assert str(result.index.tz) == 'UTC'
    assert result.attrs['dropped_forming'] == 0


def test_crypto_drops_forming_day(bars):
    bars.index = bars.index + pd.Timedelta(days=1)
    result = market.validate_bars(bars, NOW, 'crypto')
    assert len(result) == 99
    assert result.index[-1].date().isoformat() == '2026-11-27'
    assert result.attrs['dropped_forming'] == 1


def test_equity_uses_exchange_local_session_date(bars):
    bars.index = bars.index.tz_localize(None).tz_localize('Asia/Jakarta')
    result = market.validate_bars(bars, pd.Timestamp('2026-11-27T18:00:00Z'), 'stock')
    assert len(result) == 100
    assert result.attrs['latest_session_date'] == '2026-11-27'
    assert result.index[-1].isoformat() == '2026-11-26T17:00:00+00:00'


def test_equity_conservatively_excludes_today_even_after_close(bars):
    result = market.validate_bars(bars, pd.Timestamp('2026-11-27T23:00:00Z'), 'stock')
    assert len(result) == 99


@pytest.mark.parametrize('problem', ['nan', 'inf', 'negative', 'bad_high', 'negative_volume',
                                    'duplicate', 'unordered', 'naive', 'future', 'missing', 'short', 'boolean'])
def test_bad_market_data_rejected(bars, problem):
    if problem == 'nan': bars.iloc[-1, 3] = np.nan
    elif problem == 'inf': bars.iloc[-1, 3] = np.inf
    elif problem == 'negative': bars.iloc[-1, 0] = -1
    elif problem == 'bad_high': bars.iloc[-1, 1] = .5
    elif problem == 'negative_volume': bars.iloc[-1, 4] = -1
    elif problem == 'duplicate': bars = pd.concat([bars, bars.iloc[-1:]])
    elif problem == 'unordered': bars = bars.iloc[::-1]
    elif problem == 'naive': bars.index = bars.index.tz_localize(None)
    elif problem == 'future': bars.index = bars.index + pd.Timedelta(days=3)
    elif problem == 'missing': bars = bars.drop(columns='High')
    elif problem == 'short': bars = bars.iloc[-30:]
    elif problem == 'boolean': bars['Volume'] = True
    with pytest.raises(ValueError):
        market.validate_bars(bars, NOW, 'crypto')


def test_naive_clock_rejected(bars):
    with pytest.raises(ValueError):
        market.validate_bars(bars, NOW.tz_localize(None), 'crypto')


def test_indicators_match_reference_and_do_not_mutate(bars):
    result = market.add_indicators(bars)
    assert 'EMA20' not in bars
    expected = bars.Close.ewm(span=20, adjust=False, min_periods=20).mean().iloc[-1]
    assert result.EMA20.iloc[-1] == pytest.approx(expected)
    assert result.RSI14.iloc[-1] == pytest.approx(100.)
    assert result.ATR14.iloc[-1] == pytest.approx(2.)
    assert all(np.isfinite(result.iloc[-1][['EMA20', 'EMA50', 'RSI14', 'ATR14']]))


def test_fresh_data_is_descriptive_not_a_trade(bars):
    enriched = market.add_indicators(market.validate_bars(bars, NOW, 'crypto'))
    result = market.describe(enriched, NOW, 'crypto')
    assert result['status'] == 'DESCRIPTIVE'
    assert result['trend'] == 'up'
    assert result['support_20bars'] <= result['resistance_20bars']
    assert result['trading_enabled'] is False
    assert result['latest_session_date'] == '2026-11-27'


@pytest.mark.parametrize('kind,days', [('crypto', 3), ('stock', 8)])
def test_stale_data_waits(bars, kind, days):
    enriched = market.add_indicators(market.validate_bars(bars, NOW, kind))
    result = market.describe(enriched, NOW + pd.Timedelta(days=days), kind)
    assert result['status'] == 'WAIT'
    assert 'stale_daily_data' in result['warnings']


def test_crypto_missing_days_waits(bars):
    bars = bars.drop(bars.index[-10])
    result = market.describe(market.add_indicators(market.validate_bars(bars, NOW, 'crypto')), NOW, 'crypto')
    assert result['status'] == 'WAIT'
    assert 'missing_daily_crypto_bars' in result['warnings']


def test_stock_fundamental_failure_is_explicit():
    class OfflineTicker:
        def get_info(self): raise TimeoutError('external endpoint failed')
    result = market.stock_fundamentals(OfflineTicker(), NOW, expected_symbol='TEST')
    assert result['status'] == 'unavailable'
    assert result['facts'] == {}
    assert result['retrieved_at_utc'] == NOW.isoformat()


def test_stock_fundamental_facts_keep_date_and_currency():
    class FixtureTicker:
        def get_info(self):
            return {'symbol': 'TEST', 'currency': 'IDR', 'financialCurrency': 'IDR',
                    'totalRevenue': 1000, 'trailingPE': float('nan'), 'mostRecentQuarter': 1788134400}
    result = market.stock_fundamentals(FixtureTicker(), NOW, expected_symbol='TEST')
    assert result['status'] == 'available'
    assert result['facts']['totalRevenue'] == 1000
    assert result['facts']['trailingPE'] is None
    assert result['facts']['financialCurrency'] == 'IDR'
    assert result['facts']['mostRecentQuarter'] == 1788134400
    json.dumps(result, allow_nan=False)


def test_crypto_fundamentals_do_not_guess_coin_identity():
    calls = []
    def get(*args, **kwargs):
        calls.append(args)
        raise AssertionError('must not fetch without explicit id')
    result = market.crypto_fundamentals(None, 'BTC', NOW, get=get)
    assert result['status'] == 'not_requested'
    assert not calls


def test_crypto_fundamentals_reject_wrong_symbol():
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'id': 'bitcoin', 'symbol': 'eth', 'market_data': {}}
    result = market.crypto_fundamentals('bitcoin', 'BTC', NOW, get=lambda *a, **k: Response())
    assert result['status'] == 'unavailable'
    assert result['reason'] == 'coin_identity_mismatch'
    assert result['facts'] == {}


def test_crypto_fundamentals_extract_sourced_facts():
    class Response:
        def raise_for_status(self): pass
        def json(self):
            return {'id': 'bitcoin', 'symbol': 'btc', 'name': 'Bitcoin', 'last_updated': NOW.isoformat(),
                    'market_data': {'market_cap': {'usd': 123}, 'circulating_supply': 19},
                    'links': {'homepage': ['https://bitcoin.org/']}}
    result = market.crypto_fundamentals('bitcoin', 'BTC', NOW, get=lambda *a, **k: Response())
    assert result['status'] == 'available'
    assert result['facts']['market_cap_usd'] == 123
    assert result['provider_updated_at'] == NOW.isoformat()
    assert result['source'].endswith('/bitcoin')


@pytest.mark.parametrize('metrics', [None, {}, {'market_cap': {'usd': float('nan')}},
                                    {'circulating_supply': None}, {'market_cap': {'usd': '123'}}])
def test_empty_crypto_metrics_are_not_available(metrics):
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'id': 'bitcoin', 'symbol': 'btc', 'market_data': metrics}
    result = market.crypto_fundamentals('bitcoin', 'BTC', NOW, get=lambda *a, **k: Response())
    assert result['status'] == 'partial'
    assert result['reason'] == 'empty_market_metrics'
    assert result['facts'].get('market_cap_usd') is None


def test_empty_crypto_fundamentals_warn_in_saved_report(bars, tmp_path, monkeypatch):
    class Response:
        def raise_for_status(self): pass
        def json(self): return {'id': 'bitcoin', 'symbol': 'btc'}
    monkeypatch.setattr(market.requests, 'get', lambda *a, **k: Response())
    monkeypatch.setattr(market, 'collect_crypto', lambda *a: (bars.copy(), {
        'provider': 'offline_test_fixture', 'source': 'fixture://unit-test-only', 'currency': 'USD'}))
    report = market.run_analysis('crypto', 'BTC/USD', coin_id='bitcoin', output_root=tmp_path, now=NOW)
    persisted = json.loads(Path(report['artifacts']['report']).read_text(encoding='utf-8'))
    assert persisted['fundamentals']['status'] == 'partial'
    assert 'fundamentals_unavailable' in persisted['warnings']


@pytest.mark.parametrize('actual', ['OTHER', None])
def test_stock_fundamentals_reject_mismatched_or_missing_identity(actual):
    class FixtureTicker:
        def get_info(self): return {'symbol': actual, 'totalRevenue': 123, 'currency': 'USD'}
    result = market.stock_fundamentals(FixtureTicker(), NOW, expected_symbol='TEST')
    assert result['status'] == 'unavailable'
    assert result['reason'] == 'stock_identity_mismatch'
    assert result['facts'] == {}


def test_equity_rejects_multiple_bars_per_local_session(bars):
    bars.index = pd.date_range(end='2026-11-27T12:00', periods=100, freq='12h', tz='Asia/Jakarta')
    with pytest.raises(ValueError, match='daily equity bar'):
        market.validate_bars(bars, NOW, 'stock')


def test_symbols_and_safe_filename():
    assert market.safe_name('BTC/USD') == 'BTC-USD'
    assert '/' not in market.safe_name('../../evil')
    for bad in ['BTC/USDT:USDT', '../BTC/USD', 'BTC/USD;touch', '']:
        with pytest.raises(ValueError): market.validate_symbol('crypto', bad)
    for bad in ['../AAPL', 'AAPL;cmd', '']:
        with pytest.raises(ValueError): market.validate_symbol('stock', bad)
    assert market.validate_symbol('stock', 'bbca.jk') == 'BBCA.JK'


def test_report_artifacts_are_real_unique_and_consistent(bars, tmp_path, monkeypatch):
    meta = {'provider': 'offline_test_fixture', 'currency': 'USD',
            'source': 'fixture://unit-test-only', 'fundamentals': {'status': 'unavailable', 'facts': {}}}
    monkeypatch.setattr(market, 'collect_stock', lambda symbol, limit: (bars.copy(), meta.copy()))
    result = market.run_analysis('stock', 'TEST', output_root=tmp_path, now=NOW)
    report_path = Path(result['artifacts']['report'])
    report = json.loads(report_path.read_text(encoding='utf-8'))
    assert report['trading_enabled'] is False
    assert report['source'] == 'fixture://unit-test-only'
    assert report['technical']['trading_enabled'] is False
    assert report['fundamentals']['status'] == 'unavailable'
    assert 'fundamentals_unavailable' in report['warnings']
    csv = pd.read_csv(report['artifacts']['candles'])
    assert len(csv) == report['candle_count']
    assert csv.Close.iloc[-1] == report['technical']['close']
    png = Path(report['artifacts']['chart'])
    assert png.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    assert png.stat().st_size > 1000
    assert report_path.is_relative_to(tmp_path)
    second = market.run_analysis('stock', 'TEST', output_root=tmp_path, now=NOW)
    assert second['artifacts']['report'] != report['artifacts']['report']


def test_failed_prices_create_no_success_report(tmp_path, monkeypatch, capsys):
    def fail(*args, **kwargs): raise TimeoutError('no network')
    monkeypatch.setattr(market, 'collect_stock', fail)
    result = market.main(['stock', 'TEST', '--output-root', str(tmp_path)])
    assert result == 1
    output = json.loads(capsys.readouterr().out)
    assert output['status'] == 'ERROR'
    assert output['trading_enabled'] is False
    assert not list(tmp_path.rglob('report.json'))


def test_cli_indodax_public_data_option(monkeypatch, capsys):
    received = {}
    def analyze(kind, symbol, **kwargs):
        received.update(kind=kind, symbol=symbol, **kwargs)
        return {'symbol': symbol, 'technical': {'status': 'DESCRIPTIVE', 'latest_session_date': '2026-11-27'},
                'fundamentals': {'status': 'available'}, 'warnings': [], 'artifacts': {}}
    monkeypatch.setattr(market, 'run_analysis', analyze)
    assert market.main(['crypto', 'BTC/IDR', '--exchange', 'indodax']) == 0
    assert received['exchange'] == 'indodax'
    assert received['symbol'] == 'BTC/IDR'
    assert json.loads(capsys.readouterr().out)['trading_enabled'] is False


def test_crypto_collector_only_uses_public_calls(monkeypatch):
    import ccxt
    called = []
    class PublicVenue:
        has = {'fetchOHLCV': True}
        urls = {'api': 'https://public.example.invalid/', 'doc': 'https://docs.example.invalid/'}
        def __init__(self, options):
            assert not any(k in options for k in ('apiKey', 'secret', 'password'))
            assert options['enableRateLimit'] is True
        def load_markets(self): called.append('load_markets')
        def market(self, symbol):
            assert symbol == 'BTC/IDR'
            return {'spot': True, 'active': True, 'quote': 'IDR'}
        def fetch_ohlcv(self, symbol, timeframe, limit):
            called.append('fetch_ohlcv')
            assert timeframe == '1d'
            return [[1795737600000, 100, 102, 99, 101, 12]]
    monkeypatch.setattr(ccxt, 'indodax', PublicVenue)
    data, meta = market.collect_crypto('indodax', 'BTC/IDR', 60)
    assert called == ['load_markets', 'fetch_ohlcv']
    assert meta['currency'] == 'IDR'
    assert str(data.index.tz) == 'UTC'
    assert data.Close.iloc[0] == 101


def test_cli_help_is_real_entrypoint():
    run = subprocess.run([sys.executable, str(Path(market.__file__)), '--help'], capture_output=True, text=True)
    assert run.returncode == 0
    assert 'stock' in run.stdout and 'crypto' in run.stdout
    assert '--exchange' in run.stdout
