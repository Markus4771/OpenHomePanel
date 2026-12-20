"""Maintenance operations without root privileges or arbitrary commands."""
import os
import re
import signal
import subprocess
import threading
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SERVICE = "openheatingcontrol.service"
EXPECTED_REMOTE = "https://github.com/Markus4771/OpenHomePanel.git"
READY = False
RUNNING_COMMIT = None


def mark_ready():
    global READY, RUNNING_COMMIT
    try:
        RUNNING_COMMIT = run("git", "rev-parse", "HEAD")
    except (OSError, subprocess.SubprocessError):
        RUNNING_COMMIT = None
    READY = True


def run(*args, timeout=4):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    result = subprocess.run(args, cwd=PROJECT, env=env, capture_output=True,
                            text=True, timeout=timeout, check=True)
    return result.stdout.strip()


def versions(check_remote=False):
    installed = run("git", "rev-parse", "HEAD")
    result = {"installed": installed, "available": None,
              "working_tree_clean": not bool(run("git", "status", "--porcelain")),
              "restart_supported": bool(os.environ.get("INVOCATION_ID")),
              "invocation": os.environ.get("INVOCATION_ID"),
              "ready": READY, "running_commit": RUNNING_COMMIT}
    if check_remote:
        # Fixed upstream, no credentials or user-controlled command arguments.
        output = run("git", "ls-remote", EXPECTED_REMOTE, "refs/heads/main", timeout=6)
        sha = output.split()[0]
        if not re.fullmatch(r"[0-9a-f]{40,64}", sha):
            raise ValueError("Invalid upstream revision")
        result["available"] = sha
        result["different"] = sha != installed
    return result


def logs():
    try:
        # Limit the journal to this unit and service user's own entries.
        output = run("journalctl", "--no-pager", "-u", SERVICE,
                     "_UID=" + str(os.getuid()), "-n", "100", "-o", "short-iso")
        return {"lines": output[-24000:] or "Keine zugänglichen Protokolle"}
    except (OSError, subprocess.SubprocessError):
        return {"lines": "Journal nicht zugänglich. Berechtigungen prüfen."}


def restart():
    if not os.environ.get("INVOCATION_ID"):
        raise ValueError("Restart only supported in systemd service")
    # SIGTERM counts as a clean termination unless RestartForceExitStatus
    # explicitly requests a restart. The timer lets the HTTP response finish.
    timer = threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGTERM))
    timer.daemon = True
    timer.start()
    return {"restart_requested": True}
