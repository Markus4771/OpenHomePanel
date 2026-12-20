"""Administration over localhost or HTTPS on an explicit private LAN address."""
import base64
import hmac
import ipaddress
import ssl
import json
import logging
import os
import secrets
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from app.panel_core import CONFIG, DEFAULTS, ENTITY, PanelCore, validate_dashboard_path
from app import admin_sensors, admin_system, admin_maintenance, admin_update, admin_backup, touch_calibration, admin_profiles, sensor_diagnostics, panel_fleet, fleet_config, admin_dashboard, web_settings, admin_tests, design, design_profiles, ha_dashboard

LOG = logging.getLogger(__name__)
PAGE = Path(__file__).with_name("web_admin.html")
PORT = 8766
PASSWORD = CONFIG.parent / "admin.password"


def atomic_write(path, text):
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_config():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {"modules": DEFAULTS}


def candidate(data):
    old = read_config()
    cfg = dict(old)
    for key in ("ha_url", "allow_insecure_http", "poll_seconds", "rotate_seconds", "modules"):
        if key in data:
            cfg[key] = data[key]
    if not isinstance(cfg.get("ha_url", ""), str):
        raise ValueError("Invalid URL")
    for key, low in (("poll_seconds", 5), ("rotate_seconds", 3)):
        val = cfg.get(key, 10)
        if type(val) is not int or not low <= val <= 300:
            raise ValueError("Invalid interval")
    modules = cfg.get("modules", [])
    if not isinstance(modules, list) or len(modules) > 100:
        raise ValueError("Invalid modules")
    for m in modules:
        if not isinstance(m, dict) or not isinstance(m.get("title"), str) or not m["title"].strip():
            raise ValueError("Invalid title")
        m["dashboard_path"]=ha_dashboard.normalize_path(m.get("dashboard_path",""),cfg.get("ha_url",""))
        entity = m.get("entity", "")
        if not isinstance(entity, str) or (entity and not ENTITY.fullmatch(entity)):
            raise ValueError("Invalid entity")
        duration = m.get("duration", 0)
        if type(duration) is not int or (duration != 0 and not 3 <= duration <= 300):
            raise ValueError("Invalid module duration")
        for key in ("control", "enabled"):
            if key in m and type(m[key]) is not bool:
                raise ValueError("Invalid module flag")
        for key in ("attribute", "unit"):
            if key in m and not isinstance(m[key], str):
                raise ValueError("Invalid module attribute")
    token = data.get("token", "")
    if not isinstance(token, str) or len(token) > 8192:
        raise ValueError("Invalid token")
    if cfg.get("ha_url") and not token and cfg.get("ha_url") != old.get("ha_url"):
        raise ValueError("New URL requires new token")
    return cfg, token.strip()


def process(data, save=False):
    cfg, token = candidate(data)
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new_token = None
    try:
        if token:
            new_token = CONFIG.parent / ("ha-token-" + secrets.token_hex(12))
            atomic_write(new_token, token + "\n")
            cfg["ha_token_file"] = str(new_token)
        with tempfile.TemporaryDirectory(dir=CONFIG.parent) as tmp:
            path = Path(tmp) / "panel.json"
            atomic_write(path, json.dumps(cfg))
            core = PanelCore(path)
            if save:
                atomic_write(CONFIG, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
                new_token = None
                return {"saved": True, "restart_required": True}
            if not core.url:
                raise ValueError("Configure HA URL")
            states = core._get("/api/states")
            return {"entities": [{"id": s["entity_id"], "name": s.get("attributes", {}).get("friendly_name", s["entity_id"])} for s in states]}
    finally:
        if new_token is not None:
            new_token.unlink(missing_ok=True)


def start_admin(core=None):
    if not PASSWORD.exists():
        return None
    if PASSWORD.stat().st_mode & 0o077:
        raise ValueError("Admin password file must have mode 600")
    password = PASSWORD.read_text().strip()
    if len(password) < 16:
        raise ValueError("Admin password must contain at least 16 characters")
    expected = ("Basic " + base64.b64encode(("admin:" + password).encode()).decode()).encode()
    csrf = secrets.token_urlsafe(32)
    lock = threading.Lock()
    admin_path = CONFIG.parent / "admin.json"
    cfg = json.loads(admin_path.read_text()) if admin_path.exists() else {}
    bind = str(cfg.get("bind", "127.0.0.1"))
    address = ipaddress.IPv4Address(bind)
    lan = not address.is_loopback
    if lan and (not address.is_private or address.is_unspecified or address.is_link_local):
        raise ValueError("Use a specific private LAN IPv4 address")
    context = None
    if lan:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        cert = CONFIG.parent / "admin.crt"
        key = CONFIG.parent / "admin.key"
        if key.stat().st_mode & 0o077:
            raise ValueError("TLS key must have mode 600")
        context.load_cert_chain(cert, key)
    hosts = (f"{bind}:{PORT}",) if lan else (f"{bind}:{PORT}", f"localhost:{PORT}")
    origins = tuple(("https://" if lan else "http://") + host for host in hosts)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(8)

        def log_message(self, fmt, *args):
            pass

        def reply(self, status, data, html=False):
            body = data if html else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            if status == 401:
                self.send_header("WWW-Authenticate", 'Basic realm="OpenHomePanel Admin"')
            self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            if self.headers.get("Host") not in hosts:
                self.reply(403, {"error": "Host rejected"})
                return False
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected):
                self.reply(401, {"error": "Authentication required"})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            path = urlsplit(self.path).path
            if path in ("/", "/admin"):
                return self.reply(200, PAGE.read_bytes(), True)
            if path == "/api/design/profiles":
                with lock:
                    return self.reply(200, {"names":sorted(design_profiles.profiles())})
            if path == "/api/design":
                return self.reply(200, {"design":design.load(),"presets":design.PRESETS})
            if path == "/api/softwaretests":
                return self.reply(200, admin_tests.status())
            if path == "/api/session":
                return self.reply(200, {"csrf": csrf})
            if path == "/api/ha-dashboard":
                try:
                    with lock:
                        cfg=read_config()
                        info=ha_dashboard.status(cfg.get("ha_url",""),web_settings.load())
                        modules=[ha_dashboard.card_view(m,info) for m in cfg.get("modules",[]) if m.get("enabled",True) and m.get("dashboard_path")]
                    return self.reply(200,{"status":info,"modules":[{"title":m["title"],"path":m["dashboard_path"],"url":m["dashboard_url"]} for m in modules]})
                except (ValueError,OSError,TypeError):
                    return self.reply(400,{"error":"Dashboard-Konfiguration ungültig"})
            if path == "/api/webdisplay":
                try:
                    return self.reply(200, web_settings.public())
                except Exception:
                    return self.reply(503, {"error":"Webdisplay-Konfiguration nicht verfügbar"})
            if path == "/api/dashboard":
                try:
                    return self.reply(200, admin_dashboard.snapshot(core))
                except Exception as exc:
                    return self.reply(503, {"error":"Dashboard nicht verfügbar ("+type(exc).__name__+")"})
            if path == "/api/profiles":
                with lock:
                    return self.reply(200, {"names": sorted(admin_profiles.profiles())})
            if path == "/api/calibration":
                return self.reply(200, touch_calibration.status())
            if path == "/api/backups":
                with lock:
                    return self.reply(200, admin_backup.list_backups())
            if path == "/api/maintenance/update":
                return self.reply(200, admin_update.status())
            if path in ("/api/maintenance", "/api/maintenance/check", "/api/maintenance/logs"):
                try:
                    result = admin_maintenance.logs() if path.endswith("/logs") else admin_maintenance.versions(path.endswith("/check"))
                    return self.reply(200, result)
                except Exception as exc:
                    return self.reply(503, {"error": "Wartungsdaten nicht verfügbar (" + type(exc).__name__ + ")"})
            if path == "/api/fleet/config":
                return self.reply(200, fleet_config.status())
            if path == "/api/fleet":
                return self.reply(200, panel_fleet.snapshot())
            if path == "/api/sensors/live":
                return self.reply(200, sensor_diagnostics.snapshot())
            if path == "/api/system":
                return self.reply(200, admin_system.diagnostics())
            if path == "/api/hardware":
                with lock:
                    settings = admin_system.settings()
                return self.reply(200, settings)
            if path == "/api/peripherals":
                with lock:
                    settings = admin_sensors.public_settings()
                return self.reply(200, settings)
            if path == "/api/config":
                with lock:
                    cfg = read_config()
                    public = {key: cfg[key] for key in ("ha_url", "allow_insecure_http", "poll_seconds", "rotate_seconds", "modules") if key in cfg}
                return self.reply(200, {"config": public, "csrf": csrf})
            self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.authorized():
                return
            if self.headers.get("Origin") not in origins or self.headers.get("X-Admin-Token") != csrf:
                return self.reply(403, {"error": "Request rejected"})
            if self.path not in ("/api/test", "/api/save", "/api/mqtt/test", "/api/mqtt/save", "/api/sensors/save", "/api/hardware/save", "/api/maintenance/restart", "/api/maintenance/update", "/api/backups/create", "/api/backups/restore", "/api/calibration/start", "/api/calibration/cancel", "/api/calibration/save", "/api/profiles/load", "/api/profiles/save", "/api/profiles/delete", "/api/fleet/send", "/api/fleet/resolve", "/api/fleet/update/send", "/api/fleet/update/resolve", "/api/webdisplay/save", "/api/softwaretests/start", "/api/design/save", "/api/design/profiles/load", "/api/design/profiles/save", "/api/design/profiles/delete", "/api/design/profiles/import", "/api/design/profiles/export"):
                return self.reply(404, {"error": "Not found"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid body")
                data = json.loads(self.rfile.read(size))
                with lock:
                    if self.path in ("/api/test", "/api/save"):
                        result = process(data, self.path == "/api/save")
                    elif self.path.startswith("/api/design/profiles/"):
                        result = design_profiles.handle(self.path.rsplit("/",1)[-1],data,atomic_write)
                    elif self.path == "/api/design/save":
                        result = design.save(data, atomic_write)
                    elif self.path == "/api/softwaretests/start":
                        if data.get("confirm") is not True or admin_update.status()["state"] in ("running","restarting"):
                            raise ValueError("Tests not permitted")
                        result = admin_tests.start()
                    elif self.path == "/api/fleet/update/send":
                        if data.get("confirm") is not True:
                            raise ValueError("Confirmation required")
                        available = admin_maintenance.versions(True)["available"]
                        if available != data.get("revision"):
                            raise ValueError("GitHub-Stand hat sich geändert")
                        result = fleet_config.send(data.get("target"),available,kind="update")
                    elif self.path == "/api/fleet/update/resolve":
                        if type(data.get("approve")) is not bool:
                            raise ValueError("Confirmation required")
                        def apply_update(cfg):
                            if admin_tests.status()["state"] == "running":
                                raise ValueError("Tests laufen")
                            if touch_calibration.status()["state"] in ("requested","running"):
                                raise ValueError("Kalibrierung läuft")
                            if admin_maintenance.versions(True)["available"] != cfg["revision"]:
                                raise ValueError("GitHub-Stand hat sich geändert")
                            if admin_maintenance.RUNNING_COMMIT == cfg["revision"]:
                                raise ValueError("Bereits aktuell")
                            admin_backup.create(atomic_write)
                            admin_update.start(cfg["revision"])
                        result = fleet_config.resolve(data.get("id"),data["approve"],apply_update,kind="update")
                    elif self.path == "/api/fleet/send":
                        if data.get("confirm") is not True:
                            raise ValueError("Confirmation required")
                        result = fleet_config.send(data.get("target"),data.get("config"))
                    elif self.path == "/api/fleet/resolve":
                        if type(data.get("approve")) is not bool:
                            raise ValueError("Confirmation required")
                        if admin_update.status()["state"] in ("running","restarting"):
                            raise ValueError("Update läuft")
                        def apply(cfg):
                            admin_backup.create(atomic_write)
                            process(cfg, True)
                        result = fleet_config.resolve(data.get("id"),data["approve"],apply)
                    elif self.path.startswith("/api/profiles/"):
                        result = admin_profiles.handle(self.path.rsplit("/", 1)[-1], data, atomic_write)
                    elif self.path == "/api/calibration/start":
                        if admin_update.status()["state"] in ("running", "restarting"):
                            raise ValueError("Update läuft")
                        result = touch_calibration.start()
                    elif self.path == "/api/calibration/cancel":
                        result = touch_calibration.cancel()
                    elif self.path == "/api/calibration/save":
                        with touch_calibration.LOCK:
                            cal = touch_calibration.status()
                            if cal["state"] != "review" or data.get("confirm") is not True:
                                raise ValueError("No calibration awaiting approval")
                            hardware = admin_system.settings()
                            profile = hardware["profile"]
                            profile["affine"] = cal["affine"]
                            admin_backup.create(atomic_write)
                            result = admin_system.save({**hardware, "profile": profile}, atomic_write)
                            touch_calibration.STATE.update(state="saved", message="Gespeichert. Panel-Dienst neu starten.")
                    elif self.path == "/api/backups/create":
                        result = admin_backup.create(atomic_write)
                    elif self.path == "/api/backups/restore":
                        if data.get("confirm") is not True or admin_update.status()["state"] in ("running", "restarting"):
                            raise ValueError("Restore not permitted")
                        result = admin_backup.restore(data["id"], atomic_write)
                    elif self.path == "/api/maintenance/update":
                        if admin_tests.status()["state"] == "running":
                            raise ValueError("Tests laufen")
                        if data.get("confirm") is not True:
                            raise ValueError("Confirmation required")
                        result = admin_update.start(data.get("target"))
                    elif self.path == "/api/maintenance/restart":
                        if admin_tests.status()["state"] == "running":
                            raise ValueError("Tests laufen")
                        if admin_update.status()["state"] in ("running", "restarting"):
                            raise ValueError("Update running")
                        if data.get("confirm") is not True:
                            raise ValueError("Confirmation required")
                        result = admin_maintenance.restart()
                    elif self.path == "/api/webdisplay/save":
                        result = web_settings.save(data, atomic_write)
                    elif self.path == "/api/hardware/save":
                        result = admin_system.save(data, atomic_write)
                    else:
                        result = admin_sensors.handle(self.path, data, atomic_write)
                self.reply(200, result)
            except Exception as exc:
                LOG.warning("Admin request failed (%s)", type(exc).__name__)
                self.reply(400, {"error": "Konfiguration oder Verbindung ungültig (" + type(exc).__name__ + ")"})

    class AdminServer(ThreadingHTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(8)
            if context is not None:
                try:
                    sock = context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False)
                except Exception:
                    sock.close()
                    raise
            return sock, addr

    server = AdminServer((bind, PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    LOG.info("Administration listening on %s", origins[0])
    return server
