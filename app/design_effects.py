"""Small decorative effects; no GPIO, network or automation actions."""
import math
from datetime import datetime, date, timedelta
from PIL import ImageDraw

EFFECTS=("off","auto","snow","rabbit","leaves","stars")

def easter(year):
    # Gregorian computus.
    a=year%19
    b,c=divmod(year,100)
    d,e=divmod(b,4)
    f=(b+8)//25
    g=(b-f+1)//3
    h=(19*a+b-d-g+15)%30
    i,k=divmod(c,4)
    l=(32+2*e+2*i-h-k)%7
    m=(a+11*h+22*l)//451
    month,day=divmod(h+l-7*m+114,31)
    return date(year,month,day+1)

def resolve(effect,day=None):
    if effect!="auto":
        return effect
    day=day or date.today()
    spring=easter(day.year)
    if spring-timedelta(days=14)<=day<=spring+timedelta(days=7):
        return "rabbit"
    if day.month in (12,1,2):
        return "snow"
    if day.month in (9,10,11):
        return "leaves"
    return "stars"

def phase(theme,now=None):
    now=now or datetime.now()
    effect=resolve(theme["effect"],now.date())
    elapsed=(now.hour*3600+now.minute*60+now.second+now.microsecond/1000000)%theme["effect_interval"]
    return effect,elapsed

def active(theme,now=None):
    effect,elapsed=phase(theme,now)
    return effect!="off" and elapsed<10

def draw(image,theme,now=None):
    effect,t=phase(theme,now)
    if effect=="off" or t>=10:
        return
    # Draw only in the clock's side margins, never over labels or controls.
    d=ImageDraw.Draw(image)
    n=2+theme["effect_intensity"]//10
    for i in range(n):
        side=i%2
        x=(10+(i*19+int(5*math.sin(t+i)))%47)+(258 if side else 0)
        y=33+(i*17+t*(9+i%3*3))%62
        if effect=="snow":
            r=1+i%3
            d.ellipse((x-r,y-r,x+r,y+r),fill=theme["muted"])
        elif effect=="leaves":
            d.ellipse((x-3,y-2,x+3,y+2),fill=("#b66c36","#e9ac52","#c47f43")[i%3])
        elif effect=="stars":
            r=1+int((1+math.sin(t*3+i))*1.5)
            d.line((x-r,y,x+r,y),fill=theme["accent"])
            d.line((x,y-r,x,y+r),fill=theme["accent"])
    if effect=="rabbit":
        # Hop through the left and right decorative margins, not the clock.
        side=0 if t<5 else 258
        x=side+18+int((t%5)*6)
        y=81-int(abs(math.sin(t*4))*12)
        d.ellipse((x-10,y-7,x+10,y+6),fill="#bf9b7d")
        d.ellipse((x+3,y-15,x+15,y-4),fill="#bf9b7d")
        d.ellipse((x+6,y-25,x+9,y-12),fill="#bf9b7d")
        d.ellipse((x+11,y-25,x+14,y-12),fill="#bf9b7d")
        d.ellipse((x-15,y-6,x-7,y+1),fill="#f3e8d6")
        d.point((x+12,y-11),fill="#29221e")
