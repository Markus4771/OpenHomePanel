"""Opt-in sensor inputs. No actuator or heating control."""
import importlib
import logging
import math
import time

LOG = logging.getLogger(__name__)
# BCM pins reserved by the display, touch, SPI and I2C buses.
RESERVED = {0, 1, 2, 3, 7, 8, 9, 10, 11, 17, 18, 22, 27}


class Motion:
    def __init__(self, config):
        self.pin = int(config["pin"])
        if self.pin not in range(2, 28) or self.pin in RESERVED:
            raise ValueError("Invalid or reserved BCM pin")
        self.gpio = importlib.import_module("RPi.GPIO")
        self.gpio.setmode(self.gpio.BCM)
        self.gpio.setup(self.pin, self.gpio.IN, pull_up_down=self.gpio.PUD_DOWN)

    def read(self):
        return bool(self.gpio.input(self.pin))

    def close(self):
        self.gpio.cleanup(self.pin)


class FloorTemperature:
    def __init__(self, config):
        self.address = int(str(config.get("address", "0x5a")), 0)
        if not 0x08 <= self.address <= 0x77:
            raise ValueError("Invalid I2C address")
        self.bus = importlib.import_module("smbus2").SMBus(int(config.get("bus", 1)))

    def read(self):
        raw = self.bus.read_word_data(self.address, 0x07)
        if raw & 0x8000 or not 0 < raw < 0x8000:
            raise ValueError("Invalid MLX90614 reading")
        value = raw * 0.02 - 273.15
        if not math.isfinite(value) or not -70 <= value <= 380:
            raise ValueError("Temperature outside sensor range")
        return round(value, 2)

    def close(self):
        self.bus.close()


DRIVERS = {"motion": Motion, "mlx90614": FloorTemperature}


class SensorManager:
    """Independent sampling and retry; publish via a supplied callback."""
    def __init__(self, configs, publish):
        self.publish = publish
        self.entries = []
        ids, pins = set(), set()
        for config in configs:
            if not config.get("enabled", False):
                continue
            name = config["id"]
            kind = config["type"]
            if name in ids or kind not in DRIVERS:
                raise ValueError("Duplicate sensor ID or unknown driver")
            interval = float(config.get("interval", 5))
            if not math.isfinite(interval) or interval < 0.1:
                raise ValueError("Invalid sampling interval")
            if kind == "motion":
                pin = int(config["pin"])
                if pin in pins or pin in RESERVED or pin not in range(2, 28):
                    raise ValueError("GPIO conflict")
                pins.add(pin)
            ids.add(name)
            self.entries.append({"config": config, "interval": interval,
                                 "driver": None, "due": 0.0})

    def poll(self):
        for entry in self.entries:
            now = time.monotonic()
            if now < entry["due"]:
                continue
            config = entry["config"]
            entry["due"] = now + entry["interval"]
            try:
                if entry["driver"] is None:
                    entry["driver"] = DRIVERS[config["type"]](config)
                value = entry["driver"].read()
            except Exception:
                LOG.warning("Sensor %s unavailable", config["id"], exc_info=True)
                self._close(entry)
                entry["due"] = now + max(5, entry["interval"])
                value = None
            try:
                self.publish(config, value)
            except Exception:
                LOG.exception("Sensor publish failed")

    @staticmethod
    def _close(entry):
        driver = entry["driver"]
        entry["driver"] = None
        if driver is not None:
            try:
                driver.close()
            except Exception:
                LOG.exception("Sensor cleanup failed")

    def close(self):
        for entry in self.entries:
            self._close(entry)
