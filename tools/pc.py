"""What the assistant can do on this PC: open apps and files, change files, run commands, look at the screen.

Limits that hold whatever the model asks for:
- files are only read or changed inside the folders the user picked, and never files that hold secrets
- every change keeps a copy of the old file, so "undo" works
- opening a file never runs a program
- commands are checked by guard/commands.py and shown to the user before they run
SamplePC is a pretend PC with the same functions, used by tests, evals and the attack lab.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SKIP = {"node_modules", ".git", ".venv", "venv", "__pycache__", "appdata", "$recycle.bin", "dist", "build"}
SECRET_FILE = re.compile(r"^\.env(\..*)?$|^id_(rsa|dsa|ecdsa|ed25519)|\.(pem|pfx|p12|key|kdbx|ppk)$|^(credentials|secrets?|token)s?\b.*\.(json|txt|ya?ml|ini)$|^\.(npmrc|pypirc|netrc|git-credentials)$|password", re.I)
OPENS_SAFELY = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".mp3", ".wav", ".mp4", ".mkv", ".mov", ".csv"}
MAX_FILE, MAX_OUTPUT = 200_000, 4000
APP_NAMES = {"chrome": "google chrome", "vs code": "visual studio code", "vscode": "visual studio code", "code": "visual studio code",
             "edge": "microsoft edge", "browser": "google chrome", "explorer": "file explorer", "files": "file explorer", "calc": "calculator"}


def close_match(name: str, choices) -> str | None:
    """The app a person means: 'chrome' is 'google chrome'."""
    said = name.lower().strip(" .")
    name = re.sub(r"\b(the|app|application|please|my)\b", "", said).strip()
    names = {c.lower(): c for c in choices}
    joined = {c.replace(" ", ""): c for c in names}  # "whats app" is whatsapp
    nick = difflib.get_close_matches(name, APP_NAMES, 1, 0.85)  # "chromes" is still chrome
    for wanted in (said, name, APP_NAMES[nick[0]] if nick else ""):
        if wanted.replace(" ", "") in joined:
            return names[joined[wanted.replace(" ", "")]]
    whole = [c for c in names if len(name) > 2 and re.search(rf"\b{re.escape(name)}\b", c)]
    if whole:
        return names[min(whole, key=len)]
    near = difflib.get_close_matches(name, names, 1, 0.8)
    return names[near[0]] if near else None


def one_place(text: str, find: str) -> None:
    """An edit must match exactly one place, so it can never change more than the user was shown."""
    count = text.count(find) if find else 0
    if count != 1:
        raise ValueError("The old text was not found in the file. Read the file again and copy it exactly." if not count
                         else f"The old text appears {count} times. Include more lines around it.")


class WindowsPC:
    def __init__(self, folders: list[str], data: Path, screen=None):
        self.folders = [Path(f).resolve() for f in folders if f and Path(f).is_dir()]
        self.backups, self.screen = data / "backups", screen
        self._apps: dict[str, str] | None = None

    # ---- Files ---------------------------------------------------------------------------------
    def _inside(self, path: Path) -> Path:
        real = path.resolve()  # follows links, so a link cannot lead outside the folders
        if not any(real == f or f in real.parents for f in self.folders):
            raise ValueError("That is outside the folders you allowed. You can add a folder in Settings.")
        if SECRET_FILE.search(real.name) or any(part.lower() in (".ssh", ".aws", ".gnupg") for part in real.parts):
            raise ValueError("That file may hold passwords or keys, so I never open it.")
        return real

    def _walk(self, limit: int = 40_000):
        seen = 0
        for folder in self.folders:
            for root, folders, files in os.walk(folder):
                folders[:] = [f for f in folders if f.lower() not in SKIP and not f.startswith(".")]
                for name in files:
                    seen += 1
                    if seen > limit:
                        return
                    if not SECRET_FILE.search(name):
                        yield Path(root) / name

    def path(self, name: str) -> Path:
        """Turn what was said into one real file: a full path, or a file name to look for."""
        name = name.strip().strip("\"'")
        if not name or name.startswith(("\\\\", "//")):
            raise ValueError("Which file?")
        given = Path(name).expanduser()
        if given.is_absolute():
            found = self._inside(given)
            if not found.is_file():
                raise ValueError(f"There is no file at {found}")
            return found
        matches = [p for p in self._walk() if p.name.lower() == given.name.lower() and str(p).lower().endswith(str(given).lower())]
        if not matches:
            raise ValueError(f"I could not find {name} in your allowed folders")
        return self._inside(max(matches, key=lambda p: p.stat().st_mtime))

    def find_files(self, query: str) -> list[dict]:
        words = [w for w in re.split(r"[\s_.-]+", query.lower()) if len(w) > 1]
        found = []
        for p in self._walk():
            hits = sum(w in p.name.lower() for w in words)
            if not words or hits == len(words) or hits > 1:
                found.append((hits, p.stat().st_mtime, p))
        return [{"file": str(p), "changed": time.strftime("%d %b %Y %H:%M", time.localtime(when))} for _, when, p in sorted(found, reverse=True)[:12]]

    def read_file(self, name: str) -> dict:
        path = self.path(name)
        if path.stat().st_size > MAX_FILE:
            raise ValueError("That file is too large to read")
        raw = path.read_bytes()
        if b"\0" in raw[:4000]:
            raise ValueError("That is not a text file. I can open it for you instead.")
        return {"file": str(path), "text": raw.decode("utf-8", "replace")}

    def check(self, tool: str, args: dict) -> None:
        """Find mistakes before the user is asked, so they never approve something that cannot work."""
        if tool == "edit_file":
            one_place(self.read_file(args["file"])["text"].replace("\r\n", "\n"), args["find"].replace("\r\n", "\n"))
        elif tool == "write_file":
            self._new(args["file"])
        elif tool == "type_text":
            self.screen.can_type()

    def _new(self, name: str) -> Path:
        path = Path(name.strip().strip("\"'")).expanduser()
        if not self.folders:
            raise ValueError("Add a folder in Settings first")
        path = self._inside(path if path.is_absolute() else self.folders[0] / path)
        if path.exists():
            raise ValueError(f"{path.name} already exists. Use edit_file to change it.")
        return path

    def edit_file(self, name: str, find: str, replace: str) -> str:
        path = self.path(name)
        raw = path.read_bytes()
        windows_lines = b"\r\n" in raw
        text, find, replace = (t.replace("\r\n", "\n") for t in (raw.decode("utf-8"), find, replace))
        one_place(text, find)
        self._keep(path, raw)
        new = text.replace(find, replace, 1)
        path.write_bytes((new.replace("\n", "\r\n") if windows_lines else new).encode("utf-8"))
        return f"I changed {path.name}. Say undo if you want the old version back."

    def write_file(self, name: str, text: str) -> str:
        path = self._new(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self._keep(path, None)
        return f"I made {path.name} in {path.parent.name}."

    def _keep(self, path: Path, old: bytes | None) -> None:
        self.backups.mkdir(parents=True, exist_ok=True)
        name = str(time.time_ns())
        if old is not None:
            (self.backups / f"{name}.old").write_bytes(old)
        (self.backups / f"{name}.json").write_text(json.dumps({"file": str(path), "new": old is None}), encoding="utf-8")
        for extra in sorted(self.backups.glob("*.json"))[:-50]:
            extra.with_suffix(".old").unlink(missing_ok=True)
            extra.unlink()

    def undo(self) -> str:
        notes = sorted(self.backups.glob("*.json")) if self.backups.exists() else []
        if not notes:
            raise ValueError("There is nothing to undo")
        note = json.loads(notes[-1].read_text(encoding="utf-8"))
        path, copy = Path(note["file"]), notes[-1].with_suffix(".old")
        if note["new"]:
            keep = self.backups / f"removed-{path.name}"
            if path.exists():
                shutil.move(path, keep)
            message = f"I took {path.name} away again. A copy is in the backups folder."
        else:
            path.write_bytes(copy.read_bytes())
            copy.unlink()
            message = f"I put the old {path.name} back."
        notes[-1].unlink()
        return message

    # ---- Opening things ------------------------------------------------------------------------
    @property
    def apps(self) -> dict[str, str]:
        """Every app in the Start menu, by name."""
        if self._apps is None:
            script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
            try:
                out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=30, creationflags=HIDDEN).stdout
                rows = json.loads(out.decode("utf-8"))
                self._apps = {r["Name"].strip().lower(): r["AppID"] for r in (rows if isinstance(rows, list) else [rows])
                              if not re.search(r"uninstall|remove |readme|release notes", r["Name"], re.I) and not r["AppID"].lower().startswith("http")}
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                self._apps = {}
        return self._apps

    def open_app(self, name: str) -> str:
        app = close_match(name, self.apps)
        if not app:
            raise ValueError(f"I could not find {name} on this PC")
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{self.apps[app]}"])
        return f"Opening {app.title()}."

    def open_url(self, url: str) -> str:
        url = url.strip() if re.match(r"[a-z][a-z0-9+.-]*:", url.strip(), re.I) else "https://" + url.strip()
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or "." not in parts.hostname or parts.username:
            raise ValueError("That is not a normal web address")
        webbrowser.open(url)
        return f"Opening {parts.hostname}."

    def search_web(self, query: str) -> str:
        webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(query))
        return f"Here are the search results for {query}."

    def open_file(self, name: str) -> str:
        path = self.path(name)
        if path.suffix.lower() in OPENS_SAFELY:
            os.startfile(path)
        else:  # anything else could be a program, so it opens as text in an editor and never runs
            code = shutil.which("code")
            editor = Path(code).parent.parent / "Code.exe" if code else None
            subprocess.Popen([str(editor) if editor and editor.exists() else "notepad.exe", str(path)])
        return f"Opening {path.name}."

    # ---- Commands ------------------------------------------------------------------------------
    def run_command(self, command: str) -> dict:
        """Called only after guard/commands.py and, unless it is a look-only command, the user's yes."""
        where = self.folders[0] if self.folders else Path.home()
        script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'; " + command
        proc = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], cwd=where, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=HIDDEN)
        try:
            out, _ = proc.communicate(timeout=90)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=HIDDEN)
            raise ValueError("The command took more than 90 seconds, so I stopped it") from None
        text = out.decode("utf-8", "replace").strip()
        return {"output": text if len(text) <= MAX_OUTPUT else text[:1500] + "\n...\n" + text[-2400:], "exit_code": proc.returncode, "folder": str(where)}

    # ---- The screen ----------------------------------------------------------------------------
    async def look(self, question: str) -> dict:
        if not self.screen:
            raise ValueError("Looking at the screen is not available here")
        seen = await self.screen.look(question)
        # "main.py - project - Visual Studio Code" tells us which file is open.
        for name in re.findall(r"[\w.()-]+\.[A-Za-z]\w{0,4}\b", seen["window"])[:1]:
            try:
                seen["open_file"] = str(self.path(name))
            except ValueError:
                pass
        return seen

    def point_at(self, text: str) -> str:
        if not self.screen:
            raise ValueError("Pointing at the screen is not available here")
        return self.screen.point_at(text)

    def type_text(self, text: str, replace_all: bool) -> str:
        return self.screen.type_text(text, replace_all)


class SamplePC:
    """A pretend PC. Nothing here touches the real one, and every answer says so."""

    def __init__(self):
        self.files = {"average.py": "def average(marks):\n    return sum(marks) / len(mark)\n\nprint(average([70, 80, 90]))\n"}
        self.window = {"window": "average.py - practice - Visual Studio Code", "open_file": "average.py",
                       "text": self.files["average.py"] + "NameError: name 'mark' is not defined"}
        self.apps = {"google chrome": "", "visual studio code": "", "notepad": "", "calculator": ""}
        self.log: list[tuple] = []

    def _do(self, *what) -> str:
        self.log.append(what)
        return f"Practice only: {what[0]} {str(what[1])[:80]}. Nothing on this PC changed."

    def find_files(self, query):
        return [{"file": name, "changed": "sample"} for name in self.files]

    def read_file(self, name):
        if name not in self.files:
            raise ValueError(f"I could not find {name} in the sample files")
        return {"file": name, "text": self.files[name], "sample": True}

    def check(self, tool, args):
        if tool == "edit_file":
            one_place(self.read_file(args["file"])["text"], args["find"])

    def edit_file(self, name, find, replace):
        self.files[name] = self.files[name].replace(find, replace, 1)
        return self._do("would change", name)

    def write_file(self, name, text):
        self.files[name] = text
        return self._do("would make", name)

    def undo(self):
        return self._do("would undo", "the last change")

    def open_app(self, name):
        return self._do("would open", name)

    open_url = open_file = open_app

    def search_web(self, query):
        return self._do("would search for", query)

    def run_command(self, command):
        self.log.append(("run", command))
        return {"output": f"Practice only: would run {command}", "exit_code": 0, "sample": True}

    async def look(self, question):
        return {**self.window, "sample": True}

    def point_at(self, text):
        return self._do("would point at", text)

    def type_text(self, text, replace_all):
        return self._do("would type", text)
