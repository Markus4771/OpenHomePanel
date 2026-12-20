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
from PIL import Image, ImageDraw, ImageFont
from app import __version__
from app.panel_hardware import open_display, open_touch
from app.panel_core import PanelCore
from app.mqtt_sensors import start_sensors
from app.web_display import start_web, stop_web
from app.web_admin import start_admin
from app.watchdog import heartbeat
from app.admin_maintenance import mark_ready
from app import touch_calibration, sensor_diagnostics, design, design_effects

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
@lru_cache(maxsize=16)
def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size=size)

DETAIL_SECONDS = 30
module_index = 0
control_index = 0
visible_controls = []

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

def draw_screen(display, core, settings="home", timeout=60):
    global visible_controls, control_index
    online, cards = core.snapshot()
    visible_controls = []
    theme=design.load()
    image = Image.new("RGB", (320,240), theme["background"])
    d = ImageDraw.Draw(image)
    def label(x,y,s,size=16,color=None):
        color=color or theme["text"]
        size=max(10,round(size*theme["font_scale"]/100))
        s=str(s)
        width=min(304, 2*min(x,320-x)-8)
        while size>10 and d.textlength(s,font=font(size))>width:
            size-=1
        while len(s)>1 and d.textlength(s,font=font(size))>width:
            s=s[:-2]+"…"
            if len(s)<=2:
                break
        d.text((x,y),s,font=font(size),fill=color,anchor="mm")
    quality, address, uptime = system_info()
    label(90,13,"OpenHomePanel",13)
    label(235,13,"HA: online" if online else "HA: offline",12,theme["accent"] if online else theme["warning"])
    bars = 0 if quality is None or address == "-" else max(1,min(4,int((quality+17.5)//17.5)))
    for i in range(4):
        h=4+i*4
        d.rectangle((280+i*7,22-h,284+i*7,22),fill=theme["accent"] if i<bars else theme["muted"])
    d.line((12,28,308,28),fill=theme["muted"])
    if settings == "home":
        design_effects.draw(image,theme)
        label(160,55,datetime.now().strftime("%H:%M"),36)
        label(160,85,datetime.now().strftime("%d.%m.%Y"),15,theme["muted"])
        card=cards[module_index]
        title,value=card["title"],card["value"]
        d.rounded_rectangle((8,101,312,190),radius=theme["radius"],fill=theme["surface"])
        label(160,122,title,15 if theme["layout"]=="value_focus" else 20)
        label(160,154,value,29 if theme["layout"]=="value_focus" else 21)
        label(160,178,"Antippen für Details",12,theme["muted"])
        label(160,199,f"{module_index+1} / {len(cards)}",10,theme["muted"])
        for x,w,txt in [(8,66,"<"),(82,156,"System"),(246,66,">")]:
            d.rounded_rectangle((x,208,x+w,236),radius=theme["radius"],fill=theme["surface"])
            label(x+w//2,222,txt,15)
        display.display(image)
        return
    if settings == "module":
        card=cards[module_index]
        title,value=card["title"],card["value"]
        label(160,52,title,22)
        label(160,82,value,19)
        controls=card["controls"]
        if card["target"] is not None:
            label(160,108,f"Soll: {card['target']}°",17)
        if controls:
            control_index %= len(controls)
            if card["entity"].startswith("climate."):
                for i,control in enumerate(controls):
                    x=8+i*156
                    d.rounded_rectangle((x,125,x+148,169),radius=theme["radius"],fill=theme["surface"])
                    label(x+74,147,control["label"],23)
                    visible_controls.append((x,125,x+148,169,control["value"]))
            else:
                d.rounded_rectangle((8,125,65,169),radius=theme["radius"],fill=theme["surface"])
                label(36,147,"<",18)
                d.rounded_rectangle((73,125,247,169),radius=theme["radius"],fill=theme["surface"])
                label(160,140,controls[control_index]["label"],16)
                label(160,157,"Übernehmen",11)
                d.rounded_rectangle((255,125,312,169),radius=theme["radius"],fill=theme["surface"])
                label(283,147,">",18)
                visible_controls.append((73,125,247,169,controls[control_index]["value"]))
        else:
            label(160,142,"Bedienung nicht verfügbar",13,theme["muted"])
        label(160,182,card["feedback"] or card["entity"] or "Keine Entität zugewiesen",12,theme["muted"])
        d.rounded_rectangle((8,195,312,236),radius=theme["radius"],fill=theme["surface"])
        label(160,215,"Zurück",18)
        display.display(image)
        return
    if settings:
        label(160,45,"System / Display",19)
        label(160,69,datetime.now().strftime("%d.%m.%Y %H:%M"),14)
        label(160,88,f"WLAN IP: {address}",14)
        label(160,107,f"Laufzeit: {uptime}  |  Basis {__version__}",13)
        d.rounded_rectangle((12,122,308,182),radius=theme["radius"],fill=theme["surface"])
        label(160,140,"Displayabschaltung",16)
        label(160,163,"Immer an" if timeout==0 else f"{timeout} Sek.",18)
        d.rounded_rectangle((12,190,308,232),radius=theme["radius"],fill=theme["surface"])
        label(160,211,"Startseite",20)
        display.display(image)
        return
def main():
    global module_index, control_index
    core=PanelCore()
    display=None
    touch=None
    sensors=None
    web=None
    admin=None
    settings="home"
    timeout=load_timeout()
    asleep=False
    rotation=True
    last_activity=time.monotonic()
    last_refresh=0
    next_module=time.monotonic()+core.duration(module_index)
    try:
        core.start()
        try:
            web=start_web(core)
        except Exception as exc:
            print(f'Web display unavailable: {type(exc).__name__}',flush=True)
        try:
            admin=start_admin(core)
        except Exception as exc:
            print(f'Web admin unavailable: {type(exc).__name__}',flush=True)
        hardware_path=STATE.parent / "hardware.json"
        hardware=json.loads(hardware_path.read_text()) if hardware_path.exists() else {}
        if hardware.get("display", "ili9341") != "none":
            try:
                display=open_display(hardware.get("display", "ili9341"))
                touch=open_touch(hardware.get("touch", "xpt2046"))
            except Exception as exc:
                print(f"Physical display unavailable: {type(exc).__name__}",flush=True)
                if touch is not None:
                    touch.close()
                    touch=None
                if display is not None:
                    display.close()
                    display=None
        try:
            sensors=start_sensors(core.modules if display is not None else None,
                                  getattr(display, 'pwm', None) is not None)
        except Exception as exc:
            sensor_diagnostics.mqtt("error", type(exc).__name__)
            print(f"Sensor bridge unavailable: {type(exc).__name__}",flush=True)
        if display is None:
            mark_ready()
            print("Panel running in headless mode.",flush=True)
            while True:
                heartbeat()
                if touch_calibration.status()["state"] in ("requested","running"):
                    touch_calibration.fail("Kein physisches Display verfügbar")
                time.sleep(1)
        draw_screen(display,core,settings,timeout)
        mark_ready()
        print("Panel ready. No local heating control.",flush=True)
        while True:
            heartbeat()
            now=time.monotonic()
            if touch_calibration.status()["state"] in ("requested","running"):
                try:
                    active=touch_calibration.step(display,touch)
                except Exception:
                    touch_calibration.fail("Hardwarefehler während der Kalibrierung")
                    active=False
                asleep=False
                last_activity=now
                last_refresh=0
                next_module=now+core.duration(module_index)
                if active:
                    time.sleep(0.03)
                    continue
            remote=sensors.display if sensors is not None else None
            if remote is not None:
                for key,value in remote.drain():
                    if key == "power":
                        display.power(value)
                        asleep=not value
                        last_activity=now
                        last_refresh=0
                    elif key == "brightness" and getattr(display, "pwm", None) is not None:
                        display.set_brightness(value)
                    elif key == "rotation":
                        rotation=value
                        next_module=now+core.duration(module_index)
                    elif key == "timeout":
                        timeout=value
                        last_activity=now
                        try:
                            save_timeout(timeout)
                        except OSError:
                            print("Cannot save MQTT timeout",flush=True)
                    elif key == "module":
                        module_index=value
                        settings="home"
                        next_module=now+core.duration(module_index)
                        last_refresh=0
                remote.publish(not asleep,rotation,timeout,module_index,getattr(display, 'brightness', None))
            if asleep:
                if touch.pressed():
                    display.power(True)
                    asleep=False
                    while touch.pressed():
                        heartbeat()
                        time.sleep(0.02)
                    time.sleep(0.08)
                    last_activity=time.monotonic()
                    last_refresh=0
                    next_module=time.monotonic()+core.duration(module_index)
                    draw_screen(display,core,settings,timeout)
                else:
                    time.sleep(0.03)
                continue
            if settings == "home" and rotation and now>=next_module:
                module_index=(module_index+1)%len(core.modules)
                next_module=now+core.duration(module_index)
                last_refresh=0
            elif settings == "module" and now-last_activity>=DETAIL_SECONDS:
                settings="home"
                next_module=now+core.duration(module_index)
                last_refresh=0
            if timeout and now-last_activity>=timeout:
                display.power(False)
                asleep=True
                continue
            refresh_interval=0.25 if settings=="home" and design_effects.active(design.load()) else 2
            if now-last_refresh>=refresh_interval:
                draw_screen(display,core,settings,timeout)
                last_refresh=now
            if not touch.pressed():
                time.sleep(0.03)
                continue
            last_activity=now
            point=touch.read(gesture=settings == "home")
            if point is None:
                continue
            x,y=point
            old_timeout=timeout
            if settings == "home":
                if y==-1 and x in (-1,-2):
                    module_index=(module_index+(1 if x==-1 else -1))%len(core.modules)
                elif 208<=y<=236:
                    if 8<=x<=74:
                        module_index=(module_index-1)%len(core.modules)
                    elif 246<=x<=312:
                        module_index=(module_index+1)%len(core.modules)
                    elif 82<=x<=238:
                        settings=True
                elif 8<=x<=312 and 101<=y<=190:
                    settings="module"
                    control_index=0
                next_module=time.monotonic()+core.duration(module_index)
                draw_screen(display,core,settings,timeout)
            elif settings == "module":
                if 8<=x<=312 and 195<=y<=236:
                    settings="home"
                    next_module=time.monotonic()+core.duration(module_index)
                elif 125<=y<=169:
                    _, cards=core.snapshot()
                    card=cards[module_index]
                    if not card["entity"].startswith("climate.") and card["controls"]:
                        if 8<=x<=65:
                            control_index=(control_index-1)%len(card["controls"])
                        elif 255<=x<=312:
                            control_index=(control_index+1)%len(card["controls"])
                    for x1,y1,x2,y2,value in visible_controls:
                        if x1<=x<=x2 and y1<=y<=y2:
                            core.command(module_index,value)
                            break
                draw_screen(display,core,settings,timeout)
            elif settings is True:
                if 12<=x<=308 and 122<=y<=182:
                    timeout=TIMEOUTS[(TIMEOUTS.index(timeout)+1)%len(TIMEOUTS)]
                elif 12<=x<=308 and 190<=y<=232:
                    settings="home"
                    next_module=time.monotonic()+core.duration(module_index)
                if timeout!=old_timeout:
                    try:
                        save_timeout(timeout)
                    except OSError as exc:
                        print(f"Cannot save display timeout: {exc}",flush=True)
                draw_screen(display,core,settings,timeout)
            while touch.pressed():
                heartbeat()
                time.sleep(0.02)
            time.sleep(0.04)
            last_activity=time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        stop_web(admin)
        stop_web(web)
        core.close()
        if sensors is not None:
            sensors.close()
        try:
            if touch is not None:
                touch.close()
        finally:
            if display is not None:
                display.close()

if __name__=="__main__":
    main()
