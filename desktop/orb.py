"""The small glowing ring at the right edge of the screen. It is the assistant's body language.

listening  the ring opens and swells with your voice
hearing    a quick shimmer: it got your words
thinking   the light runs around the ring
speaking   the ring ripples with its own voice
asking     warm light, waiting for your yes or no
It is drawn here as a picture with see-through edges, because a web window cannot float like this on
Windows. It only exists while something is happening, never takes the keyboard, and one click opens the app.
"""
from __future__ import annotations

import ctypes
import math
import threading
import time
from ctypes import wintypes

import numpy as np

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
SIZE = 132  # the glow needs room; the ring itself is about half of this
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM)
user32.DefWindowProcW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
for name, result, args in (("CreateCompatibleDC", wintypes.HDC, [wintypes.HDC]), ("SelectObject", wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]),
                           ("CreateDIBSection", wintypes.HBITMAP, [wintypes.HDC, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD])):
    getattr(gdi32, name).restype, getattr(gdi32, name).argtypes = result, args
user32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p, wintypes.HDC, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


class Blend(ctypes.Structure):
    _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte), ("alpha", ctypes.c_ubyte), ("format", ctypes.c_byte)]


class Header(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG), ("planes", wintypes.WORD), ("bits", wintypes.WORD),
                ("compression", wintypes.DWORD), ("image", wintypes.DWORD), ("x", wintypes.LONG), ("y", wintypes.LONG), ("used", wintypes.DWORD), ("important", wintypes.DWORD)]


class WindowClass(ctypes.Structure):
    _fields_ = [("style", ctypes.c_uint), ("proc", WNDPROC), ("extra1", ctypes.c_int), ("extra2", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("icon", wintypes.HICON),
                ("cursor", wintypes.HANDLE), ("brush", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]


class Painter:
    """Works out one picture of the ring. No window here, so it can be tested and reused."""

    def __init__(self, size: int):
        self.size = size
        line = (np.arange(size, dtype=np.float32) + 0.5) / size * 2 - 1
        x, y = np.meshgrid(line, line)
        self.far, self.angle = np.hypot(x, y), np.arctan2(y, x)
        self.x, self.y = x, y
        self.grain = np.random.default_rng(1).random((size, size, 1), dtype=np.float32) * 0.99  # hides steps in very faint light

    def draw(self, state: str, clock: float, level: float, shown: float) -> np.ndarray:
        """Returns height x width x 4 (blue, green, red, alpha), already multiplied by alpha."""
        speed = {"thinking": 4.2, "hearing": 3.0, "speaking": 1.5}.get(state, 0.8)
        turn = clock * speed
        a = self.angle
        radius = 0.47 + 0.07 * level + (0.012 * math.sin(clock * 2.2) if state != "thinking" else 0)
        wave = 0.0
        if state in ("speaking", "listening", "hearing"):
            wave = (0.012 + 0.05 * level) * (np.sin(a * 3 + clock * 5.1) + 0.6 * np.sin(a * 5 - clock * 6.7))
        away = self.far - radius - wave
        # Two bright spots opposite each other, like light caught in a glass ring.
        spot = np.maximum(0, np.cos(a - turn)) ** 5 + 0.75 * np.maximum(0, np.cos(a - turn + math.pi * 0.92)) ** 7
        if state == "thinking":
            behind = (turn - a) % (2 * math.pi)
            spot = np.maximum(np.exp(-behind * 0.75), np.exp(-(2 * math.pi - behind) * 5)) * 1.25  # a comet with a tail and a soft nose
        bands = a * 2.0 + turn * 0.6 + np.sin(a * 3 - turn) * 1.4
        warm = state == "asking"
        picture = np.zeros((self.size, self.size, 3), np.float32)
        for channel, (shift, phase) in enumerate(((0.020, 4.2), (0.0, 2.1), (-0.020, 0.0))):  # blue, green, red bend by different amounts
            colour = 0.5 + 0.5 * np.cos(bands + phase)
            if warm:
                colour = colour * 0.25 + (0.12, 0.55, 0.95)[channel]
            d = away - shift
            line = np.exp(-(d / 0.034) ** 2)
            glow = np.exp(-np.abs(d) / 0.13)
            picture[..., channel] = line * (0.30 + 1.0 * colour * (0.45 + spot) + 0.75 * spot ** 2) + glow * (0.10 + 0.55 * spot) * (0.25 + colour) * (0.55 + 0.5 * level)
        edge = np.clip((1 - self.far) / 0.22, 0, 1)  # the glow ends softly before the picture does
        picture *= (edge * edge * (3 - 2 * edge))[..., None] * shown
        picture = 1 - np.exp(-picture * 1.55)
        glass = np.clip(-away / 0.03, 0, 1) * 0.86 * shown  # dark glass inside the ring
        # Three small bars in the middle move with the voice.
        for at, share in ((-0.13, 0.7), (0.0, 1.0), (0.13, 0.7)):
            tall = 0.035 + (0.06 + 0.17 * level) * share * (0.65 + 0.35 * math.sin(clock * 9 + at * 30)) if state != "thinking" else 0.035
            inside = np.hypot(self.x - at, np.maximum(0, np.abs(self.y) - tall)) - 0.028
            picture += (np.clip(-inside / 0.018 + 0.5, 0, 1) * 0.92 * shown)[..., None]
        picture = np.clip(picture, 0, 1)
        alpha = np.clip(np.maximum(glass, picture.max(axis=2)), 0, 1)
        return (np.dstack([picture, alpha]) * 255 + self.grain).astype(np.uint8)


class Orb:
    def __init__(self, on_click=lambda: None, capture: bool = False):
        self.on_click, self.capture = on_click, capture
        self.state, self.level = "idle", lambda: 0.0
        self._wake = threading.Event()
        threading.Thread(target=self._run, daemon=True, name="orb").start()

    def set(self, state: str) -> None:
        self.state = state
        self._wake.set()

    def _run(self) -> None:
        from PIL import Image
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        zoom = (user32.GetDpiForSystem() or 96) / 96
        size = int(SIZE * zoom)
        painter, clicked = Painter(max(96, int(size * 0.62))), threading.Event()  # drawn smaller and enlarged: it is all soft light, and this is faster

        @WNDPROC
        def proc(hwnd, message, wide, low):
            if message == 0x0201:
                clicked.set()
            return 3 if message == 0x0021 else user32.DefWindowProcW(hwnd, message, wide, low)  # 3 = a click does not take the keyboard
        kind = WindowClass(proc=proc, name="UltronOrb", cursor=user32.LoadCursorW(None, ctypes.c_void_p(32649)))
        user32.RegisterClassW(ctypes.byref(kind))
        hwnd = user32.CreateWindowExW(0x80000 | 0x8 | 0x80 | 0x08000000, "UltronOrb", "Ultron voice", 0x80000000, 0, 0, size, size, None, None, None, None)
        if not self.capture:
            user32.SetWindowDisplayAffinity(hwnd, 0x11)
        memory = gdi32.CreateCompatibleDC(None)
        bits = ctypes.c_void_p()
        bitmap = gdi32.CreateDIBSection(memory, ctypes.byref(Header(40, size, -size, 1, 32, 0, 0, 0, 0, 0, 0)), 0, ctypes.byref(bits), None, 0)
        gdi32.SelectObject(memory, bitmap)
        message, shown, level, visible, started = wintypes.MSG(), 0.0, 0.0, False, time.perf_counter()
        while True:
            busy = self.state != "idle"
            if not busy and shown <= 0.01:
                if visible:
                    user32.ShowWindow(hwnd, 0)
                    visible = False
                self._wake.clear()
                if self.state == "idle":
                    self._wake.wait(1.0)
            frame = time.perf_counter()
            shown += ((1.0 if busy else 0.0) - shown) * 0.16
            loud = min(1.0, max(0.0, float(self.level())))
            level += (loud - level) * (0.5 if loud > level else 0.14)
            if busy or shown > 0.01:
                picture = painter.draw(self.state if busy else "listening", frame - started, level, shown)
                ctypes.memmove(bits, Image.frombytes("CMYK", (painter.size, painter.size), picture.tobytes()).resize((size, size), Image.BICUBIC).tobytes(), size * size * 4)  # "CMYK" only means four plain channels
                area = wintypes.RECT()
                user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
                place = wintypes.POINT(area.right - size - int(6 * zoom) + int((1 - shown) * 40 * zoom), area.top + int((area.bottom - area.top) * 0.62) - size // 2)
                user32.UpdateLayeredWindow(hwnd, None, ctypes.byref(place), ctypes.byref(wintypes.SIZE(size, size)), memory, ctypes.byref(wintypes.POINT(0, 0)), 0,
                                           ctypes.byref(Blend(0, 0, 255, 1)), 2)
                if not visible:
                    user32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40)
                    visible = True
            while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
            if clicked.is_set():
                clicked.clear()
                threading.Thread(target=self.on_click, daemon=True).start()
            time.sleep(max(0.0, 1 / 40 - (time.perf_counter() - frame)))
