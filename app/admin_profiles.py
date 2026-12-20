"""Named hardware profiles, stored locally without credentials."""
import json
import re
from app import admin_system
from app.hardware_profile import validate, DEFAULT

PATH = admin_system.ROOT / "hardware-profiles.json"
NAME = re.compile(r"[\w .-]{1,60}")


def profiles():
    custom = json.loads(PATH.read_text()) if PATH.exists() else {}
    return {"AZ-Touch Standard": dict(DEFAULT), **custom}


def handle(action, data, atomic_write):
    name = data.get("name")
    if not isinstance(name, str) or not NAME.fullmatch(name) or not name.strip():
        raise ValueError("Invalid profile name")
    current = profiles()
    if action == "load":
        return {"profile": current[name]}
    if name == "AZ-Touch Standard":
        raise ValueError("Built-in profile cannot be changed")
    current.pop("AZ-Touch Standard")
    if action == "save":
        if name in current and data.get("overwrite") is not True:
            raise ValueError("Profile already exists")
        if len(current) >= 50 and name not in current:
            raise ValueError("Too many profiles")
        current[name] = validate(data["profile"])
    elif action == "delete":
        del current[name]
    else:
        raise ValueError("Invalid action")
    PATH.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    atomic_write(PATH,json.dumps(current,ensure_ascii=False,indent=2)+"\n")
    return {"saved": True, "names": sorted(profiles())}
