"""A password for the window, so somebody else at this PC cannot read your mail, memory and connections.

It locks the window, not the voice: anyone in the room can still talk to the assistant unless you switch
the wake name off. The password itself is never stored, only a slow one-way fingerprint of it (scrypt).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets


def _print(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=2 ** 15, r=8, p=1, maxmem=2 ** 26).hex()


class Lock:
    def __init__(self, prefs):
        self.prefs, self.closed, self.wrong = prefs, False, 0
        self.closed = self.on

    @property
    def on(self) -> bool:
        return bool(self.prefs.secret("password"))

    @property
    def wait(self) -> float:
        """Seconds to wait before the next try counts."""
        return min(8.0, 0.5 * 2 ** max(0, self.wrong - 3)) if self.wrong >= 3 else 0.0

    def check(self, password: str) -> bool:
        salt, _, wanted = self.prefs.secret("password").partition(":")
        good = bool(wanted) and hmac.compare_digest(_print(password, salt), wanted)
        self.wrong = 0 if good else self.wrong + 1
        return good

    def open(self, password: str) -> bool:
        if not self.on or self.check(password):
            self.closed = False
        return not self.closed

    def close(self) -> None:
        self.closed = self.on

    def set(self, password: str) -> None:
        salt = secrets.token_hex(16)
        self.prefs.set_secret("password", f"{salt}:{_print(password, salt)}" if password else "")
        self.closed = False
