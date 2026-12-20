"""Unprivileged code-only updates. Dependency and service changes need CLI update."""
import logging
import os
import re
import subprocess
import threading
from app.admin_maintenance import PROJECT, EXPECTED_REMOTE, run, restart

LOG = logging.getLogger(__name__)
LOCK = threading.Lock()
STATUS = {"state": "idle", "message": ""}


def status():
    with LOCK:
        return dict(STATUS)


def set_status(state, message):
    with LOCK:
        STATUS.update(state=state, message=message)


def worker(expected):
    old = None
    target = None
    merged = False
    try:
        if run("git", "remote", "get-url", "origin") != EXPECTED_REMOTE:
            raise ValueError("Unerwartete Updatequelle")
        if run("git", "branch", "--show-current") != "main":
            raise ValueError("Nur main wird unterstützt")
        if run("git", "status", "--porcelain"):
            raise ValueError("Lokale Änderungen vorhanden")
        old = run("git", "rev-parse", "HEAD")
        run("git", "fetch", "--no-tags", EXPECTED_REMOTE, "refs/heads/main", timeout=60)
        target = run("git", "rev-parse", "FETCH_HEAD")
        if target != expected:
            raise ValueError("GitHub-Stand hat sich geändert. Erneut auf Updates prüfen.")
        if old == target:
            set_status("done", "Bereits aktuell")
            return
        run("git", "merge-base", "--is-ancestor", old, target)
        changes = run("git", "diff", "--name-only", old, target).splitlines()
        if any(not p.startswith(("app/", "config/", "tests/", "docs/")) and p not in ("README.md", "NEUER_CHAT.md") for p in changes):
            raise ValueError("Update benötigt CLI (Abhängigkeiten oder Systemdateien)")
        # Compile candidate Python files without executing downloaded code.
        for path in run("git", "ls-tree", "-r", "--name-only", target, "app", "tests").splitlines():
            if path.endswith(".py"):
                source = run("git", "show", target + ":" + path)
                compile(source, path, "exec")
        if run("git", "status", "--porcelain") or run("git", "rev-parse", "HEAD") != old:
            raise ValueError("Arbeitsverzeichnis zwischenzeitlich geändert")
        run("git", "merge", "--ff-only", target, timeout=30)
        merged = True
        set_status("restarting", "Code aktualisiert; Neustart angefordert")
        restart()
    except Exception as exc:
        LOG.warning("Browser update failed (%s)", type(exc).__name__)
        if merged:
            try:
                if not run("git", "status", "--porcelain") and run("git", "rev-parse", "HEAD") == target:
                    run("git", "reset", "--keep", old)
                else:
                    set_status("error", "Manuelle Wiederherstellung erforderlich")
                    return
            except Exception:
                set_status("error", "Manuelle Wiederherstellung erforderlich")
                return
        set_status("error", str(exc) if isinstance(exc, ValueError) else "Update fehlgeschlagen: " + type(exc).__name__)


def start(expected):
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{40,64}", expected):
        raise ValueError("Expected revision required")
    if not os.environ.get("INVOCATION_ID"):
        raise ValueError("Systemd erforderlich")
    with LOCK:
        if STATUS["state"] in ("running", "restarting"):
            raise ValueError("Update läuft bereits")
        STATUS.update(state="running", message="Update wird geprüft")
    threading.Thread(target=worker, args=(expected,), daemon=True).start()
    return {"accepted": True, "target": expected}
