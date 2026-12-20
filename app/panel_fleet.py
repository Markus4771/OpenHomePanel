"""Opt-in fleet monitoring. Broker ACLs define the trust boundary."""
import json
import math
import re
import threading
import time
from app import admin_system, admin_maintenance, sensor_diagnostics

LOCK=threading.Lock()
PANELS={}
TOPIC=re.compile(r"openhomepanel/([a-z0-9_]{1,64})/(fleet|status)")
MAX_PANELS=256
HEARTBEAT=30
TTL=100
TEXT=("name","model","commit","display","touch")
NUM=("cpu_temperature_c","ram_total_mib","ram_available_mib","uptime_seconds","sensor_count","sensor_errors")
ENABLED=False
CONNECTED=False


def connection(enabled, connected):
    global ENABLED, CONNECTED
    with LOCK:
        ENABLED,CONNECTED=enabled,connected


def payload(name):
    system=admin_system.diagnostics()
    hardware=admin_system.settings()
    sensors=sensor_diagnostics.snapshot()["sensors"]
    return json.dumps({
        "schema":1,"name":str(name)[:120],
        "model":system.get("model") or system["architecture"],
        "commit":admin_maintenance.RUNNING_COMMIT or "",
        "display":hardware["display"],"touch":hardware["touch"],
        "cpu_temperature_c":system.get("cpu_temperature_c"),
        "ram_total_mib":system.get("ram_total_mib"),
        "ram_available_mib":system.get("ram_available_mib"),
        "uptime_seconds":system.get("uptime_seconds"),
        "sensor_count":sum(s["state"]!="disabled" for s in sensors),
        "sensor_errors":sum(s["state"] in ("error","stale") for s in sensors),
    },allow_nan=False)


def receive(message):
    match=TOPIC.fullmatch(message.topic)
    if not match or len(message.payload)>4096:
        return
    device,kind=match.groups()
    if kind=="status":
        if message.payload not in (b"online",b"offline"):
            return
        data=None
    else:
        if not message.payload:
            with LOCK:
                PANELS.pop(device,None)
            return
        try:
            raw=json.loads(message.payload)
            if not isinstance(raw,dict) or raw.get("schema")!=1:
                return
            data={}
            for key in TEXT:
                val=raw.get(key,"")
                if not isinstance(val,str) or len(val)>256:
                    return
                data[key]=val
            for key in NUM:
                val=raw.get(key)
                if val is not None and (type(val) not in (int,float) or not math.isfinite(val) or abs(val)>1e12):
                    return
                data[key]=val
        except (ValueError,TypeError,OverflowError):
            return
    with LOCK:
        if device not in PANELS:
            if len(PANELS)>=MAX_PANELS:
                return
            PANELS[device]={"id":device,"data":None,"seen":None,"last_seen":None,"status":"unknown"}
        row=PANELS[device]
        if kind=="status":
            row["status"]=message.payload.decode()
        else:
            row["data"]=data
            # A retained inventory cannot prove that a device is currently alive.
            if not message.retain:
                row["seen"]=time.monotonic()
                row["last_seen"]=time.time()


def snapshot():
    now=time.monotonic()
    with LOCK:
        rows=[]
        for row in PANELS.values():
            if row["data"] is None:
                continue
            seen=row["seen"]
            state=("offline" if row["status"]=="offline" else
                   "unknown" if not CONNECTED or seen is None else
                   "stale" if now-seen>TTL else "online")
            rows.append({"id":row["id"],**row["data"],"state":state,"last_seen":row["last_seen"]})
        return {"enabled":ENABLED,"connected":CONNECTED,"panels":sorted(rows,key=lambda r:r["id"])}
