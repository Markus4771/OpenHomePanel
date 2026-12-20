"""Read-only Linux diagnostics and supported hardware settings."""
import json
import os
import shutil
import socket
import platform
from pathlib import Path
from app.panel_hardware import DISPLAY_DRIVERS, TOUCH_DRIVERS
from app.panel_core import CONFIG
from app.hardware_profile import validate, DEFAULT

ROOT = CONFIG.parent
TIMEOUTS = (0, 15, 30, 60, 120, 300)


def read_json(name, default):
    path = ROOT / name
    return json.loads(path.read_text()) if path.exists() else default


def settings():
    hardware = read_json("hardware.json", {})
    state = read_json("state.json", {})
    return {"profile": validate(hardware), "display": hardware.get("display", "ili9341"),
            "touch": hardware.get("touch", "xpt2046"),
            "display_timeout": state.get("display_timeout", 60),
            "displays": list(DISPLAY_DRIVERS) + ["none"],
            "touchscreens": list(TOUCH_DRIVERS),
            "brightness_supported": validate(hardware)["pwm_enabled"]}


def save(data, atomic_write):
    display, touch = data.get("display"), data.get("touch")
    timeout = data.get("display_timeout")
    if display not in list(DISPLAY_DRIVERS) + ["none"] or touch not in TOUCH_DRIVERS:
        raise ValueError("Unsupported hardware")
    if type(timeout) is not int or timeout not in TIMEOUTS:
        raise ValueError("Unsupported timeout")
    hardware = read_json("hardware.json", {})
    hardware.update(data.get('profile', {}), display=display, touch=touch)
    sensors = read_json('sensors.json', {'sensors': []})['sensors']
    hardware = validate(hardware, sensors)
    state = read_json("state.json", {})
    state["display_timeout"] = timeout
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    atomic_write(ROOT / "hardware.json", json.dumps(hardware, indent=2) + "\n")
    atomic_write(ROOT / "state.json", json.dumps(state, indent=2) + "\n")
    return {"saved": True, "restart_required": True}


def diagnostics():
    result = {"hostname": socket.gethostname(), "os": platform.platform(),
              "architecture": platform.machine(), "cpu_count": os.cpu_count(),
              "load_average": list(os.getloadavg()), "pid": os.getpid()}
    for key, path, convert in (
        ("cpu_temperature_c", "/sys/class/thermal/thermal_zone0/temp", lambda s: float(s)/1000),
        ("uptime_seconds", "/proc/uptime", lambda s: int(float(s.split()[0]))),
        ("model", "/proc/device-tree/model", lambda s: s.strip("\x00\n")),
    ):
        try:
            result[key] = convert(Path(path).read_text())
        except (OSError, ValueError):
            result[key] = None
    try:
        mem = {line.split(":")[0]: int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line}
        result["ram_total_mib"] = round(mem["MemTotal"]/1024)
        result["ram_available_mib"] = round(mem["MemAvailable"]/1024)
    except (OSError, ValueError, KeyError, IndexError):
        pass
    disk = shutil.disk_usage(ROOT if ROOT.exists() else Path.home())
    result["disk_total_gib"] = round(disk.total/2**30, 2)
    result["disk_free_gib"] = round(disk.free/2**30, 2)
    result["framebuffer_devices"] = sorted(str(p) for p in Path("/dev").glob("fb[0-9]*"))
    result["spi_devices"] = sorted(str(p) for p in Path("/dev").glob("spidev*"))
    result["i2c_devices"] = sorted(str(p) for p in Path("/dev").glob("i2c-*"))
    return result
