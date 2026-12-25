"""Look at the screen, point at something on it, and type into the window you were using.

The words are read on this PC with the text reader built into Windows. If a model that can see pictures
is connected, the picture is sent to it too, but first every phone number, mail address and card number
the text reader found is painted over. The assistant's own windows are never in the picture.
Nothing is captured unless a tool is called, and pictures are never saved.
"""
from __future__ import annotations

import base64
import ctypes
import io
import os
import re
import threading
import time
from ctypes import wintypes

from guard.pii import Vault

user32 = ctypes.windll.user32 if os.name == "nt" else None
TERMINALS = re.compile(r"(cmd|powershell|pwsh|windowsterminal|openconsole|conhost|wsl|mintty|bash)\.exe$", re.I)
ERROR = re.compile(r"\b(\w*(error|exception)\b|traceback|undefined|unexpected|failed|cannot find|not defined)", re.I)


def _program(hwnd) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ""
    name, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))
    kernel.CloseHandle(handle)
    return name.value


def _title(hwnd) -> str:
    text = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, text, 512)
    return text.value


async def _windows_reader(image):
    """The text reader that comes with Windows. Free, and nothing leaves the PC."""
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
    engine = OcrEngine.try_create_from_language(Language("en")) or OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise ValueError("Windows has no text reader installed. Add the English language pack in Windows settings.")
    writer = DataWriter()
    writer.write_bytes(image.convert("RGBA").tobytes())
    return await engine.recognize_async(SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.RGBA8, image.width, image.height))


def join_rows(pieces: list[dict]) -> list[dict]:
    """The reader often cuts one line of text into pieces. Put pieces that sit next to each other back together."""
    rows: list[dict] = []
    for piece in sorted(pieces, key=lambda p: p["x"]):
        middle = piece["y"] + piece["h"] / 2
        for row in rows:
            tall = max(row["h"], piece["h"])
            if row["y"] < middle < row["y"] + row["h"] and piece["x"] - (row["x"] + row["w"]) < 3 * tall:
                right, bottom = max(row["x"] + row["w"], piece["x"] + piece["w"]), max(row["y"] + row["h"], piece["y"] + piece["h"])
                row["text"] += " " + piece["text"]
                row["y"] = min(row["y"], piece["y"])
                row["w"], row["h"] = right - row["x"], bottom - row["y"]
                break
        else:
            rows.append(dict(piece))
    return sorted(rows, key=lambda r: (round(r["y"] / 8), r["x"]))


LONG_NUMBER = re.compile(r"(?:[0-9OoQDeIl|SBZ][\s().-]{0,2}){8,}")


def looks_private(text: str) -> bool:
    """Stricter than the filter for text, because the reader mixes up 0, O and e, or 1 and l."""
    return Vault().mask(text) != text or any(sum(c.isdigit() for c in m.group()) >= 6 for m in LONG_NUMBER.finditer(text)) \
        or bool(re.search(r"\S@\S+\.\S|\b(password|otp|cvv)\b", text, re.I))


class Screen:
    def __init__(self, vision=None):
        self.vision, self.last = vision, None
        self._words: list[dict] = []
        self._stop = threading.Event()

    # ---- Which window is the user in? -----------------------------------------------------------
    def watch(self) -> None:
        """Remember the last window that is not ours, because talking to the assistant can take the focus."""
        def loop():
            while not self._stop.wait(0.4):
                self._note()
        threading.Thread(target=loop, daemon=True, name="window-watch").start()

    def _note(self) -> None:
        hwnd, pid = user32.GetForegroundWindow(), wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if hwnd and pid.value != os.getpid() and _title(hwnd) and not _program(hwnd).lower().endswith(("explorer.exe", "msedgewebview2.exe")):
            self.last = hwnd

    def _window(self):
        self._note()
        if not self.last or not user32.IsWindow(self.last) or user32.IsIconic(self.last):
            return None
        return self.last

    # ---- Looking -------------------------------------------------------------------------------
    def capture(self):
        """A picture of the window in use, or of the whole screen when no window is open."""
        import mss
        from PIL import Image
        hwnd, area = self._window(), None
        with mss.MSS() as grab:
            if hwnd:
                box = wintypes.RECT()
                if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(box), ctypes.sizeof(box)):
                    user32.GetWindowRect(hwnd, ctypes.byref(box))
                all_screens = grab.monitors[0]
                left, top = max(box.left, all_screens["left"]), max(box.top, all_screens["top"])
                right = min(box.right, all_screens["left"] + all_screens["width"])
                bottom = min(box.bottom, all_screens["top"] + all_screens["height"])
                if right - left > 50 and bottom - top > 50:
                    area = {"left": left, "top": top, "width": right - left, "height": bottom - top}
            area = area or grab.monitors[1]
            shot = grab.grab(area)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX"), area, _title(hwnd) if hwnd else "the desktop"

    async def read(self, image, area) -> str:
        """Read the words, and remember where each line is so we can point at it."""
        # Small text reads much better when enlarged. The Windows reader has a size limit.
        scale = 2 if max(image.size) * 2 <= 5000 else 1
        big = image.resize((image.width * scale, image.height * scale)) if scale > 1 else image
        result = await _windows_reader(big)
        lines = []
        for line in result.lines:
            boxes = [w.bounding_rect for w in line.words]
            x, y = min(b.x for b in boxes) / scale, min(b.y for b in boxes) / scale
            right, bottom = max(b.x + b.width for b in boxes) / scale, max(b.y + b.height for b in boxes) / scale
            lines.append({"text": line.text, "x": x, "y": y, "w": right - x, "h": bottom - y})
        self._local = join_rows(lines)
        self._words = [{**row, "x": row["x"] + area["left"], "y": row["y"] + area["top"]} for row in self._local]
        hide = lambda m: "[number hidden] " if sum(c.isdigit() for c in m.group()) >= 6 else m.group()
        return "\n".join(row["text"] if Vault().mask(row["text"]) != row["text"] else LONG_NUMBER.sub(hide, row["text"]) for row in self._local)

    def cover(self, image) -> int:
        """Paint over every row that holds personal data, before the picture leaves this PC."""
        from PIL import ImageDraw
        draw, count = ImageDraw.Draw(image), 0
        for row in self._local:
            if looks_private(row["text"]):
                draw.rectangle([row["x"] - 3, row["y"] - 3, row["x"] + row["w"] + 3, row["y"] + row["h"] + 3], fill="black")
                count += 1
        return count

    async def look(self, question: str) -> dict:
        image, area, title = self.capture()
        text = await self.read(image, area)
        seen = {"window": title, "text": text[:6000]}
        if errors := [line["text"] for line in self._local if ERROR.search(line["text"])][:3]:
            seen["looks_like_errors"] = errors
        if self.vision:
            self.cover(image)
            image.thumbnail((1600, 1600))
            data = io.BytesIO()
            image.save(data, "JPEG", quality=82)
            answer = await self.vision.ask(question, base64.b64encode(data.getvalue()).decode())
            seen["what_i_see" if answer[0] else "picture_problem"] = answer[1]
        return seen

    # ---- Pointing ------------------------------------------------------------------------------
    def point_at(self, text: str) -> str:
        """Draw a frame around the line on screen that is closest to the text."""
        import difflib
        if not self._words:
            raise ValueError("Look at the screen first")
        squeeze = lambda t: re.sub(r"\W+", "", t.lower())
        wanted = squeeze(text)

        def score(line):
            have = squeeze(line["text"])
            return 1.0 if wanted and wanted in have else difflib.SequenceMatcher(None, wanted, have).ratio()
        best = max(self._words, key=score)
        if score(best) < 0.55:
            raise ValueError("I cannot see that text on the screen")
        threading.Thread(target=self._frame, args=(best,), daemon=True, name="pointer").start()
        return f"I put a frame around “{best['text'][:80]}”."

    @staticmethod
    def _frame(line, seconds: float = 6.0) -> None:
        import tkinter as tk
        pad, x, y = 7, int(line["x"]), int(line["y"])
        w, h = int(line["w"]) + pad * 2, int(line["h"]) + pad * 2
        root = tk.Tk()
        root.overrideredirect(True)
        root.attributes("-topmost", True, "-transparentcolor", "#010203")
        root.geometry(f"{w}x{h}+{x - pad}+{y - pad}")
        tk.Canvas(root, width=w, height=h, bg="#010203", highlightthickness=4, highlightbackground="#ff5a36").pack()
        root.update_idletasks()
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        user32.SetWindowLongW(hwnd, -20, user32.GetWindowLongW(hwnd, -20) | 0x80000 | 0x20 | 0x08000000)  # clicks pass through it
        root.after(int(seconds * 1000), root.destroy)
        root.mainloop()

    # ---- Typing --------------------------------------------------------------------------------
    def can_type(self) -> None:
        hwnd = self._window()
        if not hwnd:
            raise ValueError("Click into the window you want me to type in, then ask again")
        if TERMINALS.search(_program(hwnd)):
            raise ValueError("That window is a terminal, where typed text can run as a command. Ask me to run the command instead.")

    def type_text(self, text: str, replace_all: bool = False) -> str:
        """Paste into the window the user was in. The old clipboard is put back afterwards."""
        import pyperclip
        self.can_type()
        hwnd, old = self._window(), pyperclip.paste()
        user32.keybd_event(0x12, 0, 0, 0)  # Windows only lets a program change the focus after a key press
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(0x12, 0, 2, 0)
        time.sleep(0.25)
        if user32.GetForegroundWindow() != hwnd:
            raise ValueError("I could not go back to your window, so I typed nothing")
        pyperclip.copy(text)
        if replace_all:
            self._press(0x41)  # Ctrl+A
        self._press(0x56)  # Ctrl+V
        time.sleep(0.35)
        pyperclip.copy(old)
        return f"I typed it into {_title(hwnd)[:60]}. If it is not there, click into the box and ask again. Ctrl+Z undoes it."

    @staticmethod
    def _press(key: int) -> None:
        for code, up in ((0x11, 0), (key, 0), (key, 2), (0x11, 2)):
            user32.keybd_event(code, 0, up, 0)
        time.sleep(0.12)
