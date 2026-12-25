"""Where the desktop app keeps its settings and keys.

settings.json  ordinary choices such as the name and folders, in plain text
secrets.bin    keys, app passwords and sign-ins, encrypted by Windows for this Windows account (DPAPI),
               so the file is useless on another PC or to another user of this one
Keys are never sent to the screen, the model or the log. The screen only learns whether one is saved.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

DEFAULTS = {
    "name": "Ultron", "user": "", "lang": "en", "voice": "bm_george", "wake": True, "speak": True, "follow_up": True,
    "autostart": True, "morning": True, "hotkey": "ctrl+alt+u", "mic": "", "folders": [], "servers": [], "last_greeted": "", "welcomed": False, "ring": True,
}
# Everything the Connections screen may store, and whether it is secret.
CONNECTION_KEYS = {
    "GOOGLE_API_KEY": True, "GROQ_API_KEY": True, "OLLAMA_MODEL": False, "GMAIL_ADDRESS": False, "GMAIL_APP_PASSWORD": True,
    "GITHUB_REPO": False, "GITHUB_TOKEN": True, "NOTION_TOKEN": True,
}


def _encrypt(data: bytes) -> bytes:
    import win32crypt
    return win32crypt.CryptProtectData(data, "Ultron", None, None, None, 0)


def _decrypt(data: bytes) -> bytes:
    import win32crypt
    return win32crypt.CryptUnprotectData(data, None, None, None, 0)[1]


def _write(path: Path, data: bytes) -> None:
    """Write to a second file first, so a crash cannot leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".new")
    spare.write_bytes(data)
    os.replace(spare, path)


class Prefs:
    def __init__(self, folder: Path):
        self.folder, self.lock = folder, threading.RLock()
        self._file, self._secret_file = folder / "settings.json", folder / "secrets.bin"
        self.values = {**DEFAULTS, **self._load(self._file, lambda b: b)}
        self._secrets: dict[str, str] = self._load(self._secret_file, _decrypt)

    @staticmethod
    def _load(path: Path, open_up) -> dict:
        try:
            data = json.loads(open_up(path.read_bytes()).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except Exception:  # noqa: BLE001 - a damaged file must not stop the app; it is kept for a look
            path.replace(path.with_suffix(".damaged"))
            return {}

    def __getitem__(self, name):
        return self.values[name]

    def set(self, **changes) -> None:
        with self.lock:
            self.values.update(changes)
            _write(self._file, json.dumps(self.values, indent=1, ensure_ascii=False).encode("utf-8"))

    def secret(self, name: str) -> str:
        return self._secrets.get(name, "")

    def set_secret(self, name: str, value: str) -> None:
        with self.lock:
            self._secrets.pop(name, None)
            if value:
                self._secrets[name] = value
            _write(self._secret_file, _encrypt(json.dumps(self._secrets).encode("utf-8")))

    def connection(self, name: str) -> str:
        return self.secret(name) if CONNECTION_KEYS[name] else self.values.get(name, "")

    def set_connection(self, name: str, value: str) -> None:
        value = value.strip()
        if CONNECTION_KEYS[name]:
            self.set_secret(name, value)
        else:
            self.set(**{name: value})


class SignIns:
    """Keeps browser sign-ins (OAuth) for MCP servers in secrets.bin. FastMCP calls these functions."""

    def __init__(self, prefs: Prefs, server: str):
        self.prefs, self.server = prefs, server

    def _name(self, key, collection) -> str:
        return f"signin:{self.server}:{collection or ''}:{key}"

    async def get(self, key, *, collection=None):
        text = self.prefs.secret(self._name(key, collection))
        return json.loads(text) if text else None

    async def put(self, key, value, *, collection=None, ttl=None):
        self.prefs.set_secret(self._name(key, collection), json.dumps(dict(value)))

    async def delete(self, key, *, collection=None):
        had = bool(self.prefs.secret(self._name(key, collection)))
        self.prefs.set_secret(self._name(key, collection), "")
        return had

    async def ttl(self, key, *, collection=None):
        return await self.get(key, collection=collection), None

    async def get_many(self, keys, *, collection=None):
        return [await self.get(k, collection=collection) for k in keys]

    async def ttl_many(self, keys, *, collection=None):
        return [await self.ttl(k, collection=collection) for k in keys]

    async def put_many(self, keys, values, *, collection=None, ttl=None):
        for key, value in zip(keys, values):
            await self.put(key, value, collection=collection)

    async def delete_many(self, keys, *, collection=None):
        return sum([await self.delete(k, collection=collection) for k in keys])

    def forget(self) -> None:
        for name in [n for n in self.prefs._secrets if n.startswith(f"signin:{self.server}:")]:
            self.prefs.set_secret(name, "")
