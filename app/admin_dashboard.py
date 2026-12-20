"""Read-only dashboard assembled from existing runtime services."""
import time
from app import admin_system, admin_maintenance, sensor_diagnostics, panel_fleet


def snapshot(core):
    system=admin_system.diagnostics()
    sensors=sensor_diagnostics.snapshot()
    fleet=panel_fleet.snapshot()
    rows=sensors["sensors"]
    panels=fleet["panels"]
    if core is None:
        ha="unknown"
        cards=[]
    else:
        online,cards=core.snapshot()
        ha="online" if online else "offline" if core.url else "unconfigured"
    return {
        "timestamp":time.time(),
        "ha":ha,
        "modules":len(cards),
        "available_modules":sum(c["available"] for c in cards),
        "mqtt":sensors["mqtt"],
        "sensors":{"active":sum(r["state"]!="disabled" for r in rows),
                   "online":sum(r["state"]=="online" for r in rows),
                   "errors":sum(r["state"] in ("error","stale") for r in rows)},
        "fleet":{"enabled":fleet["enabled"],"connected":fleet["connected"],
                 "total":len(panels),"online":sum(p["state"]=="online" for p in panels)},
        "system":{key:system.get(key) for key in ("hostname","model","architecture",
                     "cpu_temperature_c","ram_total_mib","ram_available_mib",
                     "uptime_seconds","disk_total_gib","disk_free_gib")},
        "ready":admin_maintenance.READY,
        "running_commit":admin_maintenance.RUNNING_COMMIT,
    }
