"""Loopback-only HTTP boundary for the local dashboard, not production hosting."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from typing import Protocol, cast
from urllib.parse import urlsplit

class StateService(Protocol):
    def state(self) -> dict: ...


ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/assets/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/assets/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/assets/chart.js": ("chart.js", "text/javascript; charset=utf-8"),
    "/assets/technical.js": ("technical.js", "text/javascript; charset=utf-8"),
    "/assets/favicon.svg": ("favicon.svg", "image/svg+xml"),
}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def create_server(service: StateService, *, port: int = 8765) -> ThreadingHTTPServer:
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Invalid local port")

    class Handler(BaseHTTPRequestHandler):
        server_version = "TradebotLocal"
        sys_version = ""

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, format, *args):
            pass

        def _send(self, status, payload, content_type="application/json; charset=utf-8", *, extra=None):
            if not isinstance(payload, bytes):
                payload = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Connection", "close")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.close_connection = True
            if self.command != "HEAD":
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        def send_error(self, code, message=None, explain=None):
            self._send(code, {"error": "Permintaan ditolak."})

        def _allowed(self):
            hosts = self.headers.get_all("Host", [])
            origins = self.headers.get_all("Origin", [])
            bound_port = cast(ThreadingHTTPServer, self.server).server_port
            allowed_hosts = {f"127.0.0.1:{bound_port}", f"localhost:{bound_port}"}
            if len(hosts) != 1 or hosts[0] not in allowed_hosts:
                return False
            if len(origins) > 1 or (origins and origins[0] != "http://" + hosts[0]):
                return False
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return False
            return True

        def do_GET(self):
            if not self._allowed():
                self._send(403, {"error": "Akses lokal saja."})
                return
            target = urlsplit(self.path)
            if target.scheme or target.netloc:
                self._send(404, {"error": "Halaman tidak ditemukan."})
                return
            if target.path == "/api/health":
                self._send(200, {"status": "ok", "trading_enabled": False})
                return
            if target.path == "/api/state":
                try:
                    state = service.state()
                    self._send(200, state)
                except Exception:
                    self._send(503, {"error": "Status belum tersedia."})
                return
            if target.path not in ASSETS:
                self._send(404, {"error": "Halaman tidak ditemukan."})
                return
            name, content_type = ASSETS[target.path]
            try:
                payload = files("tradebot.web").joinpath("assets", name).read_bytes()
            except (OSError, ModuleNotFoundError):
                self._send(503, {"error": "Tampilan belum tersedia."})
                return
            self._send(200, payload, content_type)

        do_HEAD = do_GET

        def _write_not_allowed(self):
            if not self._allowed():
                self._send(403, {"error": "Akses lokal saja."})
                return
            self._send(405, {"error": "Aplikasi ini hanya membaca data."}, extra={"Allow": "GET, HEAD"})

        do_POST = _write_not_allowed
        do_PUT = _write_not_allowed
        do_PATCH = _write_not_allowed
        do_DELETE = _write_not_allowed
        do_OPTIONS = _write_not_allowed

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
