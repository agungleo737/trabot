"""Synthetic provider fixtures; never evidence of market prices."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest


NOW = datetime(2026, 12, 5, 7, 30, tzinfo=UTC)


@pytest.fixture
def provider():
    start = NOW.replace(minute=0) - timedelta(hours=60)
    documents = {
        "pairs": [{"id": "btcidr", "symbol": "BTCIDR", "description": "BTC/IDR",
                   "base_currency": "idr", "traded_currency": "btc",
                   "is_maintenance": 0, "is_market_suspended": 0}],
        "history": [{"Time": int((start + timedelta(hours=i)).timestamp()),
                     "Open": "101", "High": "105", "Low": "99",
                     "Close": "102.12345678901234567890123456789", "Volume": "0.123456789012345678"}
                    for i in range(61)],
        "ticker": {"ticker": {"buy": "102.000000000000000001", "sell": "103.000000000000000001",
                               "last": "102", "high": "105", "low": "99",
                               "vol_btc": "10", "vol_idr": "1020",
                               "server_time": int(NOW.timestamp())}},
        "time": {"timezone": "UTC", "server_time": int(NOW.timestamp()) * 1000},
    }
    calls = []

    def get_json(url):
        calls.append(url)
        target = urlsplit(url)
        assert target.scheme == "https" and target.netloc == "indodax.com"
        paths = {"/api/pairs": "pairs", "/api/ticker/btcidr": "ticker",
                 "/api/server_time": "time", "/tradingview/history_v2": "history"}
        assert target.path in paths, "No private or order endpoint is permitted"
        if target.path.endswith("history_v2"):
            query = parse_qs(target.query)
            assert query["symbol"] == ["btcidr"] and query["tf"] == ["60"]
            assert int(query["to"][0]) - int(query["from"][0]) == 200 * 3600
        return deepcopy(documents[paths[target.path]])

    return documents, calls, get_json
