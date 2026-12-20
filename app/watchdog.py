"""Notify systemd from the main panel loop, not an independent timer."""
import os
import socket
import time

_last = 0.0


def heartbeat():
    global _last
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    now = time.monotonic()
    if now - _last < 5:
        return
    if address.startswith("@"):
        address = "\0" + address[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.sendto(b"WATCHDOG=1", address)
        _last = now
    except OSError:
        pass
