"""Small decorative effects; no GPIO, network or automation actions."""
import math
import hashlib
from datetime import datetime, date, timedelta
from PIL import Image, ImageDraw

EFFECTS=("off","auto","snow","rabbit","leaves","stars","tree","santa","advent","fireworks","butterflies","rain","fish","fire","matrix","planets","hearts","balloons","sun","clouds","pumpkin","train")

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
    if (day.month,day.day) in ((12,31),(1,1)):
        return "fireworks"
    if day.month==12 and 24<=day.day<=26:
        return "tree"
    if day.month==12 and day.day<24:
        return "advent"
    if (day.month,day.day)==(10,31):
        return "pumpkin"
    if (day.month,day.day)==(2,14):
        return "hearts"
    if day.month in (3,4,5):
        return "butterflies"
    if day.month in (6,7,8):
        return "sun"
    if day.month in (12,1,2):
        return "snow"
    if day.month in (9,10,11):
        return "leaves"
    return "stars"

def phase(theme,now=None):
    now=now or datetime.now()
    minute=now.hour*60+now.minute
    start,end=theme.get("effect_start",0),theme.get("effect_end",0)
    seconds=minute*60+now.second+now.microsecond/1000000
    interval=theme["effect_interval"]
    slot=int(seconds//interval)
    elapsed=seconds%interval
    if start!=end and not (start<=minute<end if start<end else minute>=start or minute<end):
        return "off",elapsed
    mode=theme["effect"]
    if mode in ("sequence","random"):
        choices=theme["effect_list"]
        if not choices:
            return "off",elapsed
        index=now.date().toordinal()*(86400//interval)+slot
        if mode=="random":
            index=int.from_bytes(hashlib.sha256(str(index).encode()).digest()[:8],"big")
        effect=choices[index%len(choices)]
    else:
        effect=resolve(mode,now.date())
    return effect,elapsed

def active(theme,now=None):
    effect,elapsed=phase(theme,now)
    return effect!="off" and elapsed<theme.get("effect_duration",10)

def draw(image,theme,now=None):
    effect,elapsed=phase(theme,now)
    if effect=="off" or elapsed>=theme.get("effect_duration",10):
        return
    t=elapsed*theme.get("effect_speed",100)/100
    render_frame(image,theme,effect,t)

def render_frame(image,theme,effect,t):
    # Clip decoration to two fixed safe areas, preserving the clock/card.
    layer=Image.new("RGBA",(320,240))
    _draw_motifs(layer,theme,effect,t)
    scale=theme.get("effect_size",100)/100
    for left,right in ((0,64),(256,320)):
        tile=layer.crop((left,30,right,100))
        if scale!=1:
            w,h=tile.size
            resized=tile.resize((round(w*scale),round(h*scale)),Image.Resampling.BILINEAR)
            tile=Image.new("RGBA",(w,h))
            tile.paste(resized,((w-resized.width)//2,(h-resized.height)//2))
        image.paste(tile,(left,30),tile)

def _draw_motifs(image,theme,effect,t):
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

    # A pair of small decorative scenes in the clock margins.
    for cx in (32,288):
        cy=66
        a=t*2
        if effect=="tree":
            d.rectangle((cx-3,cy+13,cx+3,cy+22),fill="#986b43")
            for j in range(3):
                y=cy-23+j*12
                d.polygon([(cx,y),(cx-9-j*5,y+20),(cx+9+j*5,y+20)],fill="#328b54")
            for j in range(5):
                x=cx+(-1)**j*(3+j*2)
                y=cy-8+j*4
                d.ellipse((x-2,y-2,x+2,y+2),fill=("#ffd36a","#f06a66","#a0dfff")[(j+int(t*2))%3])
        elif effect=="advent":
            d.ellipse((cx-24,cy+7,cx+24,cy+20),fill="#367b45")
            for j in range(4):
                x=cx-15+j*10
                d.rectangle((x-3,cy-7,x+3,cy+12),fill="#bc4252")
                d.ellipse((x-2,cy-16-int(math.sin(a+j)*2),x+2,cy-7),fill="#ffcc58")
        elif effect=="santa":
            x=cx+int(math.sin(a)*8)
            d.ellipse((x-12,cy-1,x+12,cy+20),fill="#cf3e43")
            d.ellipse((x-9,cy-14,x+9,cy+4),fill="#f3c9a5")
            d.polygon([(x-11,cy-11),(x+11,cy-11),(x-4,cy-25)],fill="#cf3e43")
            d.rectangle((x-11,cy-13,x+11,cy-9),fill="#ffffff")
            d.ellipse((x-8,cy-5,x+8,cy+9),fill="#ffffff")
        elif effect=="fireworks":
            r=5+int((t%2)*10)
            for j in range(10):
                q=j*math.tau/10
                d.line((cx+math.cos(q)*r*.4,cy+math.sin(q)*r*.4,cx+math.cos(q)*r,cy+math.sin(q)*r),fill=("#ffc95c","#91d5ff","#ef8cb7")[j%3],width=2)
        elif effect=="butterflies":
            x=cx+int(math.sin(a)*12)
            y=cy+int(math.cos(a)*12)
            w=3+int(abs(math.sin(t*7))*7)
            d.ellipse((x-w-2,y-8,x-1,y+5),fill="#d98bbf")
            d.ellipse((x+1,y-8,x+w+2,y+5),fill="#f2bc62")
            d.line((x,y-6,x,y+7),fill=theme["text"],width=2)
        elif effect=="rain":
            for j in range(n):
                x=cx-19+(j*13)%38
                y=cy-24+(j*11+t*30)%48
                d.line((x,y,x-3,y+6),fill="#73b9ed",width=2)
        elif effect=="fish":
            x=cx+int(math.sin(a)*11)
            y=cy+int(math.cos(a)*8)
            d.ellipse((x-10,y-6,x+10,y+6),fill="#eab45c")
            d.polygon([(x-8,y),(x-18,y-7),(x-18,y+7)],fill="#eab45c")
            d.point((x+5,y-2),fill="#19232c")
            for j in range(3):
                yy=cy+20-(t*12+j*17)%47
                d.ellipse((cx+15,yy,cx+19,yy+4),outline="#99d5e5")
        elif effect=="fire":
            for j in range(3):
                x=cx-11+j*11
                h=15+int((1+math.sin(a*3+j))*9)
                d.polygon([(x-7,cy+19),(x-5,cy+3),(x,cy+19-h),(x+6,cy+5),(x+7,cy+19)],fill=("#e76a32","#ffb44d","#ffd968")[j])
            d.line((cx-18,cy+22,cx+18,cy+22),fill="#926145",width=4)
        elif effect=="matrix":
            for j in range(5):
                for k in range(3):
                    y=cy-24+(j*7+k*13+t*15)%48
                    d.text((cx-22+j*9,y),str((j+k+int(t*3))%2),fill="#4bc783")
        elif effect=="planets":
            d.ellipse((cx-19,cy-14,cx+19,cy+14),outline=theme["muted"])
            d.ellipse((cx-7,cy-7,cx+7,cy+7),fill="#f4bf66")
            x=cx+math.cos(a)*19
            y=cy+math.sin(a)*14
            d.ellipse((x-4,y-4,x+4,y+4),fill="#82b8e3")
        elif effect=="hearts":
            for j in range(3):
                x=cx-13+j*13
                y=cy+18-(t*9+j*17)%42
                d.ellipse((x-6,y-5,x,y+2),fill="#e87798")
                d.ellipse((x,y-5,x+6,y+2),fill="#e87798")
                d.polygon([(x-6,y),(x+6,y),(x,y+8)],fill="#e87798")
        elif effect=="balloons":
            for j in range(3):
                x=cx-13+j*13
                y=cy+12-(t*7+j*14)%36
                d.ellipse((x-5,y-8,x+5,y+5),fill=("#e4779d","#83c6ed","#e9c66c")[j])
                d.line((x,y+5,x-2,y+13),fill=theme["muted"])
        elif effect=="sun":
            d.ellipse((cx-10,cy-10,cx+10,cy+10),fill="#f4c759")
            for j in range(8):
                q=j*math.tau/8+t*.3
                d.line((cx+math.cos(q)*13,cy+math.sin(q)*13,cx+math.cos(q)*19,cy+math.sin(q)*19),fill="#f4c759",width=2)
        elif effect=="clouds":
            x=cx+int(math.sin(a*.5)*8)
            for dx,dy,r in ((-10,0,9),(0,-5,13),(10,1,8)):
                d.ellipse((x+dx-r,cy+dy-r,x+dx+r,cy+dy+r),fill=theme["muted"])
        elif effect=="pumpkin":
            d.ellipse((cx-19,cy-14,cx+19,cy+15),fill="#e58a32")
            d.rectangle((cx-3,cy-20,cx+3,cy-12),fill="#628c47")
            for dx in (-8,8):
                d.polygon([(cx+dx-4,cy-5),(cx+dx+4,cy-5),(cx+dx,cy-11)],fill="#553624")
            d.arc((cx-11,cy-1,cx+11,cy+9),0,180,fill="#553624",width=3)
        elif effect=="train":
            x=cx-12+int(t*8)%24
            d.line((cx-25,cy+17,cx+25,cy+17),fill=theme["muted"])
            d.rectangle((x-11,cy-3,x+11,cy+10),fill="#418ca6")
            d.rectangle((x-9,cy-12,x+1,cy+1),fill="#418ca6")
            d.rectangle((x+5,cy-8,x+9,cy-2),fill="#b66c36")
            for dx in (-7,7):
                d.ellipse((x+dx-4,cy+7,x+dx+4,cy+15),fill="#bd8c57")
