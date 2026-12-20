"""Opt-in MQTT sensor bridge. No actuator control."""
import json
import logging
import re
import threading
import time
from pathlib import Path
from app.sensors import SensorManager
from app import sensor_diagnostics, panel_fleet, fleet_config
from app.mqtt_display import DisplayMQTT, clear_discovery

LOG = logging.getLogger(__name__)
CONFIG = Path.home() / ".config/openheatingcontrol"
ID = re.compile(r"[a-z0-9_]{1,64}")


class SensorBridge:
    def __init__(self, cfg, sensors, modules=None, brightness_supported=False):
        import paho.mqtt.client as mqtt
        self.cfg = cfg
        self.device = cfg["device_id"]
        if not ID.fullmatch(self.device):
            raise ValueError("Invalid MQTT device ID")
        self.base = "openhomepanel/" + self.device
        self.sensors = sensors
        self.fleet = cfg.get("fleet", False)
        self.fleet_due = 0.0
        for sensor in sensors:
            if not ID.fullmatch(sensor["id"]):
                raise ValueError("Invalid sensor ID")
        self.manager = SensorManager(sensors, self.publish)
        self.stop = threading.Event()
        self.connected = threading.Event()
        self.thread = None
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id=self.device)
        if cfg.get("username"):
            path = Path(cfg["password_file"]).expanduser()
            if path.stat().st_mode & 0o077:
                raise ValueError("MQTT password file must have mode 600")
            self.client.username_pw_set(cfg["username"], path.read_text().strip())
        if cfg.get("tls", True):
            self.client.tls_set(ca_certs=cfg.get("ca_file"))
        self.client.will_set(self.base + "/status", "offline", qos=1, retain=True)
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.display = DisplayMQTT(self, modules, brightness_supported) if modules and cfg.get('display_control', False) else None
        self.client.on_message = self.on_message

    @staticmethod
    def channels(sensor):
        kind = sensor["type"]
        return {
            "motion": [("", "binary_sensor", "motion", None)],
            "reed": [("", "binary_sensor", "window", None)],
            "mlx90614": [("", "sensor", "temperature", "°C")],
            "sht31": [("temperature", "sensor", "temperature", "°C"),
                      ("humidity", "sensor", "humidity", "%")],
            "bh1750": [("", "sensor", "illuminance", "lx")],
            "ds18b20": [("", "sensor", "temperature", "°C")],
            "ld2410": [("", "binary_sensor", "occupancy", None)],
            "bme280": [("temperature", "sensor", "temperature", "°C"),
                       ("humidity", "sensor", "humidity", "%"),
                       ("pressure", "sensor", "pressure", "hPa")],
        }[kind]

    def discovery(self):
        for sensor in self.sensors:
            name = sensor["id"]
            prefix = self.base + "/" + name
            for channel, domain, device_class, unit in self.channels(sensor):
                # Distinct object IDs for multi-value sensors; preserve existing single-value IDs.
                obj = name + "_" + channel if channel else name
                topic = f"homeassistant/{domain}/{self.device}/{obj}/config"
                if not sensor.get("enabled", False):
                    self.client.publish(topic, "", qos=1, retain=True)
                    continue
                label = sensor.get("name", name)
                if channel:
                    label += " " + {"temperature": "Temperatur", "humidity": "Luftfeuchtigkeit", "pressure": "Luftdruck"}[channel]
                data = {
                    "name": label,
                    "unique_id": self.device + "_" + obj,
                    "state_topic": prefix + ("/" + channel if channel else "") + "/state",
                    "availability": [
                        {"topic": self.base + "/status"},
                        {"topic": prefix + "/status"}],
                    "availability_mode": "all",
                    "device_class": device_class,
                    "device": {"identifiers": [self.device],
                               "name": self.cfg.get("name", self.device),
                               "manufacturer": "OpenHomePanel"},
                }
                if domain == "binary_sensor":
                    data.update(payload_on="ON", payload_off="OFF")
                else:
                    data.update(unit_of_measurement=unit, state_class="measurement")
                self.client.publish(topic, json.dumps(data), qos=1, retain=True)
            self.client.publish(prefix + "/status", "offline", qos=1, retain=True)

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            sensor_diagnostics.mqtt("error", str(reason_code))
            LOG.warning("MQTT connection refused: %s", reason_code)
            return
        self.discovery()
        if self.display is not None:
            self.display.discovery()
        else:
            clear_discovery(self)
        client.subscribe("homeassistant/status", qos=1)
        if self.fleet:
            client.subscribe([("openhomepanel/+/fleet",1),("openhomepanel/+/status",1)])
            self.fleet_due = 0.0
        if self.cfg.get("fleet_receive"):
            client.subscribe(self.base+"/config/proposal",qos=1)
        panel_fleet.connection(self.fleet, self.fleet)
        client.publish(self.base + "/status", "online", qos=1, retain=True)
        self.connected.set()
        sensor_diagnostics.mqtt("connected")

    def on_message(self, client, userdata, message):
        fleet_config.receive(self,message)
        if self.fleet:
            panel_fleet.receive(message)
        if self.display is not None:
            self.display.receive(message)

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected.clear()
        panel_fleet.connection(self.fleet, False)
        sensor_diagnostics.mqtt("disconnected", str(reason_code))

    def publish(self, config, value):
        if not self.connected.is_set():
            return
        prefix = self.base + "/" + config["id"]
        if value is not None:
            for channel, _, _, _ in self.channels(config):
                reading = value[channel] if channel else value
                payload = ("ON" if reading else "OFF") if isinstance(reading, bool) else str(reading)
                self.client.publish(prefix + ("/" + channel if channel else "") + "/state",
                                    payload, qos=1, retain=True)
        self.client.publish(prefix + "/status", "online" if value is not None else "offline",
                            qos=1, retain=True)

    def start(self):
        sensor_diagnostics.mqtt("connecting")
        self.client.connect_async(self.cfg["host"], int(self.cfg.get("port", 8883)), 30)
        self.client.loop_start()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        try:
            while not self.stop.is_set():
                self.manager.poll()
                if self.fleet and self.connected.is_set() and time.monotonic() >= self.fleet_due:
                    self.fleet_due = time.monotonic()+panel_fleet.HEARTBEAT
                    try:
                        self.client.publish(self.base+"/fleet",panel_fleet.payload(self.cfg.get("name",self.device)),qos=1,retain=True)
                    except Exception:
                        LOG.exception("Fleet telemetry unavailable")
                self.stop.wait(0.1)
        finally:
            self.manager.close()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=3)
        if self.connected.is_set():
            try:
                self.client.publish(self.base + "/status", "offline", qos=1,
                                    retain=True).wait_for_publish(timeout=2)
            except Exception:
                LOG.exception("MQTT offline publish failed")
        self.client.disconnect()
        self.client.loop_stop()


def start_sensors(modules=None, brightness_supported=False):
    path = CONFIG / "mqtt.json"
    sensors_path = CONFIG / "sensors.json"
    sensors = json.loads(sensors_path.read_text())["sensors"] if sensors_path.exists() else []
    sensor_diagnostics.configure(sensors)
    cfg = json.loads(path.read_text()) if path.exists() else {}
    panel_fleet.connection(bool(cfg.get("fleet",False)),False)
    if not cfg.get("enabled", False):
        sensor_diagnostics.mqtt("disabled")
        if not any(s.get("enabled") for s in sensors):
            return None
        return LocalSensors(sensors)
    bridge = SensorBridge(cfg, sensors, modules, brightness_supported)
    bridge.start()
    fleet_config.attach(bridge)
    return bridge


class LocalSensors:
    """Sample configured sensors even with MQTT disabled."""
    display = None

    def __init__(self, sensors):
        self.manager = SensorManager(sensors, lambda *_: None)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        try:
            while not self.stop.is_set():
                self.manager.poll()
                self.stop.wait(0.1)
        finally:
            self.manager.close()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=3)
