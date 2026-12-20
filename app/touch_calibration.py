"""Interactive calibration state shared by admin and main display loop."""
import math
import threading
import time
from statistics import median

TARGETS = ((24,24),(295,24),(295,215),(24,215),(160,120))
LOCK = threading.RLock()
STATE = {"state":"idle", "point":0, "message":""}
samples = []
deadline = 0


def fit(points):
    # Least squares with normalized ADC coordinates and pivoted elimination.
    rows = [(rx/4096, ry/4096, 1) for rx,ry in points]
    def solve(axis):
        a = [[sum(r[i]*r[j] for r in rows) for j in range(3)] +
             [sum(r[i]*t[axis] for r,t in zip(rows,TARGETS))] for i in range(3)]
        for i in range(3):
            p = max(range(i,3), key=lambda k: abs(a[k][i]))
            a[i],a[p] = a[p],a[i]
            if abs(a[i][i]) < 1e-8:
                raise ValueError("Messpunkte nicht ausreichend verteilt")
            d = a[i][i]
            a[i] = [v/d for v in a[i]]
            for j in range(3):
                if j != i:
                    d = a[j][i]
                    a[j] = [x-d*y for x,y in zip(a[j],a[i])]
        return [a[0][3]/4096,a[1][3]/4096,a[2][3]]
    coeff = solve(0)+solve(1)
    a,b,c,d,e,f = coeff
    errors = [math.hypot(a*x+b*y+c-u,d*x+e*y+f-v)
              for (x,y),(u,v) in zip(points,TARGETS)]
    if max(errors)>15 or abs(a*e-b*d)<1e-8:
        raise ValueError("Messabweichung zu gross; bitte wiederholen")
    return coeff, round(math.sqrt(sum(v*v for v in errors)/len(errors)),2)


def status():
    with LOCK:
        return dict(STATE)


def start():
    global deadline
    with LOCK:
        if STATE["state"] in ("requested","running"):
            raise ValueError("Kalibrierung läuft")
        samples.clear()
        STATE.clear()
        STATE.update(state="requested",point=0,message="Bitte Display berühren")
        deadline=time.monotonic()+120
        return status()


def cancel():
    with LOCK:
        STATE.update(state="cancelled",message="Abgebrochen; alte Kalibrierung bleibt erhalten")
        return status()


def fail(message):
    with LOCK:
        STATE.update(state="error",message=message)


def step(display,touch):
    """Called solely from the panel main loop; no concurrent hardware access."""
    from PIL import Image,ImageDraw
    with LOCK:
        if STATE["state"] not in ("requested","running"):
            return False
        if time.monotonic()>deadline:
            fail("Zeitlimit erreicht")
            return False
        if not hasattr(touch,"raw_sample"):
            fail("Kein XPT2046 verfügbar")
            return False
        if STATE["state"]=="requested":
            display.power(True)
            STATE.update(state="running",armed=False,drawn=False)
        index=STATE["point"]
        if not STATE["drawn"]:
            im=Image.new("RGB",(320,240),"#101820")
            draw=ImageDraw.Draw(im)
            x,y=TARGETS[index]
            draw.ellipse((x-10,y-10,x+10,y+10),outline="white",width=2)
            draw.line((x-14,y,x+14,y),fill="lime",width=2)
            draw.line((x,y-14,x,y+14),fill="lime",width=2)
            draw.text((160,80 if y>100 else 160),f"Kalibrierung {index+1}/5",fill="white",anchor="mm")
            draw.text((160,96 if y>100 else 176),"Kreuz antippen und loslassen",fill="white",anchor="mm")
            display.display(im)
            STATE["drawn"]=True
        if not touch.pressed():
            STATE["armed"]=True
            return True
        if not STATE["armed"]:
            return True
        raw=touch.raw_sample()
        if raw is None:
            return True
        samples.append(raw)
        STATE.update(point=index+1,armed=False,drawn=False)
        if len(samples)==len(TARGETS):
            try:
                coeff,error=fit(samples)
                STATE.update(state="review",affine=coeff,error_pixels=error,message="Messung fertig. Im Browser bestätigen.")
            except ValueError as exc:
                fail(str(exc))
        return True
