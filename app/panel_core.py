"""Shared data model. No local automation or actuator control."""
import json
import logging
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
            if not isinstance(m.get("title"), str):
                raise ValueError("Module title missing")
            if m.get("entity") and not ENTITY.fullmatch(m["entity"]):
                raise ValueError("Invalid entity ID")
        self.interval = max(5, min(300, int(cfg.get("poll_seconds", 10))))
        self.rotate_seconds = max(3, min(300, int(cfg.get("rotate_seconds", 10))))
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
            self._stop.wait(self.interval)

    def _online(self):
        return bool(self._last and time.monotonic()-self._last <= self.interval+8)

    def snapshot(self):
        with self._lock:
            online = self._online()
            states = dict(self._states) if online else {}
        cards = []
        for m in self.modules:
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
            cards.append({"title": m["title"], "value": str(value),
                          "entity": entity or "", "available": bool(state) and
                          state.get("state") not in (None, "unknown", "unavailable")})
        return online, cards
