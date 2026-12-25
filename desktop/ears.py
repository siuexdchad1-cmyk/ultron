"""Hear the user: wait for "Hey Ultron", then write down what they say.

Everything here runs on this PC. A tiny phrase spotter (sherpa-onnx) waits for the name, also while a TV
is on, and uses about 1% of the processor. Whisper writes down the request, and checks for the name once
more at every pause. Only words after the name are used. Sound is never saved or sent.
While the assistant is speaking the microphone is ignored, so it cannot answer or approve itself.
"""
from __future__ import annotations

import collections
import difflib
import queue
import re
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

RATE, BLOCK = 16000, 512
START, KEEP = 0.5, 0.3  # how sure the detector must be that this is a voice
PAUSE, LONGEST = 0.8, 14.0  # a silence this long ends the sentence
GREETINGS = {"hey", "hay", "hi", "he", "a", "ok", "okay", "hello", "ay", "eh", "hé", "yo"}
JUNK = re.compile(r"^\W*(thank you( for watching)?|thanks for watching|you|bye|\[.*\]|\(.*\)|subscribe.*|धन्यवाद)?\W*$", re.I)


def split_wake(text: str, name: str) -> tuple[bool, str]:
    """Was the name said? Returns (yes or no, the words after it).

    It may come after other words, because in a room with a TV or friends the sentences run together.
    Near misses count ("ultra on"), a little more freely right after "hey". Without "hey" the name must
    come first, so talking about the assistant does not wake it."""
    words = [(m.group(), m.end()) for m in re.finditer(r"[^\s,.!?;:\-–…]+", text)]
    want = re.sub(r"\W", "", name.lower())
    for at in range(len(words)):
        greeted = at > 0 and words[at - 1][0].lower() in GREETINGS
        if not greeted and at > 1:
            continue
        best = (0.0, -1)
        for length in (1, 2):
            if at + length <= len(words):
                heard = re.sub(r"\W", "", "".join(w for w, _ in words[at:at + length]).lower())
                best = max(best, (difflib.SequenceMatcher(None, heard, want).ratio(), -length))
        if best[0] >= (0.72 if greeted and len(words[at - 1][0]) > 1 else 0.8):
            return True, text[words[at - best[1] - 1][1]:].strip(" ,.!?;:-–…")
    return False, ""


class Spotter:
    """Waits for "hey <name>" in a stream of sound. The model is small and comes with the app."""

    def __init__(self, name: str):
        import sentencepiece
        import sherpa_onnx
        folder = Path(__file__).with_name("spotter")
        pieces = sentencepiece.SentencePieceProcessor(model_file=str(folder / "bpe.model"))
        # Ways people and speakers say it. The spotter only knows spellings, not sounds.
        likely = ["ULTRON", "ALTRON", "ULTRA ON", "ALL TRON", "OLTRON", "ULTRAN", "ULTRUN"] if name.lower() == "ultron" else [re.sub(r"[^A-Z ]", "", name.upper())]
        phrases = [f"HEY {n}" for n in likely] + [f"HI {likely[0]}"]
        lines = "\n".join(" ".join(pieces.encode(p, out_type=str)) for p in phrases)
        with tempfile.TemporaryDirectory() as spare:
            file = Path(spare) / "names.txt"
            file.write_text(lines + "\n", encoding="utf-8")
            self._engine = sherpa_onnx.KeywordSpotter(tokens=str(folder / "tokens.txt"), encoder=str(folder / "encoder.onnx"), decoder=str(folder / "decoder.onnx"),
                                                      joiner=str(folder / "joiner.onnx"), keywords_file=str(file), num_threads=1, keywords_score=3.0, keywords_threshold=0.05)
        self.name, self._stream = name, self._engine.create_stream()

    def heard(self, block) -> bool:
        self._stream.accept_waveform(RATE, block)
        found = False
        while self._engine.is_ready(self._stream):
            self._engine.decode_stream(self._stream)
            if self._engine.get_result(self._stream):
                self._engine.reset_stream(self._stream)
                found = True
        return found


class Ears:
    """on_event(kind, data) gets: hearing, wake, text, quiet, mic_problem."""

    def __init__(self, folder, prefs, on_event):
        self.folder, self.prefs, self.on_event = folder, prefs, on_event
        self._blocks: queue.Queue = queue.Queue(maxsize=400)
        self._open_until = 0.0  # until then, words count without the name
        self._stopped, self.deaf, self.problem = threading.Event(), False, ""
        self.level = 0.0  # how loud it is now, for the ring on the screen
        self._quick = self._good = self._detector = self._spotter = None

    # ---- Controls used by the rest of the app ----------------------------------------------------
    def start(self) -> None:
        threading.Thread(target=self._guarded, daemon=True, name="ears").start()

    def stop(self) -> None:
        self._stopped.set()

    def open(self, seconds: float) -> None:
        """Listen without the name for a moment: after the button, the shortcut, or an answer."""
        self._open_until = time.monotonic() + seconds

    def shut(self) -> None:
        self._open_until = 0.0

    @property
    def is_open(self) -> bool:
        return time.monotonic() < self._open_until

    # ---- The loop ------------------------------------------------------------------------------
    def load(self) -> None:
        from faster_whisper import WhisperModel
        from faster_whisper.vad import get_vad_model
        self._detector = get_vad_model()
        self._spotter = Spotter(self.prefs["name"])
        self._quick = WhisperModel(str(self.folder / "base"), device="cpu", compute_type="int8", cpu_threads=4)
        self._good = WhisperModel(str(self.folder / "small"), device="cpu", compute_type="int8", cpu_threads=6)

    def _guarded(self) -> None:
        self.load()
        self.on_event("ready", "")
        while not self._stopped.is_set():
            try:
                self._listen()
            except Exception as error:  # noqa: BLE001 - unplugged or blocked microphone: say so and keep trying
                if not self.problem:
                    self.problem = "I cannot use the microphone. Check that one is connected and allowed in Windows privacy settings."
                    self.on_event("mic_problem", f"{self.problem} ({type(error).__name__})")
                self._stopped.wait(5)

    def _device(self):
        import sounddevice
        for number, item in enumerate(sounddevice.query_devices()):
            if self.prefs["mic"] and item["name"] == self.prefs["mic"] and item["max_input_channels"] > 0:
                return number
        return None

    def _listen(self) -> None:
        import sounddevice

        def heard(data, frames, when, status):
            try:
                self._blocks.put_nowait(data[:, 0].copy())
            except queue.Full:
                pass
        with sounddevice.InputStream(samplerate=RATE, blocksize=BLOCK, channels=1, dtype="float32", device=self._device(), callback=heard) as stream:
            if self.problem:
                self.problem = ""
                self.on_event("quiet", "")
            chosen, silent = self.prefs["mic"], 0
            if self._spotter.name != self.prefs["name"]:
                self._spotter = Spotter(self.prefs["name"])
            while not self._stopped.is_set() and self.prefs["mic"] == chosen and self.prefs["name"] == self._spotter.name:
                try:
                    self.feed(self._blocks.get(timeout=1))
                    silent = 0
                except queue.Empty:
                    silent += 1
                    if silent > 4 or not stream.active:
                        raise OSError("the microphone went silent") from None

    _recent: collections.deque = None
    _said: list = None
    _last_voice = 0
    _loudest = 0.0
    _hit = None  # (when the spotter heard the name, how much sound came before that)

    def feed(self, block) -> None:
        """Take 32 ms of sound. Split out so tests can play recordings through the real path."""
        self.level = min(1.0, float(np.sqrt(np.mean(block * block))) * 9)
        if self._recent is None:
            self._recent, self._said, self._hit, self._count = collections.deque(maxlen=32), None, None, 0
        if self.deaf:
            self._recent.clear()
            self._said = self._hit = None
            return
        self._recent.append(block)
        self._count += 1
        if self._spotter and self.prefs["wake"] and not self.is_open and not self._hit and self._spotter.heard(block):
            # Glow at once, and keep listening: the request may follow in the same breath.
            before = (self._said or list(self._recent))[-80:]  # about 2.5 seconds, so the name itself is in there
            self._loudest = float(np.sqrt(np.mean(np.concatenate(before[-24:]) ** 2)))
            self._said, self._last_voice, self._hit = before, self._count, (self._count, sum(map(len, before)))
            self.on_event("wake", "")
        if self._said is not None:
            self._said.append(block)
        if self._count % 4 or len(self._recent) < 8:
            return
        if self._said is None and not self.is_open and not self.prefs["wake"]:
            return
        # The detector changes its input, so it gets a copy.
        sure = float(np.max(self._detector(np.concatenate(self._recent).copy())[-5:]))
        if self._said is None:
            if sure > START:
                self._said, self._last_voice, self._loudest = list(self._recent)[-20:], self._count, 0.0
                if self.is_open:
                    self.on_event("hearing", "")
            return
        # The one who talks to us is the loudest. When they stop, a TV that goes on must not keep the sentence open.
        now = float(np.sqrt(np.mean(np.concatenate(self._said[-8:]) ** 2)))
        self._loudest = max(self._loudest, now)
        if sure > KEEP and now > self._loudest * 0.33:
            self._last_voice = self._count
        quiet, length = (self._count - self._last_voice) * BLOCK / RATE, len(self._said) * BLOCK / RATE
        if quiet > PAUSE or length > LONGEST:
            sound, hit = np.concatenate(self._said), self._hit
            after = (self._last_voice - hit[0]) * BLOCK / RATE if hit else 0.0
            self._said = self._hit = None
            self._recent.clear()
            if hit:
                self._after_name(sound, hit[1], after)
            else:
                self._understand(sound)

    def _write(self, model, sound, lang: str) -> str:
        parts, _ = model.transcribe(sound, language=lang, beam_size=1 if model is self._quick else 3, without_timestamps=True,
                                    condition_on_previous_text=False, temperature=0.0)
        return " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.8).strip()

    def _after_name(self, sound, start: int, spoken: float) -> None:
        """The spotter heard the name. Find the request that came with it, if there was one."""
        if spoken < 0.4:  # only the name; the ears stay open for the request
            return
        lang, name = self.prefs["lang"], self.prefs["name"]
        self.on_event("hearing", "")
        woke, rest = split_wake(self._write(self._good, sound, lang), name)
        if not woke:  # other talk got in the way, so use only the sound after the name
            rest = self._write(self._good, sound[max(0, start - int(0.3 * RATE)):], lang)
        if JUNK.match(rest):
            self.on_event("quiet", "")
        else:
            self.shut()
            self.on_event("text", rest)

    def _understand(self, sound) -> None:
        lang, was_open = self.prefs["lang"], self.is_open
        if was_open:
            text = self._write(self._good, sound, lang)
            _, rest = split_wake(text, self.prefs["name"])
            text = rest or text
            if JUNK.match(text):
                self.on_event("quiet", "")
            else:
                self.shut()
                self.on_event("text", text)
            return
        woke, rest = split_wake(self._write(self._quick, sound, "en"), self.prefs["name"])
        if not woke:
            return
        if len(rest.split()) < 1:
            self.on_event("wake", "")
            return
        self.on_event("hearing", "")
        # The request was said in the same breath. Write it again with the better model.
        better = self._write(self._good, sound, lang)
        again, after = split_wake(better, self.prefs["name"])
        text = after if again and after else better if lang != "en" and better else rest
        self.on_event("text", text)
