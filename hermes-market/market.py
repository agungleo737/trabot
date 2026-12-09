"""Personal daily market research. No credentials, account access or order API calls."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
from uuid import uuid4

DATA_ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share'))) / 'hermes' / 'market-analysis'
os.environ.setdefault('MPLCONFIGDIR', str(DATA_ROOT / 'cache' / 'matplotlib'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import mplfinance as mpf
import numpy as np
import pandas as pd
import requests
from ta.momentum import RSIIndicator
from ta.trend import EMAIndicator
from ta.volatility import AverageTrueRange

COLUMNS = ['Open', 'High', 'Low', 'Close', 'Volume']
MIN_BARS = 60
EXCHANGES = ('indodax', 'kraken', 'coinbase')


def utc_time(value=None) -> pd.Timestamp:
    result = pd.Timestamp(value if value is not None else datetime.now(timezone.utc))
    if pd.isna(result) or result.tzinfo is None:
        raise ValueError('Clock must be timezone aware.')
    return result.tz_convert('UTC')


def validate_symbol(kind: str, symbol: str) -> str:
    symbol = symbol.strip().upper()
    pattern = r'[A-Z0-9]{1,15}/[A-Z0-9]{1,15}' if kind == 'crypto' else r'[A-Z0-9^][A-Z0-9.^=-]{0,24}'
    if kind not in ('crypto', 'stock') or not re.fullmatch(pattern, symbol):
        raise ValueError('Use a stock ticker or a spot BASE/QUOTE symbol.')
    return symbol


def safe_name(value: str) -> str:
    return re.sub(r'[^A-Za-z0-9._-]+', '-', value).strip('.-')[:70] or 'market'


def validate_bars(frame: pd.DataFrame, now, market: str) -> pd.DataFrame:
    clock = utc_time(now)
    if market not in ('stock', 'crypto') or not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError('Daily market data is empty or unsupported.')
    if not set(COLUMNS).issubset(frame.columns) or not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError('Daily OHLCV columns and datetime index required.')
    if frame.index.tz is None or frame.index.hasnans or not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError('Timestamps must be aware, unique and increasing.')
    if frame.index.tz_convert('UTC').max() > clock:
        raise ValueError('Future candle timestamp.')
    if market == 'stock' and not frame.index.normalize().is_unique:
        raise ValueError('Expected one daily equity bar per exchange-local session.')
    source_tz = str(frame.index.tz)
    result = frame[COLUMNS].copy()
    if any(pd.api.types.is_bool_dtype(result[col]) for col in COLUMNS):
        raise ValueError('Boolean market data is invalid.')
    try:
        result = result.apply(pd.to_numeric, errors='raise').astype(float)
    except (TypeError, ValueError) as exc:
        raise ValueError('OHLCV must be numeric.') from exc
    if not np.isfinite(result.to_numpy()).all():
        raise ValueError('Nonfinite OHLCV values.')
    if (result[['Open', 'High', 'Low', 'Close']] <= 0).any().any() or (result.Volume < 0).any():
        raise ValueError('Prices must be positive and volume nonnegative.')
    if ((result.High < result[['Open', 'Close', 'Low']].max(axis=1)) |
            (result.Low > result[['Open', 'Close', 'High']].min(axis=1))).any():
        raise ValueError('Invalid OHLC geometry.')
    if market == 'crypto':
        mask = result.index.tz_convert('UTC') + pd.Timedelta(days=1) <= clock
    else:
        # Conservative daily policy: exclude the current exchange-local session.
        mask = result.index.date < clock.tz_convert(source_tz).date()
    dropped = int((~mask).sum())
    result = result.loc[mask].copy()
    if len(result) < MIN_BARS:
        raise ValueError('At least 60 completed daily candles are required.')
    latest_date = result.index[-1].date().isoformat()
    result.index = result.index.tz_convert('UTC')
    result.index.name = 'TimestampUTC'
    result.attrs.update(exchange_timezone=source_tz, latest_session_date=latest_date, dropped_forming=dropped)
    return result


def add_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result['EMA20'] = EMAIndicator(result.Close, window=20, fillna=False).ema_indicator()
    result['EMA50'] = EMAIndicator(result.Close, window=50, fillna=False).ema_indicator()
    result['RSI14'] = RSIIndicator(result.Close, window=14, fillna=False).rsi()
    result['ATR14'] = AverageTrueRange(result.High, result.Low, result.Close, window=14, fillna=False).average_true_range()
    if not np.isfinite(result.iloc[-1][['EMA20', 'EMA50', 'RSI14', 'ATR14']].to_numpy(dtype=float)).all():
        raise ValueError('Indicators have insufficient valid history.')
    return result


def describe(frame: pd.DataFrame, now, market: str) -> dict:
    clock = utc_time(now)
    last = frame.iloc[-1]
    age_hours = float((clock - frame.index[-1]).total_seconds() / 3600)
    warnings = ['historical_daily_data_not_an_execution_quote']
    waiting = False
    if age_hours > (48 if market == 'crypto' else 168):
        warnings.append('stale_daily_data')
        waiting = True
    gaps = frame.index.to_series().diff().dropna()
    if market == 'crypto' and (gaps != pd.Timedelta(days=1)).any():
        warnings.append('missing_daily_crypto_bars')
        waiting = True
    if market == 'stock':
        warnings.append('exchange_holiday_calendar_not_verified')
        if (gaps > pd.Timedelta(days=4)).any():
            warnings.append('long_equity_gap_check_exchange_calendar')
    if frame.attrs.get('dropped_forming', 0):
        warnings.append('current_daily_candle_excluded')
    trend = 'up' if last.Close > last.EMA20 > last.EMA50 else 'down' if last.Close < last.EMA20 < last.EMA50 else 'mixed'
    return {
        'status': 'WAIT' if waiting else 'DESCRIPTIVE', 'trading_enabled': False,
        'trend': trend, 'close': float(last.Close), 'ema20': float(last.EMA20),
        'ema50': float(last.EMA50), 'rsi14': float(last.RSI14), 'atr14': float(last.ATR14),
        'rsi_zone': 'above_70' if last.RSI14 >= 70 else 'below_30' if last.RSI14 <= 30 else '30_to_70',
        'support_20bars': float(frame.Low.tail(20).min()),
        'resistance_20bars': float(frame.High.tail(20).max()),
        'level_method': '20-bar observed low/high, not a validated trading strategy',
        'latest_candle_open_utc': frame.index[-1].isoformat(),
        'latest_session_date': frame.attrs.get('latest_session_date', frame.index[-1].date().isoformat()),
        'candle_open_age_hours': round(age_hours, 2), 'warnings': warnings,
    }


def json_safe(value):
    if isinstance(value, dict): return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [json_safe(v) for v in value]
    if isinstance(value, (np.integer,)): return int(value)
    if isinstance(value, (float, np.floating)): return float(value) if math.isfinite(value) else None
    if isinstance(value, (str, int, bool)) or value is None: return value
    if isinstance(value, (datetime, pd.Timestamp)): return value.isoformat()
    return str(value)


def stock_fundamentals(ticker, now, *, expected_symbol: str) -> dict:
    expected_symbol = validate_symbol('stock', expected_symbol)
    result = {'status': 'unavailable', 'provider': 'Yahoo Finance via yfinance',
              'retrieved_at_utc': utc_time(now).isoformat(), 'facts': {},
              'caution': 'Provider summary, not audited here. Retrieval time is not financial statement date; cross-check issuer filings.'}
    try:
        info = ticker.get_info()
        if not isinstance(info, dict) or str(info.get('symbol', '')).strip().upper() != expected_symbol:
            result.update(reason='stock_identity_mismatch', requested_symbol=expected_symbol)
            return result
        keys = ['symbol', 'shortName', 'longName', 'sector', 'industry', 'country', 'currency',
                'financialCurrency', 'marketCap', 'trailingPE', 'forwardPE', 'priceToBook',
                'totalRevenue', 'revenueGrowth', 'earningsGrowth', 'profitMargins', 'operatingMargins',
                'returnOnEquity', 'totalCash', 'totalDebt', 'debtToEquity', 'operatingCashflow',
                'freeCashflow', 'mostRecentQuarter', 'lastFiscalYearEnd', 'website', 'longBusinessSummary']
        facts = {key: info[key] for key in keys if key in info}
        if 'longBusinessSummary' in facts:
            facts['longBusinessSummary'] = str(facts['longBusinessSummary'])[:1500]
        result['facts'] = json_safe(facts)
        if any(result['facts'].get(k) is not None for k in ('marketCap', 'totalRevenue', 'trailingPE', 'totalCash', 'totalDebt')):
            result['status'] = 'available'
        elif facts:
            result['status'] = 'partial'
        else:
            result['reason'] = 'empty_fundamentals'
    except Exception as exc:
        result['reason'] = type(exc).__name__
    return result


def crypto_fundamentals(coin_id, base: str, now, get=None) -> dict:
    result = {'status': 'not_requested', 'provider': 'CoinGecko public API',
              'retrieved_at_utc': utc_time(now).isoformat(), 'facts': {},
              'caution': 'Market/supply metadata only. Not a tokenomics, protocol security or investment assessment.'}
    if not coin_id:
        result['reason'] = 'explicit_coin_id_required_to_avoid_symbol_collision'
        return result
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}', coin_id):
        raise ValueError('Invalid CoinGecko coin id.')
    result['source'] = 'https://api.coingecko.com/api/v3/coins/' + coin_id
    try:
        response = (get or requests.get)(result['source'], params={
            'localization': 'false', 'tickers': 'false', 'community_data': 'false',
            'developer_data': 'false', 'sparkline': 'false'}, timeout=20)
        response.raise_for_status()
        data = response.json()
        if data.get('id') != coin_id or str(data.get('symbol', '')).upper() != base.upper():
            result.update(status='unavailable', reason='coin_identity_mismatch')
            return result
        m = data.get('market_data') or {}
        result.update(status='available', provider_updated_at=data.get('last_updated'), facts=json_safe({
            'id': data.get('id'), 'name': data.get('name'), 'symbol': data.get('symbol'),
            'market_cap_usd': (m.get('market_cap') or {}).get('usd'),
            'total_volume_usd': (m.get('total_volume') or {}).get('usd'),
            'circulating_supply': m.get('circulating_supply'), 'total_supply': m.get('total_supply'),
            'max_supply': m.get('max_supply'), 'official_homepages': (data.get('links') or {}).get('homepage', [])}))
        metric_keys = ('market_cap_usd', 'total_volume_usd', 'circulating_supply', 'total_supply', 'max_supply')
        for key in metric_keys:
            value = result['facts'].get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
                result['facts'][key] = None
        if not any(result['facts'].get(key) is not None for key in metric_keys):
            result.update(status='partial', reason='empty_market_metrics')
    except Exception as exc:
        result.update(status='unavailable', reason=type(exc).__name__)
    return result


def collect_stock(symbol: str, limit: int) -> tuple[pd.DataFrame, dict]:
    import yfinance as yf
    symbol = validate_symbol('stock', symbol)
    cache = DATA_ROOT / 'cache' / 'yfinance'
    cache.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache))
    ticker = yf.Ticker(symbol)
    data = ticker.history(period='2y', interval='1d', auto_adjust=True, actions=False, timeout=20)
    if data.empty:
        raise ValueError('No stock candles returned.')
    fetched = utc_time()
    fundamentals = stock_fundamentals(ticker, utc_time(), expected_symbol=symbol)
    source = 'https://finance.yahoo.com/quote/' + symbol + '/'
    fundamentals['source'] = source + 'key-statistics/'
    return data.tail(limit + 1), {
        'provider': 'Yahoo Finance via yfinance', 'source': source,
        'price_fetched_at_utc': fetched.isoformat(),
        'currency': fundamentals['facts'].get('currency') or 'UNKNOWN',
        'adjustment': 'OHLC auto-adjusted by yfinance; not executable quotes',
        'fundamentals': fundamentals,
    }


def collect_crypto(exchange: str, symbol: str, limit: int) -> tuple[pd.DataFrame, dict]:
    import ccxt
    if exchange not in EXCHANGES:
        raise ValueError('Only configured public data venues are allowed.')
    symbol = validate_symbol('crypto', symbol)
    venue = getattr(ccxt, exchange)({'enableRateLimit': True, 'timeout': 20000, 'options': {'defaultType': 'spot'}})
    venue.load_markets()
    instrument = venue.market(symbol)
    if not instrument.get('spot') or instrument.get('active') is False:
        raise ValueError('Only active spot instruments are supported.')
    if not venue.has.get('fetchOHLCV'):
        raise ValueError('Venue does not provide OHLCV.')
    rows = venue.fetch_ohlcv(symbol, timeframe='1d', limit=limit + 2)
    if not rows:
        raise ValueError('No crypto candles returned.')
    data = pd.DataFrame(rows, columns=['TimestampUTC'] + COLUMNS)
    data.index = pd.to_datetime(data.pop('TimestampUTC'), unit='ms', utc=True)
    urls = venue.urls.get('api')
    return data, {
        'provider': 'CCXT public REST: ' + exchange, 'source': venue.urls.get('doc'),
        'api_source': urls, 'price_fetched_at_utc': utc_time().isoformat(),
        'exchange': exchange, 'currency': instrument['quote'], 'adjustment': 'exchange spot OHLCV',
    }


def save_chart(frame: pd.DataFrame, path: Path, symbol: str, currency: str, provider: str) -> None:
    shown = frame.tail(120).copy()
    shown.index = shown.index.tz_convert(frame.attrs.get('exchange_timezone', 'UTC')).tz_localize(None)
    plots = [mpf.make_addplot(shown.EMA20, color='#2563eb', width=1.1),
             mpf.make_addplot(shown.EMA50, color='#d97706', width=1.1),
             mpf.make_addplot(shown.RSI14, panel=2, color='#6d28d9', ylabel='RSI14', ylim=(0, 100))]
    fig, axes = mpf.plot(shown, type='candle', style='yahoo', volume=True, addplot=plots,
                         panel_ratios=(4, 1, 1.25), figsize=(12, 8), returnfig=True,
                         ylabel='Price (' + currency + ')', ylabel_lower='Volume',
                         datetime_format='%d %b', xrotation=20, tight_layout=False)
    fig.suptitle(symbol + ' | completed daily bars | session ' + frame.attrs['latest_session_date'], fontsize=12, y=.97)
    axes[0].legend(handles=[Line2D([0], [0], color='#2563eb', label='EMA20'),
                            Line2D([0], [0], color='#d97706', label='EMA50')], loc='upper left', fontsize=8)
    axes[4].axhline(70, color='#888888', linestyle='--', linewidth=.6)
    axes[4].axhline(30, color='#888888', linestyle='--', linewidth=.6)
    fig.text(.5, .025, provider + ' | historical data, not a live quote or trade recommendation', ha='center', fontsize=8)
    fig.savefig(path, dpi=130, bbox_inches='tight')
    plt.close(fig)


def run_analysis(kind: str, symbol: str, *, exchange='indodax', coin_id=None,
                 limit=180, output_root=None, now=None) -> dict:
    symbol = validate_symbol(kind, symbol)
    if not isinstance(limit, int) or isinstance(limit, bool) or not MIN_BARS <= limit <= 360:
        raise ValueError('Limit must be between 60 and 360 daily bars.')
    if kind == 'crypto':
        frame, metadata = collect_crypto(exchange, symbol, limit)
        metadata['fundamentals'] = crypto_fundamentals(coin_id, symbol.split('/')[0], utc_time(now))
    else:
        frame, metadata = collect_stock(symbol, limit)
    clock = utc_time(now)
    closed = validate_bars(frame, clock, kind).tail(limit).copy()
    enriched = add_indicators(closed)
    technical = describe(enriched, clock, kind)
    warnings = list(technical['warnings'])
    if metadata.get('currency', 'UNKNOWN') == 'UNKNOWN': warnings.append('quote_currency_unknown')
    if metadata['fundamentals']['status'] != 'available': warnings.append('fundamentals_unavailable')
    root = Path(output_root) if output_root is not None else DATA_ROOT / 'output'
    directory = root / (clock.strftime('%Y%m%dT%H%M%S%fZ') + '-' + safe_name(symbol) + '-' + uuid4().hex[:8])
    directory.mkdir(parents=True, exist_ok=False)
    artifacts = {key: str((directory / name).resolve()) for key, name in (
        ('report', 'report.json'), ('chart', 'chart.png'), ('candles', 'candles.csv'))}
    save_chart(enriched, Path(artifacts['chart']), symbol, metadata.get('currency', 'UNKNOWN'), metadata['provider'])
    enriched.to_csv(artifacts['candles'], index=True)
    report = json_safe({
        'schema_version': 1, 'mode': 'analysis_only', 'trading_enabled': False,
        'market': kind, 'symbol': symbol, 'interval': '1d', 'candle_count': len(enriched),
        'generated_at_utc': clock.isoformat(), **metadata,
        'exchange_timezone': enriched.attrs.get('exchange_timezone'),
        'technical': technical, 'warnings': warnings, 'artifacts': artifacts,
        'limitations': ['For personal research, subject to provider terms and limits.',
                        'Daily history only; not tick/live execution data.',
                        'Fundamentals are optional provider facts, not independently verified.',
                        'Hermes must verify news and primary filings separately.',
                        'No backtest, profit forecast, trading account or order functionality.'],
    })
    Path(artifacts['report']).write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Read-only crypto and stock daily research. No account or order access.')
    parser.add_argument('market', choices=['stock', 'crypto'])
    parser.add_argument('symbol', help='AAPL, BBCA.JK or BTC/USD (examples, not recommendations)')
    parser.add_argument('--exchange', choices=EXCHANGES, default='indodax', help='Public crypto data venue, not a broker recommendation')
    parser.add_argument('--coin-id', help='Explicit CoinGecko id, e.g. bitcoin; optional metadata only')
    parser.add_argument('--limit', type=int, default=180)
    parser.add_argument('--output-root', type=Path)
    args = parser.parse_args(argv)
    try:
        report = run_analysis(args.market, args.symbol, exchange=args.exchange, coin_id=args.coin_id,
                              limit=args.limit, output_root=args.output_root)
        print(json.dumps({'status': report['technical']['status'], 'symbol': report['symbol'],
                          'trading_enabled': False, 'latest_session_date': report['technical']['latest_session_date'],
                          'fundamentals_status': report['fundamentals']['status'],
                          'warnings': report['warnings'], 'artifacts': report['artifacts']}, indent=2, allow_nan=False))
        return 0
    except Exception as exc:
        print(json.dumps({'status': 'ERROR', 'trading_enabled': False,
                          'error_type': type(exc).__name__,
                          'message': 'Data or artifacts unavailable/invalid. No successful analysis was produced; no trades were made.'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
