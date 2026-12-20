"""Browser frontend; loopback only, use SSH forwarding for remote access."""
import json
import logging
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from app.panel_core import CONFIG

LOG = logging.getLogger(__name__)
PAGE = Path(__file__).with_name("web_display.html")


def start_web(core):
    path = CONFIG.parent / "web.json"
    cfg = json.loads(path.read_text()) if path.exists() else {}
    if not cfg.get("enabled", False):
        return None
    port = int(cfg.get("port", 8765))
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid web port")
    origin = f"http://127.0.0.1:{port}"
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def reply(self, status, payload, kind="application/json"):
            if kind == "application/json":
                payload = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def valid_host(self):
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.valid_host():
                return self.reply(403, {"error": "Host rejected"})
            if self.path == "/":
                return self.reply(200, PAGE.read_bytes(), "text/html")
            if self.path == "/api/panel":
                online, cards = core.snapshot()
                return self.reply(200, {"online": online, "cards": cards,
                                        "rotate_seconds": core.rotate_seconds,
                                        "csrf": token,
                                        "control_enabled": bool(cfg.get("control", False))})
            self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.valid_host() or self.headers.get("Origin") not in (origin, f"http://localhost:{port}") or self.headers.get("X-Panel-Token") != token:
                return self.reply(403, {"error": "Request rejected"})
            if self.path != "/api/command":
                return self.reply(404, {"error": "Not found"})
            if not cfg.get("control", False):
                return self.reply(403, {"error": "Browser control disabled"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid body")
                data = json.loads(self.rfile.read(length))
                index = data["index"]
                if type(index) is not int or not 0 <= index < len(core.modules):
                    raise ValueError("Invalid index")
                accepted = core.command(index, data["value"])
            except (ValueError, KeyError, TypeError):
                return self.reply(400, {"error": "Invalid command"})
            self.reply(202 if accepted else 409, {"accepted": accepted})

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    LOG.info("Web display listening on %s", origin)
    return server


def stop_web(server):
    if server is not None:
        server.shutdown()
        server.server_close()
