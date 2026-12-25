"""Speak with a natural voice (Kokoro), made on this PC. If its files are missing, the Windows voice is used."""
from __future__ import annotations

import queue
import re
import threading

import numpy as np

VOICES = {"bm_george": "George, calm and deep", "am_michael": "Michael, friendly", "am_onyx": "Onyx, very deep", "af_heart": "Heart, warm", "bf_emma": "Emma, clear"}
OTHER = {"hi": ("hm_omega", "hi"), "mr": ("hm_omega", "mr")}  # there is no Marathi voice, so the Hindi one reads it


def speakable(text: str) -> str:
    """Leave out what sounds bad when read aloud: links, code marks and folder names."""
    text = re.sub(r"```.*?```", " I have put the code on the screen. ", text, flags=re.S)
    text = re.sub(r"https?://(?:www\.)?([\w.-]+)\S*", r"\1", text)
    text = re.sub(r"[A-Za-z]:\\(?:[^\\\s]+\\)*([^\\\s]+)", r"\1", text)
    text = re.sub(r"[*_`#>|“”\"]+", "", text)
    return re.sub(r"\s+", " ", text).strip()[:900]


def sentences(text: str) -> list[str]:
    """Short pieces, so the first one can start while the rest is still being made."""
    parts = re.split(r"(?<=[.!?।;])\s+", text)
    out: list[str] = []
    for part in parts:
        if out and len(out[-1]) < 25:
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out


class Mouth:
    def __init__(self, folder, prefs):
        self.folder, self.prefs = folder, prefs
        self.level = 0.0
        self._voice, self._stop, self._lock = None, threading.Event(), threading.Lock()

    def load(self) -> None:
        if self._voice is None and (self.folder / "voice.onnx").exists():
            from kokoro_onnx import Kokoro
            self._voice = Kokoro(str(self.folder / "voice.onnx"), str(self.folder / "voices.bin"))

    def stop(self) -> None:
        self._stop.set()

    def make(self, text: str, lang: str):
        voice, code = OTHER.get(lang) or (self.prefs["voice"], "en-gb" if self.prefs["voice"].startswith("b") else "en-us")
        return self._voice.create(text, voice=voice, speed=1.05, lang=code)

    def say(self, text: str, lang: str = "en", on_start=lambda: None) -> bool:
        """Speak, and return True when it finished or False when it was stopped."""
        text = speakable(text)
        if not text:
            return True
        with self._lock:
            self._stop.clear()
            try:
                self.load()
                return self._natural(text, lang, on_start) if self._voice else self._windows(text, on_start)
            except Exception:  # noqa: BLE001 - no speakers must not stop the answer on the screen
                return True

    def _natural(self, text: str, lang: str, on_start) -> bool:
        import sounddevice
        ready: queue.Queue = queue.Queue(maxsize=2)

        def prepare():
            for part in sentences(text):
                if self._stop.is_set():
                    break
                try:
                    ready.put(self.make(part, lang))
                except Exception:  # noqa: BLE001 - skip a piece that cannot be pronounced
                    continue
            ready.put(None)
        threading.Thread(target=prepare, daemon=True, name="voice").start()
        stream = None
        try:
            while (item := ready.get()) is not None:
                if self._stop.is_set():
                    continue  # keep emptying the queue so the other thread can end
                sound, rate = item
                if stream is None:
                    stream = sounddevice.OutputStream(samplerate=rate, channels=1, dtype="float32")
                    stream.start()
                    on_start()
                for at in range(0, len(sound), 1024):
                    if self._stop.is_set():
                        break
                    self.level = min(1.0, float(np.sqrt(np.mean(sound[at:at + 1024] ** 2))) * 6)
                    stream.write(np.ascontiguousarray(sound[at:at + 1024], dtype=np.float32).reshape(-1, 1))
        finally:
            self.level = 0.0
            if stream:
                stream.abort() if self._stop.is_set() else stream.stop()
                stream.close()
        return not self._stop.is_set()

    def _windows(self, text: str, on_start) -> bool:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        on_start()
        voice.Speak(text, 1)  # 1 = do not wait
        while not voice.WaitUntilDone(80):
            if self._stop.is_set():
                voice.Speak("", 3)  # 3 = throw away what is left
                return False
        return True
