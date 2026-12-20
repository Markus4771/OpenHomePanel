"""Hardware configuration shared by drivers and sensor validation."""
import json
import math
from pathlib import Path

ROOT = Path.home() / ".config/openheatingcontrol"
SIZES = {"ili9341": (320,240), "st7789": (240,240), "ili9488": (480,320)}
DEFAULT_AFFINE = [0.00471605076, -0.0921927294, 341.557185,
                  -0.0741633797, 0.00377417618, 269.101269]
DEFAULT = {"display":"ili9341", "touch":"xpt2046", "dc":22, "reset":17,
           "backlight":18, "active_low":True, "pwm_enabled":False, "pwm_hz":200, "brightness":100, "display_cs":0, "display_speed":8000000,
           "rotate":0, "width":0, "height":0, "touch_cs":1, "touch_irq":27,
           "touch_speed":1000000, "affine":DEFAULT_AFFINE}
BUS_PINS = {0,1,2,3,7,8,9,10,11}
# Keep 1-Wire default GPIO4 reserved when a DS18B20 is configured.


def validate(data, sensors=()):
    cfg = {**DEFAULT, **{k: data[k] for k in DEFAULT if k in data}}
    if cfg["display"] not in (*SIZES, "framebuffer", "none") or cfg["touch"] not in ("xpt2046","none"):
        raise ValueError("Invalid driver")
    for k in ("dc","reset","backlight","touch_irq"):
        if type(cfg[k]) is not int or not 4 <= cfg[k] <= 27 or cfg[k] in BUS_PINS:
            raise ValueError("Invalid GPIO: " + k)
    for k in ("display_cs","touch_cs"):
        if type(cfg[k]) is not int or cfg[k] not in (0,1):
            raise ValueError("Invalid SPI chip select")
    for k,low,high in (("display_speed",100000,32000000),("touch_speed",100000,2000000),
                       ("width",0,480),("height",0,480),("rotate",0,3)):
        if type(cfg[k]) is not int or not low <= cfg[k] <= high:
            raise ValueError("Invalid setting: " + k)
    if type(cfg["pwm_enabled"]) is not bool:
        raise ValueError("Invalid PWM flag")
    if type(cfg["pwm_hz"]) is not int or not 100 <= cfg["pwm_hz"] <= 1000:
        raise ValueError("Invalid PWM frequency")
    if type(cfg["brightness"]) is not int or not 1 <= cfg["brightness"] <= 100:
        raise ValueError("Invalid brightness")
    if cfg["pwm_enabled"] and cfg["display"] not in SIZES:
        raise ValueError("PWM requires SPI display")
    if type(cfg["active_low"]) is not bool:
        raise ValueError("Invalid backlight polarity")
    if bool(cfg["width"]) != bool(cfg["height"]):
        raise ValueError("Specify both dimensions or neither")
    if cfg["display"] in SIZES and cfg["width"]:
        if min(cfg["width"],cfg["height"]) < 80:
            raise ValueError("Invalid display dimensions")
    coeff = cfg["affine"]
    if not isinstance(coeff,list) or len(coeff)!=6 or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>10000 for v in coeff):
        raise ValueError("Invalid affine coefficients")
    if abs(coeff[0]*coeff[4]-coeff[1]*coeff[3]) < 1e-8:
        raise ValueError("Degenerate calibration")
    used = []
    if cfg["display"] in SIZES:
        used.extend(cfg[k] for k in ("dc","reset","backlight"))
    if cfg["display"] != "none" and cfg["touch"] == "xpt2046":
        used.append(cfg["touch_irq"])
        if cfg["display"] in SIZES and cfg["display_cs"] == cfg["touch_cs"]:
            raise ValueError("SPI chip-select conflict")
    if len(used) != len(set(used)):
        raise ValueError("Hardware GPIO conflict")
    if any(s.get("enabled") and s.get("type")=="ds18b20" for s in sensors):
        if 4 in used:
            raise ValueError("GPIO4 reserved for default 1-Wire")
        used.append(4)
    for sensor in sensors:
        if sensor.get("enabled") and "pin" in sensor and sensor["pin"] in set(used)|BUS_PINS:
            raise ValueError("Sensor GPIO conflict")
    return cfg


def load():
    p = ROOT / "hardware.json"
    return validate(json.loads(p.read_text()) if p.exists() else {})


def reserved(sensors=()):
    cfg = load()
    pins = set(BUS_PINS)
    if cfg["display"] in SIZES:
        pins.update(cfg[k] for k in ("dc","reset","backlight"))
    if cfg["display"] != "none" and cfg["touch"] == "xpt2046":
        pins.add(cfg["touch_irq"])
    if any(s.get("enabled") and s.get("type")=="ds18b20" for s in sensors):
        pins.add(4)
    return pins
