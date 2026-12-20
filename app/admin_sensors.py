"""Validation, broker connection test and persistence for sensor settings."""
import json
import math
import re
import secrets
import threading
from pathlib import Path
from app.sensors import SensorManager, RESERVED, DRIVERS
from app.mqtt_sensors import ID
from app.hardware_profile import reserved

ROOT = Path.home() / ".config/openheatingcontrol"
EXAMPLES = Path(__file__).resolve().parents[1] / "config"


def load(name):
    path = ROOT / (name + ".json")
    if not path.exists():
        path = EXAMPLES / (name + ".example.json")
    return json.loads(path.read_text())


def public_settings():
    cfg = load("mqtt")
    return {"mqtt": {k: cfg[k] for k in ("enabled", "device_id", "name", "host", "port", "tls", "username", "display_control", "fleet", "fleet_send", "fleet_receive") if k in cfg},
            "sensors": load("sensors")["sensors"]}


def validate_mqtt(data):
    old = load("mqtt")
    cfg = dict(old)
    for k in ("enabled", "device_id", "name", "host", "port", "tls", "username", "display_control", "fleet", "fleet_send", "fleet_receive"):
        if k in data:
            cfg[k] = data[k]
    cfg.setdefault("display_control", False)
    cfg.setdefault("fleet", False)
    cfg.setdefault("fleet_send", False)
    cfg.setdefault("fleet_receive", False)
    for k in ("enabled", "tls", "display_control", "fleet", "fleet_send", "fleet_receive"):
        if type(cfg.get(k)) is not bool:
            raise ValueError("Invalid MQTT flag")
    if (cfg["fleet_send"] or cfg["fleet_receive"]) and (not cfg["fleet"] or not cfg["tls"] or not cfg.get("username")):
        raise ValueError("Fleet configuration requires fleet, TLS and authenticated MQTT")
    for k in ("device_id", "name", "host", "username"):
        if not isinstance(cfg.get(k), str) or len(cfg[k]) > 255:
            raise ValueError("Invalid MQTT field")
    if not ID.fullmatch(cfg["device_id"]):
        raise ValueError("Invalid device ID")
    if type(cfg["port"]) is not int or not 1 <= cfg["port"] <= 65535:
        raise ValueError("Invalid port")
    if cfg["host"] and not re.fullmatch(r"[a-zA-Z0-9._:-]+", cfg["host"]):
        raise ValueError("Invalid host")
    if cfg["enabled"] and not cfg["host"]:
        raise ValueError("Broker host missing")
    password = data.get("password", "")
    if not isinstance(password, str) or len(password) > 4096:
        raise ValueError("Invalid password")
    if cfg["username"] and not password:
        if cfg["username"] != old.get("username") or cfg["host"] != old.get("host"):
            raise ValueError("New broker or user requires password")
        if cfg["enabled"]:
            path = Path(cfg["password_file"]).expanduser()
            if path.stat().st_mode & 0o077:
                raise ValueError("Insecure password file")
    return cfg, password


def test_mqtt(cfg, password):
    import paho.mqtt.client as mqtt
    if not cfg["host"]:
        raise ValueError("Broker host missing")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id="ohp_test_" + secrets.token_hex(6))
    if cfg["username"]:
        if not password:
            p = Path(cfg["password_file"]).expanduser()
            if p.stat().st_mode & 0o077:
                raise ValueError("Insecure password file")
            password = p.read_text().strip()
        client.username_pw_set(cfg["username"], password)
    if cfg["tls"]:
        client.tls_set(ca_certs=cfg.get("ca_file"))
    done = threading.Event()
    outcome = []
    def connected(client, userdata, flags, reason, properties):
        outcome.append(not reason.is_failure)
        done.set()
    client.on_connect = connected
    client.connect_async(cfg["host"], cfg["port"], 10)
    client.loop_start()
    try:
        if not done.wait(5) or not outcome[0]:
            raise ConnectionError("Broker not reachable or login refused")
        return {"connected": True}
    finally:
        client.disconnect()
        client.loop_stop()


def validate_sensors(data):
    if not isinstance(data, list) or len(data) > 64:
        raise ValueError("Invalid sensor list")
    result, ids = [], set()
    for s in data:
        if not isinstance(s, dict):
            raise ValueError("Invalid sensor")
        name, kind = s.get("id"), s.get("type")
        if not isinstance(name, str) or not ID.fullmatch(name) or name in ids:
            raise ValueError("Invalid or duplicate sensor ID")
        ids.add(name)
        if kind not in DRIVERS or type(s.get("enabled")) is not bool:
            raise ValueError("Invalid sensor type")
        interval = s.get("interval", 5)
        if type(interval) not in (int, float) or not math.isfinite(interval) or not 0.1 <= interval <= 3600:
            raise ValueError("Invalid interval")
        label = s.get("name", name)
        if not isinstance(label, str) or len(label) > 100:
            raise ValueError("Invalid sensor name")
        entry = {"id": name, "type": kind, "enabled": s["enabled"], "interval": interval, "name": label}
        if kind in ("motion", "reed", "ld2410"):
            pin = s.get("pin")
            if type(pin) is not int or pin in reserved(data) or not 2 <= pin <= 27:
                raise ValueError("Invalid or reserved GPIO")
            entry["pin"] = pin
            if kind == "reed":
                invert = s.get("invert", False)
                if type(invert) is not bool:
                    raise ValueError("Invalid contact polarity")
                entry["invert"] = invert
        elif kind == "ds18b20":
            serial = s.get("serial", "")
            if not isinstance(serial, str) or not re.fullmatch(r"28-[0-9a-f]{12}", serial):
                raise ValueError("Invalid 1-Wire ID")
            entry["serial"] = serial
        else:
            bus = s.get("bus", 1)
            address = int(str(s.get("address", {"mlx90614":"0x5a", "sht31":"0x44", "bh1750":"0x23", "bme280":"0x76"}[kind])), 0)
            if type(bus) is not int or not 0 <= bus <= 20 or not 8 <= address <= 119:
                raise ValueError("Invalid I2C bus or address")
            if kind == "sht31" and address not in (0x44, 0x45):
                raise ValueError("Invalid SHT31 address")
            if kind == "bh1750" and address not in (0x23, 0x5c):
                raise ValueError("Invalid BH1750 address")
            if kind == "bme280" and address not in (0x76, 0x77):
                raise ValueError("Invalid BME280 address")
            entry.update(bus=bus, address=hex(address))
        result.append(entry)
    # Keep retired entries as disabled discovery tombstones.
    old = load("sensors")["sensors"]
    for s in old:
        match = next((v for v in result if v["id"] == s["id"]), None)
        if match and match["type"] != s["type"]:
            raise ValueError("Use a new ID when changing sensor type")
        if not match:
            result.append({**s, "enabled": False})
    if len(result) > 64:
        raise ValueError("Too many sensor IDs")
    from app.mqtt_sensors import SensorBridge
    objects, buses, serials = set(), set(), set()
    for sensor in result:
        for channel, _, _, _ in SensorBridge.channels(sensor):
            obj = sensor["id"] + ("_" + channel if channel else "")
            if obj in objects or obj in ("display_power", "display_rotation", "display_timeout", "display_module", "display_brightness"):
                raise ValueError("MQTT entity ID conflict")
            objects.add(obj)
        if sensor["enabled"] and "serial" in sensor:
            if sensor["serial"] in serials:
                raise ValueError("Duplicate 1-Wire ID")
            serials.add(sensor["serial"])
        if sensor["enabled"] and "bus" in sensor:
            key = (sensor["bus"], int(sensor["address"], 0))
            if key in buses:
                raise ValueError("Duplicate I2C address on same bus")
            buses.add(key)
    SensorManager(result, lambda *args: None)
    return result


def handle(path, data, atomic_write):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path == "/api/sensors/save":
        sensors = validate_sensors(data["sensors"])
        atomic_write(ROOT / "sensors.json", json.dumps({"sensors": sensors}, indent=2, ensure_ascii=False) + "\n")
        return {"saved": True, "restart_required": True}
    cfg, password = validate_mqtt(data)
    if path == "/api/mqtt/test":
        return test_mqtt(cfg, password)
    new_path = None
    try:
        if password and cfg["username"]:
            new_path = ROOT / ("mqtt-password-" + secrets.token_hex(12))
            atomic_write(new_path, password + "\n")
            cfg["password_file"] = str(new_path)
        atomic_write(ROOT / "mqtt.json", json.dumps(cfg, indent=2, ensure_ascii=False) + "\n")
        new_path = None
        return {"saved": True, "restart_required": True}
    finally:
        if new_path is not None:
            new_path.unlink(missing_ok=True)
