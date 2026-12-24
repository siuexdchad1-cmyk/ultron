"""Device actions from a fixed list. The model picks a name; it never supplies a command or an address."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

ALLOWED = json.loads(Path(__file__).with_name("allowlist.json").read_text(encoding="utf-8"))
ALLOWLIST = {"open_site": set(ALLOWED["sites"]), "open_app": set(ALLOWED["apps"]), "run_task": set(ALLOWED["tasks"])}
ROOT = Path(__file__).resolve().parent.parent


def _lookup(kind: str, name: str):
    try:
        return ALLOWED[kind][name.strip().lower()]
    except KeyError:
        raise ValueError(f"'{name}' is not on the approved list") from None


def open_site(name: str, real: bool) -> str:
    url = _lookup("sites", name)
    if not real:
        return f"Simulated: would open {url}. Set DEVICE_MODE=real to do it."
    webbrowser.open(url)
    return f"Opened {url}"


def open_app(name: str, real: bool) -> str:
    choices = _lookup("apps", name)
    if not real:
        return f"Simulated: would open {name}. Set DEVICE_MODE=real to do it."
    program = next((path for path in map(shutil.which, choices) if path), None)
    if not program:
        raise ValueError(f"{name} is not installed on this laptop")
    subprocess.Popen([program])  # a fixed program with no arguments and no shell
    return f"Opened {name}"


def run_task(name: str, real: bool) -> str:
    command = [sys.executable if part == "{python}" else part for part in _lookup("tasks", name)]
    if not real:
        return f"Simulated: would run '{name}'. Set DEVICE_MODE=real to do it."
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    lines = (done.stdout or done.stderr).strip().splitlines()
    return f"'{name}' finished with code {done.returncode}: {lines[-1] if lines else 'no output'}"
