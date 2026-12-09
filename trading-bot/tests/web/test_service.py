"""Dashboard boundaries; all observations here are synthetic test fixtures."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json

import pytest

from tradebot.config import Settings
from tradebot.web.service import DashboardService


NOW = datetime(2026, 11, 27, 12, tzinfo=UTC)


def snapshot_document(count=51):
    start = NOW - timedelta(hours=count)
    market = {"venue": "paper", "symbol": "SIM/USDT", "asset_class": "spot"}
    return {
        "snapshot_id": "synthetic-dashboard-test", "market": market,
        "available_at": NOW.isoformat(), "server_time": NOW.isoformat(),
        "bid": "149", "ask": "151",
        "candles": [
            {
                "market": market, "timestamp": (start + timedelta(hours=i)).isoformat(),
                "close_time": (start + timedelta(hours=i + 1)).isoformat(),
                "open": str(100 + i), "high": str(101 + i), "low": str(99 + i),
                "close": str(100 + i), "volume": "10", "final": True, "source_sequence": i,
            }
            for i in range(count)
        ],
    }


def service_for(tmp_path, document=None, *, clock=None):
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(document or snapshot_document()), encoding="utf-8")
    service = DashboardService(Settings(symbols=("SIM/USDT",)), path, clock=clock or (lambda: NOW))
    return service, path


def test_default_has_no_prices_or_fabricated_connection():
    state = DashboardService(Settings(symbols=("SIM/USDT",)), clock=lambda: NOW).state()
    assert state["trading_enabled"] is False
    assert state["market"] is None
    assert state["connections"] == {
        "backend": "ready", "market": "disconnected", "claude": "disconnected", "telegram": "disconnected",
    }
    assert state["features"]["status"] == "WAIT"
    assert state["features"]["latest"] is None
    assert state["features"]["series"] == []
    assert state["analysis"] == {"status": "unavailable", "summary": None}
    assert state["technical_summary"]["status"] == "WAIT"
    assert state["technical_summary"]["evidence"] == []


def test_valid_local_snapshot_uses_existing_indicators_and_exact_strings(tmp_path):
    service, _ = service_for(tmp_path)
    state = service.state()
    assert state["connections"]["market"] == "local_snapshot"
    assert state["market"]["source"] == "local_snapshot"
    assert state["market"]["symbol"] == "SIM/USDT"
    assert state["market"]["candles"][-1]["close"] == "150"
    assert state["features"]["status"] == "READY"
    latest = state["features"]["latest"]
    assert Decimal(latest["ema20"]) == pytest.approx(Decimal("140.5"), abs=Decimal("1e-70"))
    assert latest["ema50"] == "125.5"
    assert latest["atr14"] == "2"
    assert all(isinstance(latest[k], str) for k in ("ema20", "ema50", "atr14"))
    assert state["trading_enabled"] is False
    assert state["connections"]["claude"] == "disconnected"
    assert state["analysis"]["summary"] is None
    report = state["technical_summary"]
    assert report["status"] == "DESCRIPTIVE" and report["source"] == "python"
    assert report["trend"] == "up" and "1,33%" in report["summary"]
    assert report["snapshot_id"] == state["market"]["snapshot_id"]


@pytest.mark.parametrize("count", [1, 20, 50])
def test_warmup_keeps_valid_candles_but_does_not_claim_ready(tmp_path, count):
    service, _ = service_for(tmp_path, snapshot_document(count))
    state = service.state()
    assert len(state["market"]["candles"]) == count
    assert state["features"]["status"] == "WAIT"
    assert state["features"]["reason_codes"] == ["insufficient_history"]
    assert state["technical_summary"]["status"] == "WAIT"
    assert state["technical_summary"]["summary"] is None


def test_zero_atr_keeps_zero_without_inventing_volatility(tmp_path):
    doc = snapshot_document()
    for candle in doc["candles"]:
        candle.update(open="100", high="100", low="100", close="100")
    service, _ = service_for(tmp_path, doc)
    state = service.state()
    assert state["market"] is not None
    assert state["features"]["status"] == "WAIT"
    assert state["features"]["reason_codes"] == ["zero_atr"]
    assert state["features"]["latest"]["atr14"] == "0"
    assert state["technical_summary"]["status"] == "WAIT"


def test_response_is_bounded_but_warmup_uses_whole_snapshot(tmp_path):
    service, _ = service_for(tmp_path, snapshot_document(150))
    state = service.state()
    assert state["market"]["total_candles"] == 150
    assert len(state["market"]["candles"]) == 120
    assert len(state["features"]["series"]) == 120
    assert state["features"]["series"][0]["ema20"] is not None


@pytest.mark.parametrize("change", ["stale", "future", "drift", "nonfinal", "gap", "whitelist", "timeframe", "float"])
def test_invalid_market_data_never_reaches_dashboard(tmp_path, change):
    doc = snapshot_document()
    if change == "stale":
        doc["available_at"] = (NOW - timedelta(seconds=61)).isoformat()
    elif change == "future":
        doc["available_at"] = (NOW + timedelta(seconds=1)).isoformat()
    elif change == "drift":
        doc["server_time"] = (NOW - timedelta(seconds=6)).isoformat()
    elif change == "nonfinal":
        doc["candles"][-1]["final"] = False
    elif change == "gap":
        del doc["candles"][20]
    elif change == "whitelist":
        doc["market"]["symbol"] = "OTHER/USDT"
    elif change == "timeframe":
        for candle in doc["candles"]:
            candle["close_time"] = (datetime.fromisoformat(candle["timestamp"]) + timedelta(minutes=15)).isoformat()
    elif change == "float":
        doc["candles"][-1]["close"] = 150.0
    service, _ = service_for(tmp_path, doc)
    state = service.state()
    assert state["connections"]["market"] == "rejected"
    assert state["market"] is None
    assert state["features"]["latest"] is None
    assert state["features"]["series"] == []
    assert state["trading_enabled"] is False


@pytest.mark.parametrize("fault", ["removed", "corrupt", "oversized", "duplicate_key", "too_many_candles", "not_mapping"])
def test_revalidates_file_and_clears_previous_data_without_echoing_input(tmp_path, fault):
    service, path = service_for(tmp_path)
    assert service.state()["market"] is not None
    if fault == "removed":
        path.unlink()
    elif fault == "corrupt":
        path.write_text("PRIVATE_SENTINEL", encoding="utf-8")
    elif fault == "oversized":
        path.write_bytes(b" " * 2_000_001)
    elif fault == "duplicate_key":
        raw = json.dumps(snapshot_document()).replace('"snapshot_id":', '"snapshot_id": "PRIVATE_SENTINEL", "snapshot_id":', 1)
        path.write_text(raw, encoding="utf-8")
    elif fault == "too_many_candles":
        doc = snapshot_document()
        doc["candles"] = [doc["candles"][0]] * 2001
        path.write_text(json.dumps(doc), encoding="utf-8")
    else:
        path.write_text("[]", encoding="utf-8")
    state = service.state()
    assert state["market"] is None
    assert state["connections"]["market"] == "rejected"
    encoded = json.dumps(state)
    assert "PRIVATE_SENTINEL" not in encoded
    assert str(path) not in encoded
    assert state["features"]["series"] == []
    assert state["technical_summary"]["status"] == "WAIT"
    assert state["technical_summary"]["evidence"] == []


def test_clock_advancing_invalidates_previously_valid_file(tmp_path):
    current = [NOW]
    service, _ = service_for(tmp_path, clock=lambda: current[0])
    assert service.state()["market"] is not None
    current[0] += timedelta(seconds=61)
    assert service.state()["market"] is None
    assert service.state()["technical_summary"]["summary"] is None


def test_invalid_clock_fails_closed_without_crashing(tmp_path):
    service, _ = service_for(tmp_path, clock=lambda: datetime(2026, 11, 27))
    state = service.state()
    assert state["market"] is None
    assert state["features"]["status"] == "WAIT"
    assert state["trading_enabled"] is False
