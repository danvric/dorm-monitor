from __future__ import annotations

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "web" / "index.html"
KEY_FILE = ROOT / "remote_key.txt"
HOST = "127.0.0.1"
PORT = 8765


class RemoteStatusServer:
    """Expose only a protected, read-only status endpoint on localhost."""

    def __init__(
        self,
        status_provider: Callable[[], dict[str, Any]],
        host: str = HOST,
        port: int = PORT,
        key_path: Path = KEY_FILE,
    ) -> None:
        self._status_provider = status_provider
        self._host = host
        self._port = port
        self._key_path = key_path
        self._read_key = self._load_key()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.error = ""

    @property
    def running(self) -> bool:
        return self._httpd is not None and self._thread is not None and self._thread.is_alive()

    @property
    def url(self) -> str:
        return f"http://{self._host}:{self._port}"

    @property
    def key_path(self) -> Path:
        return self._key_path

    def _load_key(self) -> str:
        try:
            if self._key_path.exists():
                value = self._key_path.read_text(encoding="utf-8").strip()
                if len(value) >= 32:
                    return value
            value = secrets.token_urlsafe(32)
            self._key_path.write_text(value + "\n", encoding="utf-8")
            return value
        except OSError as exc:
            raise RuntimeError(f"無法建立手機讀取碼：{exc}") from exc

    def _make_handler(self) -> type[BaseHTTPRequestHandler]:
        owner = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "DormMonitor/1.0"
            sys_version = ""

            def log_message(self, _format: str, *_args: Any) -> None:
                return

            def _send(self, status: int, content_type: str, body: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store, max-age=0")
                self.send_header("Pragma", "no-cache")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                    "style-src 'self' 'unsafe-inline'; connect-src 'self'; "
                    "img-src 'self' data:; object-src 'none'; base-uri 'none'; "
                    "frame-ancestors 'none'",
                )
                self.end_headers()
                self.wfile.write(body)

            def _json(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send(status, "application/json; charset=utf-8", body)

            def do_GET(self) -> None:
                path = urlsplit(self.path).path
                if path in ("/", "/index.html"):
                    try:
                        body = PAGE.read_bytes()
                    except OSError:
                        self._json(503, {"ok": False, "error": "page_unavailable"})
                        return
                    self._send(200, "text/html; charset=utf-8", body)
                    return

                if path == "/api/status":
                    auth = self.headers.get("Authorization", "")
                    prefix = "Bearer "
                    supplied = auth[len(prefix):].strip() if auth.startswith(prefix) else ""
                    if not secrets.compare_digest(supplied, owner._read_key):
                        self._json(401, {"ok": False, "error": "unauthorized"})
                        return
                    try:
                        status = owner._status_provider()
                        if not isinstance(status, dict):
                            raise TypeError("status provider must return a dictionary")
                    except Exception:
                        self._json(503, {"ok": False, "error": "status_unavailable"})
                        return
                    self._json(200, {"ok": True, "status": status})
                    return

                self._json(404, {"ok": False, "error": "not_found"})

            def do_POST(self) -> None:
                self._json(405, {"ok": False, "error": "method_not_allowed"})

            def do_PUT(self) -> None:
                self._json(405, {"ok": False, "error": "method_not_allowed"})

            def do_DELETE(self) -> None:
                self._json(405, {"ok": False, "error": "method_not_allowed"})

        return Handler

    def start(self) -> bool:
        if self.running:
            return True
        try:
            self._httpd = ThreadingHTTPServer((self._host, self._port), self._make_handler())
            self._httpd.daemon_threads = True
            self._thread = threading.Thread(
                target=self._httpd.serve_forever,
                name="DormMonitorRemoteHTTP",
                daemon=True,
            )
            self._thread.start()
            self.error = ""
            return True
        except OSError as exc:
            self._httpd = None
            self._thread = None
            self.error = str(exc)
            return False

    def stop(self) -> None:
        httpd = self._httpd
        thread = self._thread
        self._httpd = None
        self._thread = None
        if httpd is not None:
            try:
                httpd.shutdown()
            finally:
                httpd.server_close()
        if thread is not None:
            thread.join(timeout=2.0)
