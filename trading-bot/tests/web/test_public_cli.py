"""CLI opt-in and resource ownership; external transport/server loop are isolated."""

from pathlib import Path

import pytest

from tradebot.feeds.polling import FeedReading
from tradebot.web import __main__ as cli


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def lifecycle(monkeypatch):
    events = []
    class Client:
        def fetch(self): raise AssertionError("The fake worker must not make network calls")
    class Poller:
        interval_seconds = 30
        def __init__(self, fetch): self.fetch = fetch
        def read(self, *, now): return FeedReading(None, "not_connected")
        def start(self): events.append("start")
        def stop(self):
            events.append("stop")
            return True
    class Server:
        server_port = 43123
        def serve_forever(self):
            events.append("serve")
            raise KeyboardInterrupt
        def server_close(self): events.append("close")
    def server(service, *, port):
        state = service.state()
        assert state["trading_enabled"] is False and state["market"] is None
        events.append("bound")
        return Server()
    monkeypatch.setattr(cli, "IndodaxClient", Client, raising=False)
    monkeypatch.setattr(cli, "SnapshotPoller", Poller, raising=False)
    monkeypatch.setattr(cli, "create_server", server)
    return events


def test_explicit_public_feed_starts_one_owned_worker_and_closes_it(lifecycle, capsys):
    assert cli.main(["--public-feed", "indodax", "--port", "0"]) == 0
    assert lifecycle == ["bound", "start", "serve", "close", "stop"]
    text = capsys.readouterr().out
    assert "http://127.0.0.1:43123" in text
    assert "Indodax" in text and "BTC/IDR" in text


def test_offline_config_never_constructs_a_public_client(lifecycle, monkeypatch):
    class ForbiddenClient:
        def __init__(self): raise AssertionError("Offline mode must stay offline")
    monkeypatch.setattr(cli, "IndodaxClient", ForbiddenClient, raising=False)
    assert cli.main(["--config", str(ROOT / "configs/paper.yaml")]) == 0
    assert lifecycle == ["bound", "serve", "close"]


@pytest.mark.parametrize("args", [[], ["--public-feed", "PRIVATE_SENTINEL"],
    ["--public-feed", "indodax", "--config", "PRIVATE_SENTINEL"],
    ["--public-feed", "indodax", "--snapshot", "PRIVATE_SENTINEL"],
    ["--public-feed", "indodax", "--port", "PRIVATE_SENTINEL"]])
def test_invalid_activation_is_safe_and_does_not_start(lifecycle, args, capsys):
    with pytest.raises(SystemExit) as error: cli.main(args)
    assert error.value.code == 2
    assert lifecycle == []
    text = capsys.readouterr()
    assert "PRIVATE_SENTINEL" not in text.out + text.err


def test_cli_help_explains_explicit_public_feed(capsys):
    with pytest.raises(SystemExit) as error: cli.main(["--help"])
    assert error.value.code == 0
    assert "--public-feed" in capsys.readouterr().out


def test_server_close_failure_still_stops_public_worker(lifecycle, monkeypatch):
    def server(service, *, port):
        class BrokenClose:
            server_port = 43123
            def serve_forever(self): raise KeyboardInterrupt
            def server_close(self):
                lifecycle.append("close")
                raise OSError("test close failure")
        return BrokenClose()
    monkeypatch.setattr(cli, "create_server", server)
    with pytest.raises(OSError): cli.main(["--public-feed", "indodax"])
    assert lifecycle == ["start", "close", "stop"]


def test_cli_reports_failed_worker_shutdown_as_nonzero(lifecycle, monkeypatch):
    base = cli.SnapshotPoller
    class StuckPoller(base):
        def stop(self):
            lifecycle.append("stop")
            return False
    monkeypatch.setattr(cli, "SnapshotPoller", StuckPoller)
    assert cli.main(["--public-feed", "indodax"]) == 2
    assert lifecycle == ["bound", "start", "serve", "close", "stop"]


def test_public_worker_stops_even_if_server_loop_raises(lifecycle, monkeypatch):
    def server(service, *, port):
        class BrokenServer:
            server_port = 43123
            def serve_forever(self): raise RuntimeError("test failure")
            def server_close(self): lifecycle.append("close")
        return BrokenServer()
    monkeypatch.setattr(cli, "create_server", server)
    with pytest.raises(RuntimeError): cli.main(["--public-feed", "indodax"])
    assert lifecycle == ["start", "close", "stop"]
