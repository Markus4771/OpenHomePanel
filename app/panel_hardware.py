"""Display and touch backends; logical UI coordinates are 320 x 240."""
import time
from statistics import median

class ILI9341Display:
    def __init__(self):
        import RPi.GPIO as GPIO
        from luma.core.interface.serial import spi
        from luma.lcd.device import ili9341
        from app.display_test import GPIOAdapter
        self.gpio = GPIO
        GPIO.setmode(GPIO.BCM)
        serial = spi(gpio=GPIOAdapter(), port=0, device=0, gpio_DC=22,
                     gpio_RST=17, bus_speed_hz=8000000)
        self.device = ili9341(serial, width=320, height=240, rotate=0,
                              gpio_LIGHT=18, active_low=True, gpio=GPIOAdapter())

    def display(self, image):
        self.device.display(image)

    def power(self, enabled):
        self.gpio.output(18, self.gpio.LOW if enabled else self.gpio.HIGH)

    def close(self):
        self.device.cleanup()


class XPT2046Touch:
    def __init__(self):
        import RPi.GPIO as GPIO
        import spidev
        self.gpio = GPIO
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(27, GPIO.IN, pull_up_down=GPIO.PUD_UP)
        self.bus = spidev.SpiDev()
        try:
            self.bus.open(0, 1)
            self.bus.max_speed_hz = 1000000
            self.bus.mode = 0
        except Exception:
            self.bus.close()
            GPIO.cleanup(27)
            raise

    def pressed(self):
        return self.gpio.input(27) == self.gpio.LOW

    def close(self):
        self.bus.close()
        self.gpio.cleanup(27)

    def read(self, gesture=False):
        return _press(self.bus, gesture)


def _press(bus, gesture=False):
    import RPi.GPIO as GPIO
    from app.touch_test import read_adc
    from app.touch_verify import map_touch
    # Collect short bursts immediately; accept ordinary short taps.
    values=[]
    start=time.monotonic()
    released=None
    while time.monotonic()-start<0.25:
        if GPIO.input(27)==GPIO.LOW:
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
    size = (240, 240)

    def __init__(self):
        import RPi.GPIO as GPIO
        from luma.core.interface.serial import spi
        from luma.lcd import device
        from app.display_test import GPIOAdapter
        self.gpio = GPIO
        GPIO.setmode(GPIO.BCM)
        serial = spi(gpio=GPIOAdapter(), port=0, device=0, gpio_DC=22,
                     gpio_RST=17, bus_speed_hz=8000000)
        self.device = getattr(device, self.driver)(
            serial, width=self.size[0], height=self.size[1], rotate=0,
            gpio_LIGHT=18, active_low=True, gpio=GPIOAdapter())

    def display(self, image):
        from PIL import ImageOps
        self.device.display(ImageOps.pad(image, self.device.size, color="black"))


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
