"""Opt-in sensor inputs. No actuator or heating control."""
import importlib
import logging
import math
import re
from pathlib import Path
import time
from app.hardware_profile import reserved
from app import sensor_diagnostics

LOG = logging.getLogger(__name__)
# BCM pins reserved by the display, touch, SPI and I2C buses.
RESERVED = {0, 1, 2, 3, 7, 8, 9, 10, 11, 17, 18, 22, 27}


class Motion:
    def __init__(self, config):
        self.pin = int(config["pin"])
        if self.pin not in range(2, 28) or self.pin in reserved():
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
        if self.pin in reserved() or not 2 <= self.pin <= 27:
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


class DS18B20:
    def __init__(self, config):
        serial = config["serial"]
        if not re.fullmatch(r"28-[0-9a-f]{12}", serial):
            raise ValueError("Invalid 1-Wire ID")
        self.path = Path("/sys/bus/w1/devices") / serial / "w1_slave"

    def read(self):
        lines = self.path.read_text().splitlines()
        if len(lines) < 2 or not lines[0].endswith("YES"):
            raise ValueError("1-Wire CRC failed")
        value = int(lines[1].split("t=", 1)[1])/1000
        if not -55 <= value <= 125:
            raise ValueError("Temperature outside range")
        return value

    def close(self):
        pass


class BME280:
    """Linux IIO bme280 driver; requires kernel binding before use."""
    def __init__(self, config):
        bus = int(config.get("bus", 1))
        address = int(str(config.get("address", "0x76")), 0)
        if address not in (0x76, 0x77):
            raise ValueError("Invalid BME280 address")
        parent = Path("/sys/bus/i2c/devices") / f"{bus}-{address:04x}"
        devices = list(parent.glob("iio:device*"))
        if len(devices) != 1:
            raise OSError("BME280 IIO device missing")
        self.path = devices[0]

    def read(self):
        def read(name):
            return float((self.path / name).read_text())
        temperature = read("in_temp_input")/1000
        humidity = read("in_humidityrelative_input")/1000
        pressure = read("in_pressure_input")*10
        if not (-40 <= temperature <= 85 and 0 <= humidity <= 100 and 300 <= pressure <= 1100):
            raise ValueError("BME280 value outside range")
        return {"temperature": round(temperature, 2), "humidity": round(humidity, 2),
                "pressure": round(pressure, 2)}

    def close(self):
        pass


class LD2410(Motion):
    """Digital OUT pin, not UART engineering mode."""
    pass


DRIVERS = {"motion": Motion, "mlx90614": FloorTemperature,
           "reed": ReedContact, "sht31": SHT31, "bh1750": BH1750,
           "ds18b20": DS18B20, "bme280": BME280, "ld2410": LD2410}


class SensorManager:
    """Independent sampling and retry; publish via a supplied callback."""
    def __init__(self, configs, publish):
        self.publish = publish
        self.entries = []
        ids, pins = set(), set()
        blocked = reserved(configs)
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
            if kind in ("motion", "reed", "ld2410"):
                pin = int(config["pin"])
                if pin in pins or pin in blocked or pin not in range(2, 28):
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
            error = ""
            try:
                if entry["driver"] is None:
                    entry["driver"] = DRIVERS[config["type"]](config)
                value = entry["driver"].read()
            except Exception as exc:
                error = type(exc).__name__
                LOG.warning("Sensor %s unavailable", config["id"], exc_info=True)
                self._close(entry)
                entry["due"] = now + max(5, entry["interval"])
                value = None
            sensor_diagnostics.record(config, value, error)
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
