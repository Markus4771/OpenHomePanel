"""Local configuration snapshots. Never expose secret contents over HTTP."""
import json
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from app.panel_core import CONFIG, PanelCore

ROOT = CONFIG.parent
STORE = ROOT / "backups"
FILES = ("panel.json", "mqtt.json", "sensors.json", "hardware.json", "state.json", "hardware-profiles.json")
ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def create(atomic_write):
    STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
    STORE.chmod(0o700)
    files = {}
    for name in FILES:
        path = ROOT / name
        if path.exists():
            if path.stat().st_size > 262144:
                raise ValueError("Configuration too large")
            files[name] = path.read_text()
    ident = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(4)
    atomic_write(STORE / (ident + ".json"), json.dumps({"format": 1, "files": files}))
    return {"id": ident}


def list_backups():
    return {"backups": sorted((p.stem for p in STORE.glob("*.json")
                               if ID.fullmatch(p.stem)), reverse=True)}


def restore(ident, atomic_write):
    if not isinstance(ident, str) or not ID.fullmatch(ident):
        raise ValueError("Invalid snapshot ID")
    path = STORE / (ident + ".json")
    if path.stat().st_size > 2000000:
        raise ValueError("Snapshot too large")
    snapshot = json.loads(path.read_text())
    files = snapshot["files"]
    if snapshot.get("format") != 1 or not isinstance(files, dict) or set(files) - set(FILES):
        raise ValueError("Invalid snapshot")
    for name, raw in files.items():
        if not isinstance(raw, str) or not isinstance(json.loads(raw), dict):
            raise ValueError("Invalid configuration")
    if "panel.json" in files:
        import tempfile
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            candidate = Path(temp) / "panel.json"
            atomic_write(candidate, files["panel.json"])
            PanelCore(candidate)
    # Store pre-restore state for recovery. No deletion of credentials.
    recovery = create(atomic_write)["id"]
    previous = {name: (ROOT / name).read_text() if (ROOT / name).exists() else None
                for name in FILES}
    try:
        for name in FILES:
            if name in files:
                atomic_write(ROOT / name, files[name])
            else:
                (ROOT / name).unlink(missing_ok=True)
    except Exception:
        for name, raw in previous.items():
            if raw is None:
                (ROOT / name).unlink(missing_ok=True)
            else:
                atomic_write(ROOT / name, raw)
        raise
    return {"restored": ident, "recovery": recovery, "restart_required": True}
