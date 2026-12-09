"""Bounded BTC/IDR hourly data from fixed public Indodax endpoints."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json
import time
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from tradebot.data.validation import MarketSnapshot, validate_candles, validate_snapshot
from tradebot.domain import Candle, MarketId, utc_datetime


BASE = "https://indodax.com"
HOUR = timedelta(hours=1)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MAX_BYTES = 2_000_000
REASONS = frozenset({"source_unavailable", "invalid_source_data", "market_unavailable", "invalid_clock",
                     "stale_data", "invalid_url", "http_error", "response_too_large"})


class FeedError(ValueError):
    """Safe public reason; never include a response body or remote exception."""

    def __init__(self, reason: str):
        self.reason = reason if reason in REASONS else "source_unavailable"
        super().__init__(self.reason)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _check_url(url: str) -> None:
    try:
        target = urlsplit(url)
        if target.scheme != "https" or target.netloc != "indodax.com" or target.fragment:
            raise ValueError
        if target.path in {"/api/pairs", "/api/ticker/btcidr", "/api/server_time"}:
            if target.query:
                raise ValueError
        elif target.path == "/tradingview/history_v2":
            query = parse_qs(target.query, keep_blank_values=True, strict_parsing=True)
            if set(query) != {"symbol", "tf", "from", "to"} or any(len(v) != 1 for v in query.values()):
                raise ValueError
            if query["symbol"] != ["btcidr"] or query["tf"] != ["60"]:
                raise ValueError
            if any(not query[k][0].isascii() or not query[k][0].isdigit() or len(query[k][0]) > 12 for k in ("from", "to")):
                raise ValueError
            if not 0 <= int(query["from"][0]) < int(query["to"][0]) <= int(query["from"][0]) + 201 * 3600:
                raise ValueError
        else:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise FeedError("invalid_url") from None


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate key")
        result[key] = value
    return result


def _nonfinite(_value):
    raise ValueError("Nonfinite number")


def read_public_json(url: str) -> object:
    """GET only, no redirects; retain numeric decimal tokens without float."""
    _check_url(url)
    try:
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "TradebotReadOnly/0.1"}, method="GET")
        deadline = time.monotonic() + 8
        with build_opener(NoRedirect()).open(request, timeout=4) as response:
            if response.status != 200 or response.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                raise FeedError("http_error")
            body = bytearray()
            while True:
                if time.monotonic() > deadline:
                    raise FeedError("source_unavailable")
                chunk = response.read1(min(65536, MAX_BYTES + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    raise FeedError("response_too_large")
        return json.loads(body, parse_float=Decimal, parse_constant=_nonfinite, object_pairs_hook=_unique)
    except FeedError:
        raise
    except (ValueError, UnicodeError, RecursionError):
        raise FeedError("invalid_source_data") from None
    except Exception:
        raise FeedError("source_unavailable") from None


def _seconds(value) -> datetime:
    if type(value) is not int or not 0 <= value <= 253402300799:
        raise ValueError("Invalid source timestamp")
    return EPOCH + timedelta(seconds=value)


def _pair_available(document) -> bool:
    if not isinstance(document, list) or len(document) > 3000:
        return False
    matches = [row for row in document if isinstance(row, dict) and row.get("id") == "btcidr"]
    if len(matches) != 1:
        return False
    pair = matches[0]
    return (pair.get("symbol") == "BTCIDR" and pair.get("base_currency") == "idr"
            and pair.get("traded_currency") == "btc"
            and all(type(pair.get(k)) is int and pair[k] == 0 for k in ("is_maintenance", "is_market_suspended")))


class IndodaxClient:
    def __init__(self, *, get_json: Callable[[str], object] | None = None, clock: Callable[[], datetime] | None = None):
        self._isolated = get_json is None and clock is None
        self.get_json = get_json or read_public_json
        self.clock = clock or (lambda: datetime.now(UTC))

    def fetch(self) -> MarketSnapshot:
        if self._isolated:
            from tradebot.feeds.isolated import fetch_isolated
            return fetch_isolated()
        try:
            started = utc_datetime(self.clock())
        except (ValueError, TypeError, OverflowError):
            raise FeedError("invalid_clock") from None
        try:
            if not _pair_available(self.get_json(BASE + "/api/pairs")):
                raise FeedError("market_unavailable")
            end = int((started - EPOCH).total_seconds())
            query = urlencode({"from": end - 200 * 3600, "to": end, "tf": "60", "symbol": "btcidr"})
            history = self.get_json(BASE + "/tradingview/history_v2?" + query)
            ticker = self.get_json(BASE + "/api/ticker/btcidr")["ticker"]
            # Fetch server time last, so network latency is not disguised as drift.
            server = self.get_json(BASE + "/api/server_time")
            received = utc_datetime(self.clock())
            if not timedelta(0) <= received - started <= timedelta(seconds=30):
                raise FeedError("invalid_clock")
            milliseconds = server["server_time"]
            if server.get("timezone") != "UTC" or type(milliseconds) is not int or not 0 < milliseconds <= 253402300799999:
                raise ValueError("Invalid server time")
            server_time = EPOCH + timedelta(milliseconds=milliseconds)
            quote_time = _seconds(ticker["server_time"])
            if not -timedelta(seconds=5) <= received - quote_time <= timedelta(seconds=60):
                raise FeedError("stale_data")
            if not isinstance(history, list) or not 1 <= len(history) <= 512:
                raise ValueError("Invalid history size")
            market = MarketId(venue="indodax", symbol="BTC/IDR")
            closed = []
            previous = None
            for row in history:
                timestamp = _seconds(row["Time"])
                if row["Time"] % 3600 or (previous is not None and timestamp - previous != HOUR):
                    raise ValueError("Invalid history sequence")
                if timestamp > min(received, server_time):
                    raise ValueError("Future candle")
                previous = timestamp
                final = timestamp + HOUR <= min(received, server_time)
                candle = Candle(market=market, timestamp=timestamp, close_time=timestamp + HOUR,
                                open=row["Open"], high=row["High"], low=row["Low"], close=row["Close"],
                                volume=row["Volume"], final=final, source_sequence=row["Time"])
                if final:
                    closed.append(candle)
            snapshot = MarketSnapshot(snapshot_id=f"indodax-BTC-IDR-1h-{milliseconds}", market=market,
                                      candles=tuple(closed[-200:]), bid=ticker["buy"], ask=ticker["sell"],
                                      available_at=received, server_time=server_time)
            if (validate_candles(list(snapshot.candles), interval=HOUR, now=received)
                    or not validate_snapshot(snapshot, received, 60, 5)):
                raise FeedError("stale_data")
            return snapshot
        except FeedError:
            raise
        except (ValueError, TypeError, KeyError, IndexError, OverflowError, ArithmeticError):
            raise FeedError("invalid_source_data") from None
        except Exception:
            raise FeedError("source_unavailable") from None
