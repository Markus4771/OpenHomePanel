"""Shared data model. No local automation or actuator control."""
import json
import logging
import math
import queue
import re
import threading
import time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlsplit

LOG = logging.getLogger(__name__)
CONFIG = Path.home() / ".config/openheatingcontrol/panel.json"
DEFAULTS = [{"title": t} for t in (
    "Wetter", "Müllabfuhr", "Hausmodus", "Fußbodenheizung",
    "Energie", "Fenster / Alarm")]
ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")


def validate_dashboard_path(path):
    # Only ordinary Lovelace view paths, never another origin, query or fragment.
    if not isinstance(path,str) or len(path)>512:
        raise ValueError("Invalid dashboard path")
    if path and not re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+){1,5}/?",path):
        raise ValueError("Dashboard path must be a relative view path")
    if path and path.split("/")[1] in ("api","auth","config","local","static","frontend_latest"):
        raise ValueError("Not a dashboard view")
    return path

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class PanelCore:
    def __init__(self, path=CONFIG):
        path = Path(path)
        cfg = json.loads(path.read_text()) if path.exists() else {}
        self.modules = [m for m in cfg.get("modules", DEFAULTS)
                        if m.get("enabled", True)]
        if not self.modules:
            self.modules = [{"title": "Keine Module"}]
        for m in self.modules:
            validate_dashboard_path(m.get("dashboard_path",""))
            if not isinstance(m.get("title"), str):
                raise ValueError("Module title missing")
            if m.get("entity") and not ENTITY.fullmatch(m["entity"]):
                raise ValueError("Invalid entity ID")
        self.interval = max(5, min(300, int(cfg.get("poll_seconds", 10))))
        self.rotate_seconds = max(3, min(300, int(cfg.get("rotate_seconds", 10))))
        for m in self.modules:
            seconds = m.get("duration", 0)
            if type(seconds) is not int or (seconds != 0 and not 3 <= seconds <= 300):
                raise ValueError("Invalid module duration")
        self.url = cfg.get("ha_url", "").rstrip("/")
        self.token = ""
        if self.url:
            u = urlsplit(self.url)
            if (u.scheme not in ("http", "https") or not u.hostname
                or u.username or u.password or u.query or u.fragment or u.path):
                raise ValueError("Invalid HA base URL")
            if u.scheme == "http" and not cfg.get("allow_insecure_http", False):
                raise ValueError("HTTP needs explicit allow_insecure_http")
            p = Path(cfg["ha_token_file"]).expanduser()
            if p.stat().st_mode & 0o077:
                raise ValueError("Token file must have mode 600")
            self.token = p.read_text().strip()
            if not self.token:
                raise ValueError("Empty HA token")
        self._opener = build_opener(NoRedirect())
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._states = {}
        self._last = 0.0
        self._commands = queue.Queue(maxsize=1)
        self._pending = False
        self._feedback = {}

    def duration(self, index):
        return self.modules[index].get("duration", 0) or self.rotate_seconds

    def start(self):
        if self.url and self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=6)

    def _get(self, path):
        req = Request(self.url + path, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "application/json"})
        with self._opener.open(req, timeout=4) as response:
            return json.load(response)

    def _controls(self, module, state):
        if not module.get("control", False) or state.get("state") in (None, "unknown", "unavailable"):
            return []
        entity = module.get("entity", "")
        attr = state.get("attributes", {})
        if entity.startswith("input_select.") or entity.startswith("select."):
            options = attr.get("options", [])
            return [{"label": str(o), "value": o} for o in options
                    if isinstance(o, str) and o != state["state"]]
        if entity.startswith("climate.") and state["state"] not in ("off", "heat_cool"):
            try:
                current = float(attr["temperature"])
                step = float(attr.get("target_temp_step", 0.5))
                low, high = float(attr["min_temp"]), float(attr["max_temp"])
                if not all(map(math.isfinite, (current, step, low, high))) or step <= 0:
                    return []
                return [{"label": label, "value": round(current + delta, 3)}
                        for label, delta in (("−", -step), ("+", step))
                        if low <= round(current + delta, 3) <= high]
            except (KeyError, ValueError, TypeError):
                return []
        return []

    def command(self, index, value):
        with self._lock:
            if not self._online() or self._pending or self._stop.is_set():
                return False
            module = self.modules[index]
            state = self._states.get(module.get("entity"), {})
            if value not in [c["value"] for c in self._controls(module, state)]:
                return False
            self._pending = True
            self._feedback[index] = "Wird übertragen"
            self._commands.put_nowait((index, value))
            return True

    def _send(self, index, value):
        module = self.modules[index]
        entity = module["entity"]
        state = self._get("/api/states/" + entity)
        if value not in [c["value"] for c in self._controls(module, state)]:
            raise ValueError("Command no longer valid")
        domain = entity.split(".")[0]
        if domain in ("input_select", "select"):
            service, payload = "select_option", {"option": value}
        elif domain == "climate":
            service, payload = "set_temperature", {"temperature": value}
        else:
            raise ValueError("Unsupported domain")
        payload["entity_id"] = entity
        req = Request(self.url + "/api/services/" + domain + "/" + service,
                      data=json.dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + self.token,
                               "Content-Type": "application/json"}, method="POST")
        with self._opener.open(req, timeout=4) as response:
            response.read()

    def _run(self):
        while not self._stop.is_set():
            try:
                # One API request per refresh, no network I/O in the UI thread.
                entities = {m["entity"] for m in self.modules if m.get("entity")}
                data = self._get("/api/states")
                states = {s["entity_id"]: s for s in data
                          if s["entity_id"] in entities}
                with self._lock:
                    self._states = states
                    self._last = time.monotonic()
            except Exception as exc:
                LOG.warning("Home Assistant unavailable (%s)", type(exc).__name__)
                with self._lock:
                    self._states = {}
                    self._last = 0.0
            try:
                index, value = self._commands.get(timeout=min(self.interval, 5))
            except queue.Empty:
                if self.interval > 5:
                    self._stop.wait(self.interval - 5)
                continue
            try:
                if self._stop.is_set():
                    raise RuntimeError("Stopping")
                with self._lock:
                    if not self._online():
                        raise RuntimeError("Offline")
                self._send(index, value)
                message = "An HA gesendet"
            except Exception as exc:
                LOG.warning("HA command failed (%s)", type(exc).__name__)
                message = "Befehl fehlgeschlagen"
            finally:
                with self._lock:
                    self._pending = False
                    self._feedback[index] = message

    def _online(self):
        return bool(self._last and time.monotonic()-self._last <= self.interval+8)

    def snapshot(self):
        with self._lock:
            online = self._online()
            states = dict(self._states) if online else {}
            pending = self._pending
            feedback = dict(self._feedback)
        cards = []
        for index, m in enumerate(self.modules):
            entity = m.get("entity")
            state = states.get(entity, {})
            attr = state.get("attributes", {})
            value = state.get("state")
            if value in (None, "unknown", "unavailable"):
                value = "Nicht verfügbar" if entity else "Nicht konfiguriert"
            else:
                key = m.get("attribute")
                if key:
                    value = attr.get(key)
                if value is None:
                    value = "Nicht verfügbar"
                else:
                    unit = m.get("unit", attr.get("unit_of_measurement", ""))
                    value = str(value) + (" " + str(unit) if unit else "")
            cards.append({"duration": self.duration(index), "title": m["title"], "value": str(value),
                          "entity": entity or "",
                          "dashboard_path": m.get("dashboard_path",""),
                          "controls": self._controls(m, state) if online and not pending else [],
                          "target": attr.get("temperature") if state else None,
                          "feedback": feedback.get(index, ""), "available": bool(state) and
                          state.get("state") not in (None, "unknown", "unavailable")})
        return online, cards
