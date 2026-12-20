"""Run only the repository's fixed test suite, in a separate process."""
import os
import re
import sys
import time
import tempfile
import threading
import subprocess
from pathlib import Path
from app.admin_maintenance import PROJECT

LOCK=threading.Lock()
STATUS={"state":"idle","output":"","seconds":None,"total":None,"exit_code":None}
TIMEOUT=90

def status():
    with LOCK:
        return dict(STATUS)

def worker():
    start=time.monotonic()
    output=""
    code=None
    state="error"
    try:
        with tempfile.TemporaryDirectory(prefix="ohp-tests-") as home:
            # Do not inherit credentials, HOME, PYTHONPATH or service environment.
            env={"HOME":home,"XDG_CONFIG_HOME":home,"PATH":"/usr/bin:/bin",
                 "LANG":"C.UTF-8","PYTHONUNBUFFERED":"1","PYTHONDONTWRITEBYTECODE":"1"}
            p=subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-v"],
                             cwd=PROJECT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                             text=True,errors="replace",timeout=TIMEOUT)
            output=p.stdout
            code=p.returncode
            match=re.search(r"Ran (\d+) tests?",output)
            total=int(match.group(1)) if match else 0
            state="passed" if code==0 and total>0 and not re.search(r"skipped=[1-9]",output) else "failed" if code else "incomplete"
    except subprocess.TimeoutExpired as exc:
        output=(exc.stdout or b"")
        if isinstance(output,bytes):
            output=output.decode(errors="replace")
        output+="\nZeitlimit der Tests erreicht."
    except Exception as exc:
        output="Testausführung fehlgeschlagen: "+type(exc).__name__
    match=re.search(r"Ran (\d+) tests?",output)
    with LOCK:
        STATUS.update(state=state,output=output[-48000:],seconds=round(time.monotonic()-start,2),
                      total=int(match.group(1)) if match else None,exit_code=code)

def start():
    with LOCK:
        if STATUS["state"]=="running":
            raise ValueError("Tests laufen bereits")
        STATUS.update(state="running",output="",seconds=None,total=None,exit_code=None)
    threading.Thread(target=worker,daemon=True).start()
    return {"accepted":True}
