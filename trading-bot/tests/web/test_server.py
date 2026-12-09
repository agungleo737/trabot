"""Exercise the real loopback HTTP boundary, not a mocked router."""

from contextlib import contextmanager
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from tradebot.config import Settings
from tradebot.web.server import create_server
from tradebot.web.service import DashboardService


ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def serving(service=None):
    server = create_server(service or DashboardService(Settings(symbols=("SIM/USDT",))), port=0)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@pytest.fixture
def server():
    with serving() as instance:
        yield instance


def request(server, path="/api/state", method="GET", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def test_default_api_is_local_read_only_and_contains_no_market_prices(server):
    assert server.server_address[0] == "127.0.0.1"
    status, headers, body = request(server)
    assert status == 200
    state = json.loads(body)
    assert state["market"] is None
    assert state["trading_enabled"] is False
    assert headers["Cache-Control"] == "no-store"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert headers["Referrer-Policy"] == "no-referrer"
    assert "Access-Control-Allow-Origin" not in headers
    assert int(headers["Content-Length"]) == len(body)


@pytest.mark.parametrize("path,content_type", [
    ("/", "text/html"), ("/assets/styles.css", "text/css"),
    ("/assets/app.js", "text/javascript"), ("/assets/chart.js", "text/javascript"),
    ("/assets/favicon.svg", "image/svg+xml"),
    ("/assets/technical.js", "text/javascript"),
])
def test_packaged_ui_assets_are_served_from_explicit_routes(server, path, content_type):
    status, headers, body = request(server, path)
    assert status == 200
    assert headers["Content-Type"].startswith(content_type)
    assert len(body) > 0
    assert headers["Cache-Control"] == "no-store"


def test_health_endpoint_does_not_claim_integrations_are_connected(server):
    status, _, body = request(server, "/api/health")
    assert status == 200
    assert json.loads(body) == {"status": "ok", "trading_enabled": False}


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example"},
    {"Host": "127.0.0.1:1"},
    {"Origin": "https://evil.example"},
    {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"},
])
def test_foreign_hosts_and_browser_origins_cannot_read_state(server, headers):
    status, response_headers, body = request(server, headers=headers)
    assert status == 403
    assert "Access-Control-Allow-Origin" not in response_headers
    assert "market" not in json.loads(body)


def test_same_origin_and_localhost_are_allowed(server):
    status, _, _ = request(server, headers={"Host": f"localhost:{server.server_port}",
                                          "Origin": f"http://localhost:{server.server_port}"})
    assert status == 200


@pytest.mark.parametrize("header", ["Host", "Origin"])
def test_duplicate_authority_headers_are_rejected(server, header):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
    try:
        connection.putrequest("GET", "/api/state", skip_host=True)
        connection.putheader("Host", f"127.0.0.1:{server.server_port}")
        if header == "Origin":
            connection.putheader("Origin", f"http://127.0.0.1:{server.server_port}")
        connection.putheader(header, "http://evil.example" if header == "Origin" else "evil.example")
        connection.endheaders()
        response = connection.getresponse()
        assert response.status == 403
        response.read()
    finally:
        connection.close()


@pytest.mark.parametrize("path", ["/../pyproject.toml", "/assets/../../config.py", "/.env",
                                  "/api/order", "/PRIVATE_SENTINEL", "http://evil.example/api/state"])
def test_unknown_paths_never_serve_files_or_echo_input(server, path, capsys):
    status, _, body = request(server, path, headers={"Host": f"127.0.0.1:{server.server_port}"})
    assert status == 404
    assert b"PRIVATE_SENTINEL" not in body
    assert "PRIVATE_SENTINEL" not in capsys.readouterr().err


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def test_mutation_methods_are_rejected_without_changing_state(server, method):
    before = json.loads(request(server)[2])
    status, headers, _ = request(server, method=method)
    assert status == 405
    assert headers["Allow"] == "GET, HEAD"
    after = json.loads(request(server)[2])
    assert before["market"] is after["market"] is None
    assert after["trading_enabled"] is False


def test_head_returns_headers_without_response_body(server):
    status, headers, body = request(server, method="HEAD")
    assert status == 200
    assert body == b""
    assert int(headers["Content-Length"]) > 0


def test_state_failure_is_sanitized_and_does_not_return_cached_prices():
    class BrokenService:
        def state(self):
            raise RuntimeError("PRIVATE_SENTINEL")
    with serving(BrokenService()) as instance:
        status, _, body = request(instance)
    assert status == 503
    assert b"PRIVATE_SENTINEL" not in body
    assert "market" not in json.loads(body)


@pytest.mark.parametrize("args", [
    ["--config", "PRIVATE_SENTINEL.yaml"],
    ["--config", "configs/paper.yaml", "--port", "PRIVATE_SENTINEL"],
    ["--config", "configs/paper.yaml", "--port", "65536"],
])
def test_cli_invalid_inputs_are_safe_and_do_not_start_server(args):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    result = subprocess.run([sys.executable, "-m", "tradebot.web", *args],
                            cwd=ROOT, env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == 2
    assert "PRIVATE_SENTINEL" not in result.stdout + result.stderr
    assert "Traceback" not in result.stderr
