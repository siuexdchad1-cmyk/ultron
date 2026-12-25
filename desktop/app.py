"""Ultron, the Windows app: a tray icon, a small window, a shortcut key, and the assistant behind them.

  python -m desktop.app            open the window
  python -m desktop.app --hidden   start quietly in the tray (used when Windows starts)
  python -m desktop.app --selftest check that everything loads, print the result and stop
"""
from __future__ import annotations

import asyncio
import contextlib
import ctypes
import os
import secrets
import socket
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from agent.config import ROOT, desktop_folder

NAME, WIDTH, HEIGHT = "Ultron", 1160, 780
user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
FROZEN = getattr(sys, "frozen", False)


def documents() -> list[str]:
    """The user's Desktop and Documents, also when OneDrive moved them."""
    from win32com.shell import shell, shellcon
    found = []
    for folder in (shellcon.FOLDERID_Documents, shellcon.FOLDERID_Desktop):
        with contextlib.suppress(Exception):
            path = shell.SHGetKnownFolderPath(folder)
            if Path(path).is_dir():
                found.append(path)
    return found


def picture(size: int = 64):
    """The icon: the glowing ring on black glass."""
    from PIL import Image, ImageDraw
    from desktop.orb import Painter
    big = 384
    ring = Image.fromarray(Painter(int(big * 1.55)).draw("listening", 1.3, 0.0, 1.0)[..., [2, 1, 0, 3]], "RGBA")
    cut = (ring.width - big) // 2
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle([0, 0, big - 1, big - 1], big * .24, fill="#0b0b10")
    glow = Image.alpha_composite(image, ring.crop((cut, cut, cut + big, cut + big)))
    glow.putalpha(image.getchannel("A"))
    return glow.resize((size, size), Image.LANCZOS)


class Desktop:
    def __init__(self, folder: Path):
        from desktop.runtime import Runtime
        self.folder, self.token = folder, secrets.token_urlsafe(32)
        self.orb = None
        self.runtime = Runtime(folder, show=self.show, ring=self._ring)
        if not self.runtime.prefs["folders"]:
            self.runtime.prefs.set(folders=documents())
        self.window = self.tray = self.server = None
        self.quitting, self.ready = False, threading.Event()
        with socket.socket() as probe:  # any free port, only on this PC
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]

    def _ring(self, state: str) -> None:
        if self.orb:
            self.orb.set(state if self.runtime.prefs["ring"] else "idle")

    # ---- The server --------------------------------------------------------------------------------
    def serve(self) -> None:
        import uvicorn
        from agent.server import create_app
        from desktop.api import add_desktop

        app = create_app(desktop=lambda app: add_desktop(app, self.runtime, self.token, self))
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_config=None, log_level="warning", timeout_graceful_shutdown=1))

        async def run():
            await self.runtime.start()
            self.ready.set()
            await self.server.serve()
            await self.runtime.close()
        asyncio.run(run())

    # ---- Used by desktop/api.py ----------------------------------------------------------------------
    def pick_folder(self) -> str | None:
        import webview
        chosen = self.window.create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else None

    def hide(self) -> None:
        self.window.hide()

    def autostart(self, on: bool) -> None:
        """Start with Windows, quietly in the tray. Only for the installed app."""
        if not FROZEN:
            return
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --hidden')
            else:
                with contextlib.suppress(FileNotFoundError):
                    winreg.DeleteValue(key, NAME)

    # ---- The window --------------------------------------------------------------------------------
    def _corner(self) -> tuple[int, int, int, int]:
        """The middle of the screen, with a size that also fits small ones."""
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        zoom = (user32.GetDpiForSystem() or 96) / 96
        wide, tall = int((area.right - area.left) / zoom), int((area.bottom - area.top) / zoom)
        width, height = min(WIDTH, wide - 24), min(HEIGHT, tall - 24)
        return int(area.left / zoom) + (wide - width) // 2, int(area.top / zoom) + (tall - height) // 2, width, height

    def show(self) -> None:
        if self.window and not self.quitting:
            self.window.show()
            hwnd = user32.FindWindowW(None, NAME)
            for level in (-1, -2):  # above everything for a moment, then normal again: visible, without taking the keyboard
                user32.SetWindowPos(hwnd, ctypes.c_void_p(level), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40)

    def _shown(self) -> None:
        hwnd = user32.FindWindowW(None, NAME)
        if hwnd and not os.environ.get("ULTRON_VISIBLE_IN_CAPTURE"):
            user32.SetWindowDisplayAffinity(hwnd, 0x11)  # leave our own window out of every picture of the screen

    def _closing(self) -> bool:
        if self.quitting:
            return True
        threading.Thread(target=self.window.hide, daemon=True).start()
        return False  # the cross hides the window; the app stays in the tray

    def talk(self) -> None:
        self.runtime.loop.call_soon_threadsafe(self.runtime.listen)

    def quit(self) -> None:
        self.quitting = True
        if self.server:
            self.server.should_exit = True
        if self.tray:
            self.tray.stop()
        if self.window:
            self.window.destroy()

    def _tray(self) -> None:
        import pystray
        from pystray import Menu, MenuItem as Item

        def wake():
            self.runtime.prefs.set(wake=not self.runtime.prefs["wake"])
            self.runtime.loop.call_soon_threadsafe(self.runtime.emit, {"type": "status"}, False)
        self.tray = pystray.Icon(NAME, picture(), f"{self.runtime.prefs['name']} is ready", Menu(
            Item("Open", self.show, default=True), Item("Talk now", self.talk),
            Item("Listen for the name", wake, checked=lambda _: self.runtime.prefs["wake"]), Menu.SEPARATOR, Item("Quit", self.quit)))
        self.tray.run_detached()

    def _hotkey(self) -> None:
        """Ctrl+Alt+U from anywhere."""
        def loop():
            if not user32.RegisterHotKey(None, 1, 0x4000 | 0x1 | 0x2, ord("U")):
                return
            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0x0312:
                    self.talk()
        threading.Thread(target=loop, daemon=True, name="hotkey").start()

    def _second_start(self, signal) -> None:
        """Opening the app again only shows the window that is already there."""
        def loop():
            while kernel32.WaitForSingleObject(signal, 0xFFFFFFFF) == 0:
                self.show()
        threading.Thread(target=loop, daemon=True, name="second-start").start()

    def run(self, hidden: bool, signal) -> None:
        import webview
        threading.Thread(target=self.serve, daemon=True, name="server").start()
        if not self.ready.wait(60):
            raise RuntimeError("The assistant did not start")
        while not self.server.started:
            time.sleep(0.05)
        x, y, width, height = self._corner()
        self.window = webview.create_window(NAME, f"http://127.0.0.1:{self.port}/start?key={self.token}", width=width, height=height, x=x, y=y,
                                            frameless=True, easy_drag=False, hidden=hidden and self.runtime.prefs["welcomed"], background_color="#08080c", min_size=(380, 480))
        self.window.events.shown += self._shown
        self.window.events.closing += self._closing
        from desktop.orb import Orb
        self.orb = Orb(self.show, capture=bool(os.environ.get("ULTRON_VISIBLE_IN_CAPTURE")))
        self.orb.level = self.runtime.level
        self._tray()
        self._hotkey()
        self._second_start(signal)
        webview.start(gui="edgechromium", private_mode=True, icon=None)
        self.quit()


def selftest(folder: Path) -> int:
    """Load every part that is easy to forget in an installer."""
    checks = {}

    def check(name, work):
        try:
            checks[name] = str(work() or "ok")
        except Exception as error:  # noqa: BLE001
            checks[name] = f"FAILED {type(error).__name__}: {error}"

    def reader():
        from PIL import Image, ImageDraw, ImageFont
        from tools.screen import _windows_reader
        image = Image.new("RGB", (700, 120), "white")
        ImageDraw.Draw(image).text((20, 30), "NameError on line 12", fill="black", font=ImageFont.truetype("arial.ttf", 48))
        words = asyncio.run(_windows_reader(image)).text
        assert "line" in words, words
        return words

    def desktop():
        app = Desktop(folder)
        threading.Thread(target=app.serve, daemon=True).start()
        assert app.ready.wait(60)
        time.sleep(0.5)
        import httpx
        with httpx.Client(base_url=f"http://127.0.0.1:{app.port}", follow_redirects=True) as http:
            assert http.get("/").status_code == 403, "the window's address must need the key"
            page = http.get("/start", params={"key": app.token})
            assert page.status_code == 200 and "root" in page.text, page.status_code
            found = len(app.runtime.hub.pc.apps)
        app.server.should_exit = True
        return f"{found} apps found"

    def voice():
        from desktop.models import Models
        models = Models(folder / "models")
        if not models.ready:
            return "models not downloaded yet"
        from desktop.ears import Ears
        from desktop.mouth import Mouth
        prefs = {"name": NAME, "lang": "en", "voice": "bm_george", "wake": True, "mic": ""}
        heard = []
        ears, mouth = Ears(models.folder, prefs, lambda *e: heard.append(e)), Mouth(models.folder, prefs)
        ears.load(), mouth.load()
        assert ears._spotter
        import numpy as np
        sound, rate = mouth.make("Hey Ultron, open the calculator.", "en")
        short = np.interp(np.linspace(0, len(sound) - 1, int(len(sound) * 16000 / rate)), np.arange(len(sound)), sound).astype(np.float32)
        short = np.concatenate([np.zeros(8000, np.float32), short, np.zeros(24000, np.float32)])
        for at in range(0, len(short) - 512, 512):
            ears.feed(short[at:at + 512])
        assert heard and heard[-1][0] == "text", heard
        return heard[-1][1]
    check("ring", lambda: __import__("desktop.orb").orb.Painter(64).draw("speaking", 1.0, 0.5, 1.0).shape)
    check("window", lambda: __import__("webview") and __import__("pystray") and picture().size)
    check("screen reader", reader)
    check("app", desktop)
    check("voice", voice)
    check("typing", lambda: __import__("pyperclip") and __import__("tkinter") and "ok")
    text = "\n".join(f"{name}: {result}" for name, result in checks.items())
    (folder / "selftest.txt").write_text(text, encoding="utf-8")
    if sys.stdout:
        print(text)
    return int("FAILED" in text)


def main() -> None:
    with contextlib.suppress(Exception):
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    folder = desktop_folder()
    folder.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or sys.stderr is None:  # an app without a console has no output, and some libraries expect one
        sys.stdout = sys.stderr = (folder / "app.log").open("w", encoding="utf-8", buffering=1)
    if "--selftest" in sys.argv:
        raise SystemExit(selftest(folder))
    signal = kernel32.CreateEventW(None, False, False, "Local\\UltronShow")
    if kernel32.GetLastError() == 183:  # already running
        kernel32.SetEvent(signal)
        return
    Desktop(folder).run("--hidden" in sys.argv, signal)
    os._exit(0)  # the listening threads have nothing to save


if __name__ == "__main__":
    main()
