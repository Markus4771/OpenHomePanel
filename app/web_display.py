"""Browser frontend; optional read-only LAN access."""
import ipaddress
import json
import logging
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from app.panel_core import CONFIG
from app import web_settings, design, design_effects

LOG = logging.getLogger(__name__)
PAGE = Path(__file__).with_name("web_display.html")


def start_web(core):
    cfg = web_settings.load()
    if not cfg["enabled"]:
        return None
    bind,port=cfg["bind"],cfg["port"]
    lan=not ipaddress.IPv4Address(bind).is_loopback
    ctx=web_settings.context(cfg)
    scheme="https" if ctx else "http"
    origin=f"{scheme}://{bind}:{port}"
    control_enabled=cfg["control"] and not lan
    token = secrets.token_urlsafe(32)
    # No proxying or forwarding HA credentials. Only the configured HA origin.
    ha_origin=""
    if cfg.get("ha_embed") and getattr(core,"url",""):
        u=urlsplit(core.url)
        if u.scheme in ("https","http") and u.hostname and not u.username and not u.password:
            host=u.hostname
            if ":" in host:
                host="["+host+"]"
            import re
            if re.fullmatch(r"[a-zA-Z0-9.:-]+",u.hostname):
                ha_origin=f"{u.scheme}://{host}"+(f":{u.port}" if u.port else "")
    # HTTPS pages cannot embed insecure HTTP dashboards.
    if scheme=="https" and ha_origin.startswith("http:"):
        ha_origin=""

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
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; frame-src "+(ha_origin or "'none'"))
            self.end_headers()
            self.wfile.write(payload)

        def valid_host(self):
            hosts = (f"{bind}:{port}",) if lan else (f"{bind}:{port}", f"localhost:{port}")
            return self.headers.get("Host") in hosts

        def do_GET(self):
            if not self.valid_host():
                return self.reply(403, {"error": "Host rejected"})
            if urlsplit(self.path).path == "/":
                return self.reply(200, PAGE.read_bytes(), "text/html")
            if urlsplit(self.path).path == "/api/panel":
                online, cards = core.snapshot()
                if lan:
                    cards = [{**card, "controls": []} for card in cards]
                cards=[{**card,"dashboard_url":ha_origin+card["dashboard_path"] if ha_origin and card.get("dashboard_path") else ""} for card in cards]
                theme=design.load()
                effect,elapsed=design_effects.phase(theme)
                return self.reply(200, {"online": online, "cards": cards,
                                        "rotate_seconds": core.rotate_seconds,
                                        "design": theme,
                                        "effect": effect,
                                        "effect_elapsed": elapsed,
                                        "csrf": token,
                                        "control_enabled": control_enabled})
            self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.valid_host() or self.headers.get("Origin") not in (origin, f"{scheme}://localhost:{port}") or self.headers.get("X-Panel-Token") != token:
                return self.reply(403, {"error": "Request rejected"})
            if self.path != "/api/command":
                return self.reply(404, {"error": "Not found"})
            if not control_enabled:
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

    class DisplayServer(ThreadingHTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(5)
            if ctx is not None:
                try:
                    sock = ctx.wrap_socket(sock, server_side=True, do_handshake_on_connect=False)
                except Exception:
                    sock.close()
                    raise
            return sock, addr

    server = DisplayServer((bind, port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    LOG.info("Web display listening on %s", origin)
    return server


def stop_web(server):
    if server is not None:
        server.shutdown()
        server.server_close()
