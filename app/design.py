"""Shared visual settings for browser and physical display."""
import json
import re
from app.panel_core import CONFIG

ROOT=CONFIG.parent
COLORS=("background","surface","text","muted","accent","warning")
PRESETS={
    "Dunkel":{"background":"#101820","surface":"#294252","text":"#ffffff","muted":"#aabaca","accent":"#7ce4a2","warning":"#ffb45c"},
    "Hell":{"background":"#f2f5f8","surface":"#dce7ed","text":"#172b39","muted":"#425767","accent":"#166534","warning":"#9a3412"},
    "Mitternacht":{"background":"#0b1020","surface":"#202c4c","text":"#f1f5ff","muted":"#bac8e3","accent":"#84caff","warning":"#ffd08a"},
    "Kontrast":{"background":"#000000","surface":"#202020","text":"#ffffff","muted":"#e0e0e0","accent":"#8aff80","warning":"#ffd000"},
}
DEFAULT={**PRESETS["Dunkel"],"font_scale":100,"layout":"standard","radius":8,"effect":"off","effect_intensity":30,"effect_interval":60,"effect_list":[],"effect_duration":10,"effect_speed":100,"effect_start":0,"effect_end":0,"effect_size":100}

def validate(data):
    if not isinstance(data,dict):
        raise ValueError("Invalid design")
    cfg={**DEFAULT,**{k:data[k] for k in DEFAULT if k in data}}
    for key in COLORS:
        if not isinstance(cfg[key],str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",cfg[key]):
            raise ValueError("Invalid color")
        cfg[key]=cfg[key].lower()
    if type(cfg["font_scale"]) is not int or not 80<=cfg["font_scale"]<=120:
        raise ValueError("Invalid font scale")
    if type(cfg["radius"]) is not int or not 0<=cfg["radius"]<=16:
        raise ValueError("Invalid radius")
    if cfg["layout"] not in ("standard","value_focus"):
        raise ValueError("Invalid layout")
    if cfg["effect"] not in ("sequence","random","off","auto","snow","rabbit","leaves","stars","tree","santa","advent","fireworks","butterflies","rain","fish","fire","matrix","planets","hearts","balloons","sun","clouds","pumpkin","train"):
        raise ValueError("Invalid effect")
    if type(cfg["effect_intensity"]) is not int or not 10<=cfg["effect_intensity"]<=100:
        raise ValueError("Invalid intensity")
    if type(cfg["effect_interval"]) is not int or cfg["effect_interval"] not in (30,60,300,600):
        raise ValueError("Invalid interval")
    allowed=("snow","rabbit","leaves","stars","tree","santa","advent","fireworks","butterflies","rain","fish","fire","matrix","planets","hearts","balloons","sun","clouds","pumpkin","train")
    items=cfg["effect_list"]
    if not isinstance(items,list) or len(items)>len(allowed) or any(not isinstance(x,str) or x not in allowed for x in items) or len(set(items))!=len(items):
        raise ValueError("Invalid effect list")
    cfg["effect_list"]=list(items)
    if cfg["effect"] in ("sequence","random") and not items:
        raise ValueError("Select at least one effect")
    for key,lo,hi in (("effect_duration",3,30),("effect_speed",50,200),("effect_size",50,150),("effect_start",0,1439),("effect_end",0,1439)):
        if type(cfg[key]) is not int or not lo<=cfg[key]<=hi:
            raise ValueError("Invalid effect setting")
    if cfg["effect_duration"]>cfg["effect_interval"]:
        raise ValueError("Duration exceeds interval")
    return cfg

def load():
    p=ROOT/"design.json"
    try:
        return validate(json.loads(p.read_text())) if p.exists() else dict(DEFAULT)
    except (OSError,ValueError,TypeError):
        return dict(DEFAULT)

def save(data,atomic_write):
    cfg=validate(data)
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    atomic_write(ROOT/"design.json",json.dumps(cfg,indent=2)+"\n")
    return {"saved":True,"design":cfg}
