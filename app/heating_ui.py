"""Home Assistant display panel. No local heating logic or relay outputs."""
import time
import json
import os
import socket
import fcntl
import struct
from pathlib import Path
from datetime import datetime
from functools import lru_cache
from statistics import median
import RPi.GPIO as GPIO
import spidev
from PIL import Image, ImageDraw, ImageFont
from luma.core.interface.serial import spi
from luma.lcd.device import ili9341
from app import __version__
from app.display_test import GPIOAdapter
from app.touch_test import read_adc
from app.touch_verify import map_touch

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
@lru_cache(maxsize=16)
def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size=size)

MODULES = (
    ("Wetter", "Keine Wetterdaten"),
    ("Müllabfuhr", "Keine Termine"),
    ("Hausmodus", "Nicht verbunden"),
    ("Fußbodenheizung", "Nicht verbunden"),
    ("Energie", "Keine Daten"),
    ("Fenster / Alarm", "Keine Daten"),
)
MODULE_SECONDS = 10
DETAIL_SECONDS = 30
module_index = 0

STATE = Path.home() / ".config" / "openheatingcontrol" / "state.json"

TIMEOUTS = (15, 30, 60, 120, 300, 0)

def load_timeout():
    try:
        value = json.loads(STATE.read_text()).get("display_timeout", 60)
        if type(value) is int and value in TIMEOUTS:
            return value
    except (OSError, ValueError, AttributeError):
        pass
    return 60

def system_info():
    quality = None
    address = "-"
    try:
        for line in Path("/proc/net/wireless").read_text().splitlines()[2:]:
            name, sep, values = line.partition(":")
            if sep and name.strip() == "wlan0":
                quality = float(values.split()[1])
                break
    except (OSError, ValueError, IndexError):
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            address = socket.inet_ntoa(fcntl.ioctl(sock.fileno(), 0x8915, struct.pack("256s", b"wlan0"))[20:24])
    except OSError:
        pass
    try:
        seconds = int(float(Path("/proc/uptime").read_text().split()[0]))
        uptime = f"{seconds//86400}d {(seconds//3600)%24:02d}h {(seconds//60)%60:02d}m"
    except (OSError, ValueError, IndexError):
        uptime = "-"
    return quality, address, uptime

def save_timeout(timeout):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    with tmp.open("w") as stream:
        json.dump({"display_timeout": timeout}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, STATE)
    fd = os.open(STATE.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def draw_screen(display, settings="home", timeout=60):
    image = Image.new("RGB", (320,240), "#101820")
    d = ImageDraw.Draw(image)
    def label(x,y,s,size=16,color="white"):
        d.text((x,y),s,font=font(size),fill=color,anchor="mm")
    quality, address, uptime = system_info()
    label(90,13,"OpenHeatingControl",13)
    label(235,13,"HA: offline" if settings == "home" else datetime.now().strftime("%H:%M"),12)
    bars = 0 if quality is None or address == "-" else max(1,min(4,int((quality+17.5)//17.5)))
    for i in range(4):
        h=4+i*4
        d.rectangle((280+i*7,22-h,284+i*7,22),fill="#7ce4a2" if i<bars else "#405261")
    d.line((12,28,308,28),fill="#405261")
    if settings == "home":
        label(160,55,datetime.now().strftime("%H:%M"),36)
        label(160,85,datetime.now().strftime("%d.%m.%Y"),15,"#aabaca")
        title,value=MODULES[module_index]
        d.rounded_rectangle((8,101,312,190),radius=8,fill="#294252")
        label(160,122,title,20)
        label(160,154,value,21)
        label(160,178,"Antippen für Details",12,"#aabaca")
        for i in range(len(MODULES)):
            x=125+i*14
            d.ellipse((x,196,x+7,203),fill="#7ce4a2" if i==module_index else "#405261")
        for x,w,txt in [(8,66,"<"),(82,156,"System"),(246,66,">")]:
            d.rounded_rectangle((x,208,x+w,236),radius=5,fill="#294252")
            label(x+w//2,222,txt,15)
        display.display(image)
        return
    if settings == "module":
        title,value=MODULES[module_index]
        label(160,52,title,22)
        label(160,105,value,19)
        label(160,142,"Home Assistant noch nicht verbunden",13,"#aabaca")
        d.rounded_rectangle((8,195,312,236),radius=6,fill="#294252")
        label(160,215,"Zurück",18)
        display.display(image)
        return
    if settings:
        label(160,45,"System / Display",19)
        label(160,69,datetime.now().strftime("%d.%m.%Y %H:%M"),14)
        label(160,88,f"WLAN IP: {address}",14)
        label(160,107,f"Laufzeit: {uptime}  |  Basis {__version__}",13)
        d.rounded_rectangle((12,122,308,182),radius=8,fill="#294252")
        label(160,140,"Displayabschaltung",16)
        label(160,163,"Immer an" if timeout==0 else f"{timeout} Sek.",18)
        d.rounded_rectangle((12,190,308,232),radius=8,fill="#294252")
        label(160,211,"Startseite",20)
        display.display(image)
        return
def press(bus, gesture=False):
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

def main():
    global module_index
    GPIO.setmode(GPIO.BCM)
    display=None
    bus=spidev.SpiDev()
    settings="home"
    timeout=load_timeout()
    asleep=False
    last_activity=time.monotonic()
    last_refresh=0
    next_module=time.monotonic()+MODULE_SECONDS
    try:
        serial=spi(gpio=GPIOAdapter(),port=0,device=0,gpio_DC=22,gpio_RST=17,bus_speed_hz=8000000)
        display=ili9341(serial,width=320,height=240,rotate=0,gpio_LIGHT=18,active_low=True,gpio=GPIOAdapter())
        GPIO.setup(27,GPIO.IN,pull_up_down=GPIO.PUD_UP)
        bus.open(0,1)
        bus.max_speed_hz=1_000_000
        bus.mode=0
        draw_screen(display,settings,timeout)
        print("Panel ready. No local heating control.",flush=True)
        while True:
            now=time.monotonic()
            if asleep:
                if GPIO.input(27)==GPIO.LOW:
                    GPIO.output(18,GPIO.LOW)
                    asleep=False
                    while GPIO.input(27)==GPIO.LOW:
                        time.sleep(0.02)
                    time.sleep(0.08)
                    last_activity=time.monotonic()
                    last_refresh=0
                    next_module=time.monotonic()+MODULE_SECONDS
                    draw_screen(display,settings,timeout)
                else:
                    time.sleep(0.03)
                continue
            if settings == "home" and now>=next_module:
                module_index=(module_index+1)%len(MODULES)
                next_module=now+MODULE_SECONDS
                last_refresh=0
            elif settings == "module" and now-last_activity>=DETAIL_SECONDS:
                settings="home"
                next_module=now+MODULE_SECONDS
                last_refresh=0
            if timeout and now-last_activity>=timeout:
                GPIO.output(18,GPIO.HIGH)
                asleep=True
                continue
            if now-last_refresh>=10:
                draw_screen(display,settings,timeout)
                last_refresh=now
            if GPIO.input(27)!=GPIO.LOW:
                time.sleep(0.03)
                continue
            last_activity=now
            point=press(bus, gesture=settings == "home")
            if point is None:
                continue
            x,y=point
            old_timeout=timeout
            if settings == "home":
                if y==-1 and x in (-1,-2):
                    module_index=(module_index+(1 if x==-1 else -1))%len(MODULES)
                elif 208<=y<=236:
                    if 8<=x<=74:
                        module_index=(module_index-1)%len(MODULES)
                    elif 246<=x<=312:
                        module_index=(module_index+1)%len(MODULES)
                    elif 82<=x<=238:
                        settings=True
                elif 8<=x<=312 and 101<=y<=190:
                    settings="module"
                next_module=time.monotonic()+MODULE_SECONDS
                draw_screen(display,settings,timeout)
            elif settings == "module":
                if 8<=x<=312 and 195<=y<=236:
                    settings="home"
                    next_module=time.monotonic()+MODULE_SECONDS
                    draw_screen(display,settings,timeout)
            elif settings is True:
                if 12<=x<=308 and 122<=y<=182:
                    timeout=TIMEOUTS[(TIMEOUTS.index(timeout)+1)%len(TIMEOUTS)]
                elif 12<=x<=308 and 190<=y<=232:
                    settings="home"
                    next_module=time.monotonic()+MODULE_SECONDS
                if timeout!=old_timeout:
                    try:
                        save_timeout(timeout)
                    except OSError as exc:
                        print(f"Cannot save display timeout: {exc}",flush=True)
                draw_screen(display,settings,timeout)
            while GPIO.input(27)==GPIO.LOW:
                time.sleep(0.02)
            time.sleep(0.04)
            last_activity=time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        bus.close()
        if display is not None:
            display.cleanup()
        GPIO.cleanup()

if __name__=="__main__":
    main()
