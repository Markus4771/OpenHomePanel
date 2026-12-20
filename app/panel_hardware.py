"""Display and touch backends; logical UI coordinates are 320 x 240."""
import time
from statistics import median

from app.hardware_profile import load, SIZES

class ILI9341Display:
    driver = "ili9341"

    def __init__(self):
        import RPi.GPIO as GPIO
        from luma.core.interface.serial import spi
        from luma.lcd import device
        cfg = load()
        self.gpio = GPIO
        self.cfg = cfg
        GPIO.setmode(GPIO.BCM)
        class Adapter:
            def __getattr__(self, name):
                return getattr(GPIO, name)
            def setup(self, channel, direction, *args, **kwargs):
                if direction == GPIO.OUT and kwargs.get("initial") is None and not args:
                    kwargs["initial"] = (GPIO.HIGH if cfg["active_low"] else GPIO.LOW) if channel == cfg["backlight"] else GPIO.HIGH if channel == cfg["reset"] else GPIO.LOW
                return GPIO.setup(channel, direction, *args, **kwargs)
        serial = spi(gpio=Adapter(), port=0, device=cfg["display_cs"],
                     gpio_DC=cfg["dc"], gpio_RST=cfg["reset"],
                     bus_speed_hz=cfg["display_speed"])
        width, height = (cfg["width"], cfg["height"]) if cfg["width"] else SIZES[self.driver]
        self.device = getattr(device, self.driver)(
            serial, width=width, height=height, rotate=cfg["rotate"],
            gpio_LIGHT=cfg["backlight"], active_low=cfg["active_low"], gpio=Adapter())
        self.enabled = True
        self.brightness = cfg["brightness"]
        self.pwm = None
        if cfg["pwm_enabled"]:
            try:
                self.pwm = GPIO.PWM(cfg["backlight"], cfg["pwm_hz"])
                self.pwm.start(self._duty())
            except Exception:
                if self.pwm is not None:
                    self.pwm.stop()
                self.device.cleanup()
                raise

    def display(self, image):
        from PIL import ImageOps
        self.device.display(ImageOps.pad(image, self.device.size, color="black"))

    def _duty(self):
        value = self.brightness if self.enabled else 0
        return 100-value if self.cfg["active_low"] else value

    def set_brightness(self, value):
        if self.pwm is None or type(value) is not int or not 1 <= value <= 100:
            raise ValueError("Unsupported brightness")
        self.brightness = value
        self.pwm.ChangeDutyCycle(self._duty())

    def power(self, enabled):
        self.enabled = bool(enabled)
        if self.pwm is not None:
            self.pwm.ChangeDutyCycle(self._duty())
        else:
            level = self.enabled != self.cfg["active_low"]
            self.gpio.output(self.cfg["backlight"], self.gpio.HIGH if level else self.gpio.LOW)

    def close(self):
        try:
            if self.pwm is not None:
                self.pwm.stop()
                self.gpio.output(self.cfg["backlight"], self.gpio.HIGH if self.cfg["active_low"] else self.gpio.LOW)
        finally:
            self.device.cleanup()


class XPT2046Touch:
    def __init__(self):
        import RPi.GPIO as GPIO
        import spidev
        self.gpio = GPIO
        GPIO.setmode(GPIO.BCM)
        self.cfg = load()
        self.irq = self.cfg["touch_irq"]
        GPIO.setup(self.irq, GPIO.IN, pull_up_down=GPIO.PUD_UP)
        self.bus = spidev.SpiDev()
        try:
            self.bus.open(0, self.cfg["touch_cs"])
            self.bus.max_speed_hz = self.cfg["touch_speed"]
            self.bus.mode = 0
        except Exception:
            self.bus.close()
            GPIO.cleanup(self.irq)
            raise

    def pressed(self):
        return self.gpio.input(self.irq) == self.gpio.LOW

    def close(self):
        self.bus.close()
        self.gpio.cleanup(self.irq)

    def read(self, gesture=False):
        return _press(self.bus, gesture, self.irq, self.cfg["affine"])

    def raw_sample(self):
        from app.touch_test import read_adc
        values=[]
        for _ in range(12):
            if not self.pressed():
                break
            rx,ry=read_adc(self.bus,0xD0),read_adc(self.bus,0x90)
            if 0<rx<4095 and 0<ry<4095:
                values.append((rx,ry))
            time.sleep(0.01)
        if len(values)<5:
            return None
        if any(max(p[i] for p in values)-min(p[i] for p in values)>160 for i in (0,1)):
            return None
        return tuple(int(median(p[i] for p in values)) for i in (0,1))


def _press(bus, gesture, irq, affine):
    import RPi.GPIO as GPIO
    from app.touch_test import read_adc
    a,b,c,d,e,f = affine
    def map_touch(rx, ry):
        return max(0,min(319,round(a*rx+b*ry+c))), max(0,min(239,round(d*rx+e*ry+f)))
    # Collect short bursts immediately; accept ordinary short taps.
    values=[]
    start=time.monotonic()
    released=None
    while time.monotonic()-start<0.25:
        if GPIO.input(irq)==GPIO.LOW:
            released=None
            rx,ry=read_adc(bus,0xD0),read_adc(bus,0x90)
            if 0<rx<4095 and 0<ry<4095:
                values.append(map_touch(rx,ry))
        else:
            if released is None:
                released=time.monotonic()
            elif time.monotonic()-released>=0.025:
                break
        time.sleep(0.005)
    point=None
    if len(values)>=3:
        tail=values[-9:]
        point=tuple(int(median(p[i] for p in tail)) for i in (0,1))
        if gesture and len(values)>=6:
            dx=median(p[0] for p in values[-3:])-median(p[0] for p in values[:3])
            dy=median(p[1] for p in values[-3:])-median(p[1] for p in values[:3])
            if abs(dx)>=55 and abs(dx)>abs(dy)*1.5:
                return (-1 if dx<0 else -2, -1)
    print(f"Touch: {point}, samples={len(values)}",flush=True)
    return point


class AlternateSPI(ILI9341Display):
    driver = "st7789"


class ILI9488Display(AlternateSPI):
    driver = "ili9488"
    size = (480, 320)


class FramebufferDisplay:
    """Linux fbdev, little endian RGB565 or XRGB8888, with kernel stride."""
    def __init__(self):
        import fcntl
        import struct
        from pathlib import Path
        self.file = open("/dev/fb0", "r+b", buffering=0)
        self.enabled = True
        try:
            var = bytearray(160)
            fcntl.ioctl(self.file.fileno(), 0x4600, var, True)
            v = struct.unpack("=40I", var)
            self.width, self.height, _, _, self.xoffset, self.yoffset, self.bpp = v[:7]
            self.stride = int(Path("/sys/class/graphics/fb0/stride").read_text())
            fields = tuple(v[8:17])
            if self.bpp == 32 and fields == (16,8,0,8,8,0,0,8,0):
                self.mode = "BGRX"
            elif self.bpp == 16 and fields == (11,5,0,5,6,0,0,5,0):
                self.mode = "BGR;16"
            else:
                raise ValueError("Unsupported framebuffer pixel format")
            if not 1 <= self.width <= 4096 or not 1 <= self.height <= 2160:
                raise ValueError("Unsupported framebuffer dimensions")
            if self.stride < (self.xoffset+self.width)*(self.bpp//8):
                raise ValueError("Invalid framebuffer stride")
        except Exception:
            self.file.close()
            raise

    def display(self, image):
        from PIL import Image, ImageOps
        size = (self.width, self.height)
        image = ImageOps.pad(image.convert("RGB"), size, color="black") if self.enabled else Image.new("RGB", size)
        if self.bpp == 32:
            raw = image.tobytes("raw", "BGRX")
        else:
            import array
            raw = array.array("H", ((r>>3)<<11 | (g>>2)<<5 | b>>3 for r,g,b in image.getdata())).tobytes()
        row = self.width*(self.bpp//8)
        for y in range(self.height):
            self.file.seek((y+self.yoffset)*self.stride+self.xoffset*(self.bpp//8))
            self.file.write(raw[y*row:(y+1)*row])

    def power(self, enabled):
        from PIL import Image
        self.enabled = enabled
        if not enabled:
            self.display(Image.new("RGB", (320,240)))

    def close(self):
        self.file.close()


class NoTouch:
    def pressed(self):
        return False

    def read(self, gesture=False):
        return None

    def close(self):
        pass


DISPLAY_DRIVERS = {"ili9341": ILI9341Display, "st7789": AlternateSPI,
                   "ili9488": ILI9488Display, "framebuffer": FramebufferDisplay}
TOUCH_DRIVERS = {"xpt2046": XPT2046Touch, "none": NoTouch}

def open_display(name):
    return DISPLAY_DRIVERS[name]()

def open_touch(name):
    return TOUCH_DRIVERS[name]()
