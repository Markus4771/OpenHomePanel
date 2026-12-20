"""Read-only runtime diagnostics. No additional hardware reads."""
import threading
import time

LOCK = threading.Lock()
ROWS = {}
MQTT = "not_started"
ERROR = ""


def configure(configs):
    with LOCK:
        ROWS.clear()
        for cfg in configs:
            ROWS[cfg["id"]] = {
                "id": cfg["id"], "name": cfg.get("name",cfg["id"]),
                "type": cfg["type"], "interval": cfg.get("interval",5),
                "state": "waiting" if cfg.get("enabled") else "disabled",
                "value": None, "last_attempt": None, "last_success": None,
                "last_monotonic": None, "error": "", "consecutive_errors": 0}


def record(cfg, value, error=""):
    with LOCK:
        row=ROWS.get(cfg["id"])
        if row is None:
            return
        row.update(last_attempt=time.time(), last_monotonic=time.monotonic(),
                   state="error" if error else "online", error=error)
        if error:
            row["consecutive_errors"]+=1
        else:
            row.update(value=value,last_success=time.time(),consecutive_errors=0)


def mqtt(state, error=""):
    global MQTT, ERROR
    with LOCK:
        MQTT,ERROR=state,error


def snapshot():
    with LOCK:
        rows=[dict(row) for row in ROWS.values()]
        connection,error=MQTT,ERROR
    now=time.monotonic()
    for row in rows:
        last=row.pop("last_monotonic")
        if row["state"]=="online" and last is not None and now-last>max(15,3*row["interval"]):
            row["state"]="stale"
    return {"mqtt":connection,"mqtt_error":error,"sensors":rows}
