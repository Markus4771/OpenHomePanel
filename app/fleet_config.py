"""MQTT configuration proposals; no remote execution or automatic activation."""
import json
import re
import secrets
import threading
import time

LOCK = threading.Lock()
BRIDGE = None
PENDING = None
ID = re.compile(r"[a-z0-9_]{1,64}")
TOKEN = re.compile(r"[0-9a-f]{32}")
ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
TTL = 300
REVISION = re.compile(r"[0-9a-f]{40,64}")


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Invalid proposal")
    rotation = data.get("rotate_seconds", 10)
    modules = data.get("modules")
    if type(rotation) is not int or not 3 <= rotation <= 300:
        raise ValueError("Invalid rotation")
    if not isinstance(modules, list) or not 1 <= len(modules) <= 64:
        raise ValueError("Invalid modules")
    clean = []
    for m in modules:
        if not isinstance(m, dict):
            raise ValueError("Invalid module")
        item = {}
        for k, limit in (("title",120),("entity",150),("attribute",100),("unit",40)):
            v = m.get(k,"")
            if not isinstance(v,str) or len(v)>limit:
                raise ValueError("Invalid module field")
            item[k]=v
        if not item["title"].strip() or (item["entity"] and not ENTITY.fullmatch(item["entity"])):
            raise ValueError("Invalid title or entity")
        duration=m.get("duration",0)
        if type(duration) is not int or (duration!=0 and not 3<=duration<=300):
            raise ValueError("Invalid duration")
        enabled=m.get("enabled",True)
        if type(enabled) is not bool:
            raise ValueError("Invalid flag")
        item.update(duration=duration,enabled=enabled,control=False)
        clean.append(item)
    return {"rotate_seconds":rotation,"modules":clean}


def attach(bridge):
    global BRIDGE
    with LOCK:
        BRIDGE=bridge


def send(target, data, kind="config"):
    if not isinstance(target,str) or not ID.fullmatch(target):
        raise ValueError("Invalid target")
    if kind == "update":
        if not isinstance(data,str) or not REVISION.fullmatch(data):
            raise ValueError("Invalid revision")
        config={"revision":data}
    elif kind == "config":
        config=validate(data)
    else:
        raise ValueError("Invalid proposal type")
    with LOCK:
        bridge=BRIDGE
    if not bridge or not bridge.cfg.get("fleet_send") or not bridge.cfg.get("tls") or not bridge.cfg.get("username") or not bridge.connected.is_set():
        raise ValueError("Sending disabled or broker unavailable")
    if target==bridge.device:
        raise ValueError("Use local configuration for this device")
    token=secrets.token_hex(16)
    msg=json.dumps({"schema":1,"kind":kind,"id":token,"sender":bridge.device,"expires":int(time.time())+TTL,"config":config})
    if len(msg.encode())>32768:
        raise ValueError("Proposal too large")
    result=bridge.client.publish("openhomepanel/"+target+"/config/proposal",msg,qos=1,retain=False)
    if result.rc!=0:
        raise ValueError("Broker publish failed")
    return {"queued":True,"id":token}


def receive(bridge,message):
    global PENDING
    if not bridge.cfg.get("fleet_receive") or not bridge.cfg.get("tls") or not bridge.cfg.get("username") or message.topic!=bridge.base+"/config/proposal" or message.retain or len(message.payload)>32768:
        return
    try:
        msg=json.loads(message.payload)
        if not isinstance(msg,dict) or msg.get("schema")!=1:
            return
        if not TOKEN.fullmatch(msg.get("id","")) or not ID.fullmatch(msg.get("sender","")):
            return
        expires=msg.get("expires")
        if type(expires) is not int or not time.time()<expires<=time.time()+TTL+10:
            return
        kind=msg.get("kind","config")
        if kind=="update":
            revision=msg["config"]["revision"]
            if not isinstance(revision,str) or not REVISION.fullmatch(revision):
                return
            config={"revision":revision}
        elif kind=="config":
            config=validate(msg["config"])
        else:
            return
    except (ValueError,TypeError,KeyError):
        return
    with LOCK:
        if PENDING and PENDING["expires"]>time.time():
            return
        PENDING={"kind":kind,"id":msg["id"],"sender":msg["sender"],"expires":expires,"config":config}


def status():
    with LOCK:
        bridge=BRIDGE
        pending=PENDING if PENDING and PENDING["expires"]>time.time() else None
        return {"send_enabled":bool(bridge and bridge.cfg.get("fleet_send")),
                "receive_enabled":bool(bridge and bridge.cfg.get("fleet_receive")),
                "pending":pending}


def resolve(token, approve, apply, kind="config"):
    global PENDING
    with LOCK:
        if not PENDING or PENDING.get("kind","config")!=kind or PENDING["id"]!=token or PENDING["expires"]<=time.time():
            raise ValueError("Proposal expired or missing")
        if approve:
            apply(PENDING["config"])
        PENDING=None
    return {"saved":approve,"restart_required":approve}
