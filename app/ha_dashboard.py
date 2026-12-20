"""Dashboard URL handling and non-invasive configuration diagnostics.

No proxy, network requests, credentials or bypass of Home Assistant frame policy.
"""
import re
from urllib.parse import urlsplit
from app.panel_core import validate_dashboard_path

def origin(url):
    if not isinstance(url,str) or not url:
        return ""
    try:
        u=urlsplit(url)
        if (u.scheme not in ("http","https") or not u.hostname or
            u.username is not None or u.password is not None or u.query or
            u.fragment or u.path not in ("","/") or
            not re.fullmatch(r"[a-zA-Z0-9.:-]+",u.hostname)):
            return ""
        host="["+u.hostname+"]" if ":" in u.hostname else u.hostname
        port=u.port
        if port is not None and not 1<=port<=65535:
            return ""
        return f"{u.scheme}://{host}"+(f":{port}" if port is not None else "")
    except ValueError:
        return ""

def status(ha_url,web_cfg):
    base=origin(ha_url)
    if not web_cfg.get("enabled"):
        reason="web_disabled"
    elif not web_cfg.get("ha_embed"):
        reason="disabled"
    elif not base:
        reason="ha_missing"
    elif web_cfg.get("tls") and base.startswith("http:"):
        reason="mixed_content"
    else:
        reason="ready"
    return {"state":reason,"origin":base if reason=="ready" else "",
            "ha_origin":base,"requires_browser_login":True,
            "frame_policy_verified":False}

def card_view(card,info):
    path=validate_dashboard_path(card.get("dashboard_path",""))
    if not path:
        return {**card,"dashboard_url":"","dashboard_state":"not_configured"}
    return {**card,"dashboard_url":info["origin"]+path if info["origin"] else "",
            "dashboard_state":info["state"]}

def normalize_path(value,ha_url):
    """Allow pasting full URL only when it belongs to configured HA origin."""
    if not isinstance(value,str):
        raise ValueError("Invalid dashboard path")
    if value.startswith(("https://","http://")):
        u=urlsplit(value)
        if u.query or u.fragment or u.username is not None or u.password is not None:
            raise ValueError("Dashboard URL must not contain credentials, query or fragment")
        base=origin(ha_url)
        if not base or origin(f"{u.scheme}://{u.netloc}")!=base:
            raise ValueError("Dashboard URL must belong to configured Home Assistant server")
        value=u.path
    return validate_dashboard_path(value)
