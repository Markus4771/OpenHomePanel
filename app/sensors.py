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


class ReedContact(Motion):
    def __init__(self, config):
        self.pin = int(config["pin"])
        if self.pin in RESERVED or not 2 <= self.pin <= 27:
            raise ValueError("Invalid GPIO")
        self.gpio = importlib.import_module("RPi.GPIO")
        self.gpio.setmode(self.gpio.BCM)
        self.gpio.setup(self.pin, self.gpio.IN, pull_up_down=self.gpio.PUD_UP)
        self.invert = config.get("invert", False)

    def read(self):
        return bool(self.gpio.input(self.pin)) != self.invert


def sht_crc(data):
    crc = 255
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (0x31 if crc & 0x80 else 0)) & 255
    return crc


class SHT31:
    def __init__(self, config):
        self.address = int(str(config.get("address", "0x44")), 0)
        if self.address not in (0x44, 0x45):
            raise ValueError("Invalid SHT31 address")
        self.smbus = importlib.import_module("smbus2")
        self.bus = self.smbus.SMBus(int(config.get("bus", 1)))

    def read(self):
        self.bus.i2c_rdwr(self.smbus.i2c_msg.write(self.address, [0x24, 0x00]))
        time.sleep(0.02)
        msg = self.smbus.i2c_msg.read(self.address, 6)
        self.bus.i2c_rdwr(msg)
        b = list(msg)
        if sht_crc(b[:2]) != b[2] or sht_crc(b[3:5]) != b[5]:
            raise ValueError("SHT31 CRC mismatch")
        return {"temperature": round(-45 + 175 * (b[0]*256+b[1])/65535, 2),
                "humidity": round(100 * (b[3]*256+b[4])/65535, 2)}

    def close(self):
        self.bus.close()


class BH1750:
    def __init__(self, config):
        self.address = int(str(config.get("address", "0x23")), 0)
        if self.address not in (0x23, 0x5c):
            raise ValueError("Invalid BH1750 address")
        self.smbus = importlib.import_module("smbus2")
        self.bus = self.smbus.SMBus(int(config.get("bus", 1)))

    def read(self):
        self.bus.write_byte(self.address, 0x20)
        time.sleep(0.18)
        msg = self.smbus.i2c_msg.read(self.address, 2)
        self.bus.i2c_rdwr(msg)
        b = list(msg)
        return round((b[0]*256+b[1])/1.2, 1)

    def close(self):
        self.bus.close()


DRIVERS = {"motion": Motion, "mlx90614": FloorTemperature,
           "reed": ReedContact, "sht31": SHT31, "bh1750": BH1750}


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
            if kind in ("motion", "reed"):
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
