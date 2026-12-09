"""Exercise parsing/transport, not investment performance or live connectivity."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from urllib.error import HTTPError

import pytest

from tradebot.feeds import indodax
from tradebot.feeds.indodax import FeedError, IndodaxClient, read_public_json


NOW = datetime(2026, 12, 5, 7, 30, tzinfo=UTC)


def fetch(provider, clock=lambda: NOW):
    return IndodaxClient(get_json=provider[2], clock=clock).fetch()


def test_public_candles_keep_identity_decimal_and_original_times(provider):
    snapshot = fetch(provider)
    assert snapshot.market.venue == "indodax" and snapshot.market.symbol == "BTC/IDR"
    assert len(snapshot.candles) == 60
    assert snapshot.candles[-1].close == Decimal("102.12345678901234567890123456789")
    assert snapshot.candles[-1].volume == Decimal("0.123456789012345678")
    assert snapshot.bid == Decimal("102.000000000000000001")
    assert snapshot.available_at == snapshot.server_time == NOW
    assert snapshot.candles[-1].close_time == datetime(2026, 12, 5, 7, tzinfo=UTC)
    assert all(c.final for c in snapshot.candles)
    assert len(provider[1]) == 4


def test_latest_200_closed_bars_are_retained(provider):
    documents = provider[0]
    row = documents["history"][0]
    first = row["Time"]
    documents["history"] = [dict(row, Time=first - i * 3600) for i in reversed(range(150))] + documents["history"][1:]
    snapshot = fetch(provider)
    assert len(snapshot.candles) == 200
    assert snapshot.candles[-1].close_time == NOW.replace(minute=0)


@pytest.mark.parametrize("field,value", [("id", "ethidr"), ("symbol", "ETHIDR"),
    ("base_currency", "usd"), ("traded_currency", "eth"),
    ("is_maintenance", 1), ("is_market_suspended", 1)])
def test_wrong_or_unavailable_pair_is_rejected(provider, field, value):
    provider[0]["pairs"][0][field] = value
    with pytest.raises(FeedError): fetch(provider)


@pytest.mark.parametrize("change", ["duplicate", "gap", "unordered", "unaligned", "future", "seconds_as_ms", "boolean_time",
    "bad_ohlc", "float_price", "nan_price", "negative_volume", "empty", "oversized"])
def test_invalid_history_never_becomes_a_snapshot(provider, change):
    rows = provider[0]["history"]
    if change == "duplicate": rows.insert(2, rows[1].copy())
    elif change == "gap": rows.pop(5)
    elif change == "unordered": rows[1], rows[2] = rows[2], rows[1]
    elif change == "unaligned": rows[0]["Time"] += 1
    elif change == "future": rows[-1]["Time"] += 3600
    elif change == "seconds_as_ms": rows[0]["Time"] *= 1000
    elif change == "boolean_time": rows[0]["Time"] = True
    elif change == "bad_ohlc": rows[0]["Low"] = "106"
    elif change == "float_price": rows[0]["Close"] = 102.5
    elif change == "nan_price": rows[0]["Close"] = "NaN"
    elif change == "negative_volume": rows[0]["Volume"] = "-1"
    elif change == "empty": rows.clear()
    elif change == "oversized": rows *= 10
    with pytest.raises(FeedError): fetch(provider)


@pytest.mark.parametrize("change", ["crossed", "zero", "stale_quote", "future_quote", "quote_ms", "server_seconds", "clock_drift", "stale_history"])
def test_invalid_quote_clock_and_old_candles_are_rejected(provider, change):
    documents = provider[0]
    ticker = documents["ticker"]["ticker"]
    if change == "crossed": ticker["buy"] = "104"
    elif change == "zero": ticker["sell"] = "0"
    elif change == "stale_quote": ticker["server_time"] -= 61
    elif change == "future_quote": ticker["server_time"] += 6
    elif change == "quote_ms": ticker["server_time"] *= 1000
    elif change == "server_seconds": documents["time"]["server_time"] //= 1000
    elif change == "clock_drift": documents["time"]["server_time"] -= 6000
    elif change == "stale_history":
        for row in documents["history"]: row["Time"] -= 3 * 3600
    with pytest.raises(FeedError): fetch(provider)


@pytest.mark.parametrize("bad", [None, {}, {"ticker": {}}, "PRIVATE_SENTINEL"])
def test_invalid_provider_shape_is_safe(provider, bad):
    provider[0]["ticker"] = bad
    with pytest.raises(FeedError) as error: fetch(provider)
    assert "PRIVATE_SENTINEL" not in str(error.value)


def test_failure_has_no_payload_and_does_not_retry():
    calls = []
    def fail(url):
        calls.append(url)
        raise TimeoutError("PRIVATE_SENTINEL")
    with pytest.raises(FeedError) as error: IndodaxClient(get_json=fail, clock=lambda: NOW).fetch()
    assert len(calls) == 1
    assert "PRIVATE_SENTINEL" not in str(error.value)


def test_invalid_local_clock_fails_before_network(provider):
    with pytest.raises(FeedError): fetch(provider, clock=lambda: datetime(2026, 1, 1))
    assert provider[1] == []


class Response(BytesIO):
    def __init__(self, body, *, status=200, content_type="application/json"):
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Type": content_type}


def transport(monkeypatch, body, **kwargs):
    def factory(*handlers):
        class Opener:
            def open(self, request, timeout):
                assert request.get_method() == "GET"
                assert timeout <= 5
                return Response(body, **kwargs)
        return Opener()
    monkeypatch.setattr(indodax, "build_opener", factory)


def test_transport_decodes_numeric_tokens_without_float(monkeypatch):
    transport(monkeypatch, b'{"price":0.12345678901234567890123456789}')
    assert read_public_json("https://indodax.com/api/server_time")["price"] == Decimal("0.12345678901234567890123456789")


@pytest.mark.parametrize("body", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'[]PRIVATE_SENTINEL', b'x' * 2_000_001])
def test_transport_rejects_ambiguous_invalid_or_large_documents(monkeypatch, body):
    transport(monkeypatch, body)
    with pytest.raises(FeedError) as error: read_public_json("https://indodax.com/api/server_time")
    assert "PRIVATE_SENTINEL" not in str(error.value)


@pytest.mark.parametrize("kwargs", [{"status": 302}, {"status": 429}, {"content_type": "text/html"}])
def test_transport_rejects_http_status_and_html(monkeypatch, kwargs):
    transport(monkeypatch, b'{}', **kwargs)
    with pytest.raises(FeedError): read_public_json("https://indodax.com/api/server_time")


@pytest.mark.parametrize("url", ["http://indodax.com/api/pairs", "https://evil.example/api/pairs", "https://indodax.com/tapi",
    "https://user:secret@indodax.com/api/pairs", "https://indodax.com:444/api/pairs", "https://indodax.com/api/pairs?extra=1",
    "https://indodax.com/tradingview/history_v2?symbol=ethidr&tf=60&from=1&to=2"])
def test_unapproved_url_is_rejected_before_open(monkeypatch, url):
    def forbidden(*args): raise AssertionError("network must not run")
    monkeypatch.setattr(indodax, "build_opener", forbidden)
    with pytest.raises(FeedError): read_public_json(url)


def test_transport_never_waits_for_a_full_chunk_before_checking_deadline(monkeypatch):
    class StreamingResponse(Response):
        def read(self, size=-1):
            raise AssertionError("Full read can block indefinitely on a trickle")
        def read1(self, size=-1):
            return BytesIO.read(self, size)
    class Opener:
        def open(self, request, timeout):
            return StreamingResponse(b'{"ok":true}')
    monkeypatch.setattr(indodax, "build_opener", lambda *handlers: Opener())
    assert read_public_json("https://indodax.com/api/server_time") == {"ok": True}


def test_http_redirect_handler_does_not_follow_to_another_host():
    assert indodax.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://evil.example/") is None
