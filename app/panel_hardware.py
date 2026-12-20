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


DISPLAY_DRIVERS = {"ili9341": ILI9341Display}
TOUCH_DRIVERS = {"xpt2046": XPT2046Touch}

def open_display(name):
    return DISPLAY_DRIVERS[name]()

def open_touch(name):
    return TOUCH_DRIVERS[name]()
