"""Web display settings; TLS does not grant LAN control or authentication."""
import ipaddress
import json
import ssl
from app.panel_core import CONFIG

ROOT=CONFIG.parent
DEFAULT={"enabled":False,"port":8765,"bind":"127.0.0.1","control":False,"tls":False,"ha_embed":False}


def validate(data):
    if not isinstance(data,dict):
        raise ValueError("Invalid web settings")
    cfg={**DEFAULT,**{k:data[k] for k in DEFAULT if k in data}}
    for key in ("enabled","control","tls","ha_embed"):
        if type(cfg[key]) is not bool:
            raise ValueError("Invalid flag")
    if type(cfg["port"]) is not int or not 1024<=cfg["port"]<=65535 or cfg["port"]==8766:
        raise ValueError("Invalid or reserved port")
    if not isinstance(cfg["bind"],str):
        raise ValueError("Invalid bind")
    address=ipaddress.IPv4Address(cfg["bind"])
    if not address.is_loopback and (not address.is_private or address.is_unspecified or address.is_link_local or address.is_multicast or address.is_reserved):
        raise ValueError("Specific private IPv4 address required")
    if not address.is_loopback and cfg["control"]:
        raise ValueError("LAN display is read-only")
    return cfg


def load():
    path=ROOT/"web.json"
    return validate(json.loads(path.read_text()) if path.exists() else {})


def context(cfg):
    if not cfg["tls"]:
        return None
    # Prefer dedicated web certificate; otherwise reuse the existing admin pair.
    cert,key=ROOT/"web.crt",ROOT/"web.key"
    if not cert.exists() and not key.exists():
        cert,key=ROOT/"admin.crt",ROOT/"admin.key"
    if key.stat().st_mode & 0o077:
        raise ValueError("TLS key must have mode 600")
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert,key)
    return ctx


def public():
    cfg=load()
    try:
        context({**cfg,"tls":True})
        available=True
    except (OSError,ValueError,ssl.SSLError):
        available=False
    return {"config":cfg,"tls_available":available}


def save(data,atomic_write):
    cfg=validate(data)
    if cfg["enabled"] and cfg["tls"]:
        context(cfg)
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    atomic_write(ROOT/"web.json",json.dumps(cfg,indent=2)+"\n")
    return {"saved":True,"restart_required":True}
