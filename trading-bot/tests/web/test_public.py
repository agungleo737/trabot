"""Public feed presentation and real loopback HTTP; synthetic data only."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import http.client
import json
import threading

import pytest

from tradebot.data.validation import MarketSnapshot
from tradebot.domain import Candle, MarketId
from tradebot.feeds.indodax import FeedError
from tradebot.feeds.polling import SnapshotPoller
from tradebot.web.public import PublicDashboardService
from tradebot.web.server import create_server


NOW = datetime(2026, 12, 5, 7, 30, tzinfo=UTC)


@pytest.fixture
def public_snapshot():
    market = MarketId(venue="indodax", symbol="BTC/IDR")
    end = NOW.replace(minute=0)
    candles = tuple(Candle(market=market, timestamp=end - timedelta(hours=200-i),
        close_time=end - timedelta(hours=199-i), open="101", high="105", low="99",
        close="102.12345678901234567890123456789", volume="0.123456789012345678",
        final=True, source_sequence=i) for i in range(200))
    return MarketSnapshot(snapshot_id="synthetic-public-test", market=market, candles=candles,
                          bid="102", ask="103", available_at=NOW, server_time=NOW)


def service_for(snapshot, clock=lambda: NOW):
    poller = SnapshotPoller(lambda: snapshot)
    poller.poll_once()
    return PublicDashboardService(poller, clock=clock), poller


def test_public_state_has_real_identity_precise_strings_and_no_trading(public_snapshot):
    service, _ = service_for(public_snapshot)
    state = service.state()
    assert state["trading_enabled"] is False
    assert state["market"]["source"] == "indodax_public_rest"
    assert state["market"]["venue"] == "indodax" and state["market"]["symbol"] == "BTC/IDR"
    assert state["market"]["timeframe"] == "1h"
    assert state["market"]["total_candles"] == 200
    assert len(state["market"]["candles"]) == len(state["features"]["series"]) == 120
    assert state["market"]["candles"][-1]["close"] == "102.12345678901234567890123456789"
    assert state["features"]["status"] == "READY"
    assert Decimal(state["features"]["latest"]["atr14"]) == 6
    assert state["analysis"]["status"] == "unavailable"
    report = state["technical_summary"]
    assert report["status"] == "DESCRIPTIVE" and report["source"] == "python"
    assert report["market"]["venue"] == "indodax" and report["market"]["symbol"] == "BTC/IDR"
    assert report["evidence"][0]["value"] == state["market"]["candles"][-1]["close"]
    assert state["connections"]["claude"] == state["connections"]["telegram"] == "disconnected"
    json.dumps(state, allow_nan=False)


def test_thirty_second_cache_is_presented_without_retimestamping(public_snapshot):
    service, _ = service_for(public_snapshot, lambda: NOW + timedelta(seconds=30))
    state = service.state()
    assert state["market"] is not None
    assert state["market"]["available_at"] == NOW.isoformat()
    assert state["checked_at"] == (NOW + timedelta(seconds=30)).isoformat()
    assert state["technical_summary"]["status"] == "DESCRIPTIVE"
    assert datetime.fromisoformat(state["technical_summary"]["available_at"]) == NOW


def test_expired_public_state_drops_all_prices(public_snapshot):
    service, _ = service_for(public_snapshot, lambda: NOW + timedelta(seconds=61))
    state = service.state()
    assert state["market"] is None
    assert state["features"]["series"] == [] and state["features"]["latest"] is None
    assert state["features"]["status"] == "WAIT"
    assert state["connections"]["market"] == "unavailable"
    assert state["technical_summary"]["status"] == "WAIT"
    assert state["technical_summary"]["summary"] is None
    assert state["technical_summary"]["evidence"] == []


def test_provider_failure_clears_successful_state(public_snapshot):
    replies = iter([public_snapshot, FeedError("source_unavailable")])
    def fetch():
        result = next(replies)
        if isinstance(result, Exception): raise result
        return result
    poller = SnapshotPoller(fetch)
    poller.poll_once()
    service = PublicDashboardService(poller, clock=lambda: NOW)
    assert service.state()["market"] is not None
    poller.poll_once()
    assert service.state()["market"] is None
    assert service.state()["technical_summary"]["summary"] is None


def test_short_valid_history_is_wait_not_a_signal(public_snapshot):
    shorter = public_snapshot.model_copy(update={"candles": public_snapshot.candles[-30:]})
    service, _ = service_for(shorter)
    state = service.state()
    assert state["market"]["total_candles"] == 30
    assert state["features"]["status"] == "WAIT"


def test_wrong_market_is_not_labeled_as_indodax(public_snapshot):
    market = MarketId(venue="paper", symbol="SIM/USDT")
    wrong = public_snapshot.model_copy(update={"market": market,
        "candles": tuple(c.model_copy(update={"market": market}) for c in public_snapshot.candles)})
    service, _ = service_for(wrong)
    assert service.state()["market"] is None


def test_unconnected_public_service_has_no_dummy_prices():
    def forbidden(): raise AssertionError("Reading HTTP state must not fetch")
    state = PublicDashboardService(SnapshotPoller(forbidden), clock=lambda: NOW).state()
    assert state["market"] is None and state["trading_enabled"] is False
    assert state["features"]["series"] == []


def test_public_service_invalid_clock_fails_closed(public_snapshot):
    service, _ = service_for(public_snapshot, lambda: None)
    state = service.state()
    assert state["market"] is None and state["connections"]["backend"] == "clock_error"


def test_real_http_public_state_is_local_and_rejects_mutations(public_snapshot):
    service, _ = service_for(public_snapshot)
    server = create_server(service, port=0)
    worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
    worker.start()
    try:
        for method, headers, expected in [("GET", {}, 200), ("POST", {}, 405), ("GET", {"Origin": "https://evil.example"}, 403)]:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                connection.request(method, "/api/state", headers=headers)
                response = connection.getresponse()
                data = json.loads(response.read())
                assert response.status == expected
                if expected == 200:
                    assert data["market"]["source"] == "indodax_public_rest"
                    assert data["trading_enabled"] is False
                    assert response.getheader("Cache-Control") == "no-store"
            finally:
                connection.close()
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)
