"""Local design profiles: data only, no executable content or credentials."""
import json
import re
from app import design

NAME=re.compile(r"[\w .-]{1,60}")
LIMIT=50

def validate_name(name):
    if not isinstance(name,str) or not NAME.fullmatch(name) or name!=name.strip() or not name:
        raise ValueError("Invalid profile name")
    return name

def validate_profiles(data):
    if not isinstance(data,dict) or len(data)>LIMIT:
        raise ValueError("Invalid profile collection")
    return {validate_name(name):design.validate(profile) for name,profile in data.items()}

def profiles():
    path=design.ROOT/"design-profiles.json"
    if not path.exists():
        return {}
    if path.stat().st_size>262144:
        raise ValueError("Profile collection too large")
    return validate_profiles(json.loads(path.read_text()))

def handle(action,data,atomic_write):
    if not isinstance(data,dict):
        raise ValueError("Invalid request")
    current=profiles()
    if action=="import":
        envelope=data.get("document")
        if not isinstance(envelope,dict) or type(envelope.get("format")) is not int or envelope["format"]!=1 or envelope.get("kind")!="openhomepanel-design":
            raise ValueError("Invalid import format")
        name=validate_name(data.get("name") or envelope.get("name"))
        profile=design.validate(envelope["design"])
    else:
        name=validate_name(data.get("name"))
        if action=="load":
            return {"profile":current[name]}
        if action=="export":
            return {"document":{"format":1,"kind":"openhomepanel-design","name":name,"design":current[name]}}
        if action=="save":
            profile=design.validate(data["profile"])
        elif action=="delete":
            if data.get("confirm") is not True:
                raise ValueError("Confirmation required")
            del current[name]
        else:
            raise ValueError("Invalid action")
    if action in ("save","import"):
        if name in current and data.get("overwrite") is not True:
            raise ValueError("Profile already exists")
        if name not in current and len(current)>=LIMIT:
            raise ValueError("Profile limit reached")
        current[name]=profile
    design.ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    atomic_write(design.ROOT/"design-profiles.json",json.dumps(current,ensure_ascii=False,indent=2)+"\n")
    return {"saved":True,"names":sorted(current)}
