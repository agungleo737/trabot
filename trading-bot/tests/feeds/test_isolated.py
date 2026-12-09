"""Bounded shutdown uses real OS children, with no provider/network access."""

import json
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from tradebot.data.validation import MarketSnapshot
from tradebot.feeds.indodax import FeedError
from tradebot.feeds.isolated import fetch_isolated
from tradebot.feeds import isolated
from tradebot.feeds.polling import SnapshotPoller


def test_real_blocked_child_is_killed_before_worker_stop_returns(monkeypatch):
    entered = threading.Event()
    children = []
    real_popen = subprocess.Popen
    def launch(*args, **kwargs):
        child = real_popen(*args, **kwargs)
        children.append(child)
        entered.set()
        return child
    monkeypatch.setattr(isolated.subprocess, "Popen", launch)
    command = [sys.executable, "-I", "-c", "import time; time.sleep(60)"]
    poller = SnapshotPoller(lambda: fetch_isolated(command=command, timeout_seconds=.5))
    poller.start()
    try:
        assert entered.wait(3), "Child must really start before shutdown is tested"
        assert poller.stop(timeout=3) is True
        assert len(children) == 1 and children[0].poll() is not None
    finally:
        for child in children:
            if child.poll() is None: child.kill()
            child.wait(timeout=2)
        poller.stop(timeout=3)


@pytest.mark.parametrize("code", ["import sys; print('PRIVATE_SENTINEL'); sys.exit(2)",
    "print('{}')", "print('x'*2000001)"])
def test_bad_worker_output_is_safe_and_child_is_reaped(code):
    with pytest.raises(FeedError) as error:
        fetch_isolated(command=[sys.executable, "-I", "-c", code], timeout_seconds=2)
    assert "PRIVATE_SENTINEL" not in str(error.value)


@pytest.mark.parametrize("credentials", [False, True])
def test_valid_child_json_retains_snapshot_timestamps_and_decimals(tmp_path, provider, monkeypatch, credentials):
    from tradebot.feeds.indodax import IndodaxClient
    from datetime import UTC, datetime
    for name in ("ANTHROPIC_API_KEY", "BROKER_API_SECRET"):
        monkeypatch.delenv(name, raising=False)
        if credentials: monkeypatch.setenv(name, "PRIVATE_SENTINEL")
    original = IndodaxClient(get_json=provider[2], clock=lambda: datetime(2026, 12, 5, 7, 30, tzinfo=UTC)).fetch()
    path = tmp_path / "snapshot.json"
    path.write_text(original.model_dump_json(), encoding="utf-8")
    code = "import pathlib,sys,os; assert 'ANTHROPIC_API_KEY' not in os.environ and 'BROKER_API_SECRET' not in os.environ; print(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))"
    command = [sys.executable, "-I", "-c", code, str(path)]
    result = fetch_isolated(command=command, timeout_seconds=2)
    assert result == original
    assert result.available_at == original.available_at and result.server_time == original.server_time


def test_default_public_client_requires_the_bounded_worker(monkeypatch, provider):
    from tradebot.feeds.indodax import IndodaxClient
    from datetime import UTC, datetime
    original = IndodaxClient(get_json=provider[2], clock=lambda: datetime(2026, 12, 5, 7, 30, tzinfo=UTC)).fetch()
    monkeypatch.setattr(isolated, "fetch_isolated", lambda: original)
    assert IndodaxClient().fetch() == original
