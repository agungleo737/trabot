"""Cache validity and worker ownership; no network or arbitrary sleeps."""

from datetime import UTC, datetime, timedelta
import threading

import pytest

from tradebot.feeds.indodax import FeedError, IndodaxClient
from tradebot.feeds.polling import SnapshotPoller


NOW = datetime(2026, 12, 5, 7, 30, tzinfo=UTC)


def snapshot(provider):
    return IndodaxClient(get_json=provider[2], clock=lambda: NOW).fetch()


def test_read_is_in_memory_and_preserves_receipt_and_server_clock(provider):
    original = snapshot(provider)
    calls = []
    def fetch():
        calls.append(True)
        return original
    poller = SnapshotPoller(fetch)
    assert poller.read(now=NOW).snapshot is None
    assert not calls
    poller.poll_once()
    for _ in range(10):
        reading = poller.read(now=NOW + timedelta(seconds=30))
        assert reading.snapshot == original and reading.reason is None
        assert reading.snapshot.server_time == reading.snapshot.available_at == NOW
    assert len(calls) == 1


@pytest.mark.parametrize("seconds,available", [(-1, False), (0, True), (5, True), (30, True), (60, True), (61, False)])
def test_cache_age_has_independent_freshness_gate(provider, seconds, available):
    original = snapshot(provider)
    poller = SnapshotPoller(lambda: original)
    poller.poll_once()
    reading = poller.read(now=NOW + timedelta(seconds=seconds))
    assert (reading.snapshot is not None) is available
    if not available: assert reading.reason in {"stale_data", "invalid_clock"}


def test_failure_after_success_clears_the_published_snapshot(provider):
    original = snapshot(provider)
    replies = iter([original, FeedError("source_unavailable")])
    def fetch():
        result = next(replies)
        if isinstance(result, Exception): raise result
        return result
    poller = SnapshotPoller(fetch)
    poller.poll_once()
    assert poller.read(now=NOW).snapshot is not None
    poller.poll_once()
    reading = poller.read(now=NOW)
    assert reading.snapshot is None and reading.reason == "source_unavailable"


def test_unexpected_fetch_exception_is_safe():
    def fetch(): raise RuntimeError("PRIVATE_SENTINEL")
    poller = SnapshotPoller(fetch)
    poller.poll_once()
    assert poller.read(now=NOW).reason == "source_unavailable"


def test_current_candle_age_can_expire_before_transport_age(provider):
    original = snapshot(provider)
    receipt = datetime(2026, 12, 5, 7, 0, 20, tzinfo=UTC)
    older = tuple(c.model_copy(update={"timestamp": c.timestamp - timedelta(hours=1),
                                      "close_time": c.close_time - timedelta(hours=1)}) for c in original.candles)
    delayed = original.model_copy(update={"candles": older, "available_at": receipt, "server_time": receipt})
    poller = SnapshotPoller(lambda: delayed)
    poller.poll_once()
    assert poller.read(now=receipt + timedelta(seconds=40)).snapshot is not None
    assert poller.read(now=receipt + timedelta(seconds=41)).snapshot is None


def test_receipt_clock_drift_is_not_hidden_by_cache(provider):
    original = snapshot(provider).model_copy(update={"server_time": NOW - timedelta(seconds=6)})
    poller = SnapshotPoller(lambda: original)
    poller.poll_once()
    assert poller.read(now=NOW).snapshot is None


@pytest.mark.parametrize("clock", [None, "PRIVATE_SENTINEL", datetime(2026, 1, 1)])
def test_invalid_read_clock_never_leaks_or_returns_prices(provider, clock):
    original = snapshot(provider)
    poller = SnapshotPoller(lambda: original)
    poller.poll_once()
    assert poller.read(now=clock).snapshot is None


def test_one_background_worker_and_shutdown_own_the_fetch_lifecycle(provider):
    original = snapshot(provider)
    entered, release = threading.Event(), threading.Event()
    calls = []
    def fetch():
        calls.append(True)
        entered.set()
        if not release.wait(3): raise TimeoutError("test release missing")
        return original
    poller = SnapshotPoller(fetch)
    try:
        poller.start()
        poller.start()
        assert entered.wait(2)
        for _ in range(20): poller.read(now=NOW)
        assert len(calls) == 1
    finally:
        release.set()
        assert poller.stop(timeout=3) is True
    assert poller.read(now=NOW).snapshot is None
    assert poller.stop(timeout=0) is True
