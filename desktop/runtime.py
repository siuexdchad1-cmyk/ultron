"""The heart of the desktop app: one conversation, fed by voice or typing, shown on the screen and spoken.

It also starts the first greeting of the day and the daily look back (agent/learn.py).
Everything the window shows arrives as events, so voice and typing look the same.
"""
from __future__ import annotations

import asyncio
import ctypes
import json
import re
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from agent import learn
from agent.config import Settings
from agent.core import LANGUAGES, Agent
from agent.keys import CONNECTION_KEYS, Prefs
from agent.llm import ModelChain
from agent.memory import open_store
from agent.vision import Vision
from desktop.lock import Lock
from desktop.models import Models
from guard import policy
from tools.external import External
from tools.pc import WindowsPC
from tools.screen import Screen
from tools.server import Hub

# A chat that was quiet this many seconds starts again, clean. Sooner when it has read outside text, so that
# "open Chrome" does not ask for a yes long after the morning mail was read.
FRESH_AFTER, FRESH_AFTER_OUTSIDE = 15 * 60, 3 * 60
NEW_CHAT = re.compile(r"(start (a )?)?(new|fresh|clean) (chat|session|conversation|start)|start over|नई चैट", re.I)
HUSH = re.compile(r"(stop|quiet|be quiet|shut up|enough|stop talking|that'?s all|nothing|never ?mind|go to sleep|बस|चुप|थांब)( (please|now|ultron|thanks))*", re.I)
WAITING, FOLLOW_UP = 25, 7


def idle_seconds() -> float:
    """How long nobody has touched this PC."""
    class Info(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
    info = Info(ctypes.sizeof(Info), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) / 1000


class Runtime:
    def __init__(self, folder: Path, ears=None, mouth=None, show=lambda: None, ring=lambda state: None):
        self.folder, self.prefs = folder, Prefs(folder)
        self.show, self.ring = show, ring  # the window, and the glowing ring at the edge of the screen
        self.lock = Lock(self.prefs)
        self.models = Models(folder / "models", self._models_changed)
        self.ears, self.mouth = ears, mouth
        self.loop: asyncio.AbstractEventLoop | None = None
        self.listeners: set[asyncio.Queue] = set()
        self.feed: deque = deque(maxlen=80)  # so a reopened window shows the chat again
        self.state, self.last_used = "idle", 0.0
        self.busy = asyncio.Lock()
        self.screen = Screen()
        self.external = External(self.prefs)
        self.store = None
        self._tasks: set = set()

    # ---- Start and stop ------------------------------------------------------------------------
    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.reload()
        self.new_chat(tell=False)
        self.external.start()
        self.screen.watch()
        self.soon(self._every_minute())
        if self.models.ready:
            self._start_voice()
        self.soon(asyncio.to_thread(lambda: self.hub.pc.apps))  # so the first "open Chrome" is quick

    async def close(self) -> None:
        if self.ears:
            self.ears.stop()
        if self.mouth:
            self.mouth.stop()
        await self.external.close()

    def soon(self, work) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def settings(self) -> Settings:
        base = Settings.load().env
        return Settings({**base, **{name: value for name in CONNECTION_KEYS if (value := self.prefs.connection(name))}})

    def reload(self) -> None:
        """Use new keys and settings at once, without a restart."""
        settings = self.settings()
        self.store = self.store or open_store(settings, self.folder / "memory.db")
        vision = Vision(settings)
        self.screen.vision = vision if vision.ready else None
        self.hub = Hub.for_desktop(settings, self.store, WindowsPC(self.prefs["folders"], self.folder, self.screen), self.external)
        # Gemini goes first here, because its free plan allows longer requests and it can also see.
        self.model = ModelChain.from_settings(settings, "gemini,groq,ollama")
        self.agent = Agent(self.hub, self.model, self.folder / "trace.jsonl", self.prefs)

    def _start_voice(self) -> None:
        if self.ears is None:
            from desktop.ears import Ears
            from desktop.mouth import Mouth
            self.mouth = Mouth(self.models.folder, self.prefs)
            self.ears = Ears(self.models.folder, self.prefs, self._heard)
            threading.Thread(target=self.mouth.load, daemon=True).start()
            self.ears.start()

    def _models_changed(self) -> None:
        def update():
            if self.models.ready:
                self._start_voice()
            self.emit({"type": "status"}, keep=False)
        if self.loop:
            self.loop.call_soon_threadsafe(update)

    # ---- Events for the window -------------------------------------------------------------------
    def emit(self, event: dict, keep: bool = True) -> None:
        if event["type"] == "confirm":
            event["until"] = time.time() + event["seconds"]
            if self.loop:  # when nobody answers in time, the ring and the window stop asking
                self.loop.call_later(event["seconds"] + 1, self._time_is_up)
        if keep:
            self.feed.append(event)
        for listener in list(self.listeners):
            if listener.qsize() < 500:
                listener.put_nowait(event)

    def _time_is_up(self) -> None:
        self.set_state(self.state)
        self.emit({"type": "status"}, keep=False)

    def set_state(self, state: str) -> None:
        self.state = state
        waiting = any(p.expires > time.time() for p in self.session.pending.values())
        self.ring("asking" if waiting and state in ("idle", "listening") else state)
        self.emit({"type": "state", "state": state}, keep=False)

    # ---- Hearing ---------------------------------------------------------------------------------
    def _heard(self, kind: str, data: str) -> None:
        """Called from the listening thread."""
        self.loop.call_soon_threadsafe(self._on_heard, kind, data)

    def _on_heard(self, kind: str, data: str) -> None:
        if kind == "wake":
            self.listen(9)
        elif kind == "ready":  # one short glow: from now on it hears its name
            self.ring("hearing")
            self.loop.call_later(1.6, lambda: self.set_state(self.state))
        elif kind == "hearing":
            self.set_state("hearing")
        elif kind == "text":
            self.soon(self.handle(data, spoken=True))
        elif kind == "quiet":
            self.set_state("listening" if self.ears.is_open else "idle")
        elif kind == "mic_problem":
            self.emit({"type": "problem", "text": data})

    def listen(self, seconds: float = 12) -> None:
        """Listen now, without the wake name."""
        if not self.ears:
            return self.emit({"type": "problem", "text": "The voice files are not ready yet. You can type for now."})
        if self.mouth:
            self.mouth.stop()
        self.ears.deaf = False
        self.ears.open(seconds)
        self.set_state("listening")
        self.loop.call_later(seconds + 0.3, self._close_ear)

    def _close_ear(self) -> None:
        if self.state == "listening" and not self.ears.is_open:
            self.set_state("idle")

    def hush(self) -> None:
        if self.mouth:
            self.mouth.stop()
        if self.ears:
            self.ears.shut()
        if self.state != "thinking":
            self.set_state("idle")

    # ---- The conversation ------------------------------------------------------------------------
    def new_chat(self, tell: bool = True) -> None:
        self.session = policy.Session(pack="ultron")
        self.feed.clear()
        self.emit({"type": "new_chat"}, keep=False)
        if tell:
            self.emit({"type": "reply", "text": "Fresh start. What do you need?", "sources": []})

    def level(self) -> float:
        """How loud the one who is talking is, for the ring."""
        voice = self.mouth if self.state == "speaking" else self.ears if self.state in ("listening", "hearing") else None
        return getattr(voice, "level", 0.0)

    def _mark(self, item_id: str, done: str) -> None:
        for event in self.feed:
            if event.get("id") == item_id:
                event["done"] = done
        self.emit({"type": "answered", "id": item_id, "done": done}, keep=False)

    async def handle(self, text: str, spoken: bool = False) -> None:
        """One thing the user said or typed."""
        text = text.strip()[:2000]
        if not text:
            return
        self.hush()
        if HUSH.fullmatch(text.strip(" .!?")) and not self.session.pending:
            return
        async with self.busy:
            if NEW_CHAT.fullmatch(text.strip(" .!?")):
                self.new_chat()
                return await self.speak("Fresh start. What do you need?")
            answer = policy.answer(self.session, text)
            if isinstance(answer, str):
                self.emit({"type": "you", "text": text})
                self.emit({"type": "reply", "text": answer, "sources": self.session.sources})
                return await self.speak(answer)
            if answer:
                self.emit({"type": "you", "text": text})
                return await self._finish(answer[0].id, answer[1])
            if self.session.history and time.monotonic() - self.last_used > (FRESH_AFTER_OUTSIDE if self.session.tainted else FRESH_AFTER):
                self.new_chat(tell=False)
            self.emit({"type": "you", "text": text})
            await self._run(text)

    async def answer(self, item_id: str, approve: bool) -> None:
        """A click on yes or no."""
        async with self.busy:
            await self._finish(item_id, approve)

    async def _run(self, text: str, learn_it: bool = True) -> str:
        self.set_state("thinking")
        reply, tools = "", []
        try:
            async for event in self.agent.run(self.session, text, self.prefs["lang"]):
                self.emit(event)
                if event["type"] == "confirm":
                    self.show()  # the user must be able to read what they say yes to
                elif event["type"] == "reply":
                    reply, tools = event["text"], event["tools"]
            if learn_it and not self.session.pending:
                # Only the user's own words teach it, and only when no private detail is in them.
                lesson = learn.learn_from(self.store, text, tools)
                if lesson:
                    self.emit({"type": "learned", "text": lesson})
        except Exception as error:  # noqa: BLE001 - the window must never hang on "thinking"
            reply = f"Something broke while I was working ({type(error).__name__}). Please try again."
            self.emit({"type": "reply", "text": reply, "sources": self.session.sources})
        self.last_used = time.monotonic()
        await self.speak(reply)
        return reply

    async def _finish(self, item_id: str, approve: bool) -> None:
        self.set_state("thinking")
        self._mark(item_id, "sending")
        result = await self.agent.confirm(self.session, item_id, approve)
        done = result.pop("done", None)
        self._mark(item_id, "no" if not approve else "yes" if result["ok"] else "failed")
        text = result["text"]
        # With a language model connected, the work goes on: it reads the result and does the next step.
        if done and len(self.model.models) > 1:
            async for event in self.agent.resume(self.session, *done):
                self.emit(event)
                if event["type"] == "confirm":
                    self.show()
                if event["type"] == "reply":
                    text = event["text"]
        else:
            self.emit({"type": "reply", "text": text, "sources": self.session.sources})
        self.last_used = time.monotonic()
        await self.speak(text if len(text) < 500 else "Done. The result is on the screen.")

    async def speak(self, text: str) -> None:
        """Say it, then listen for a short moment so the user can answer without the wake name."""
        finished = True
        if self.prefs["speak"] and self.mouth and text:
            self.set_state("speaking")
            if self.ears:
                self.ears.deaf = True
            try:
                finished = await asyncio.to_thread(self.mouth.say, text, self.prefs["lang"])
                await asyncio.sleep(0.25)  # let the echo in the room fade
            finally:
                if self.ears:
                    self.ears.deaf = False
        if self.state == "listening":
            return  # the user pressed the button while it was speaking
        self.set_state("idle")
        if finished and self.ears and (self.session.pending or self.prefs["follow_up"]):
            self.listen(WAITING if self.session.pending else FOLLOW_UP)

    # ---- By itself -------------------------------------------------------------------------------
    async def _every_minute(self) -> None:
        await asyncio.sleep(6)
        while True:
            try:
                await self._morning()
            except Exception as error:  # noqa: BLE001
                self.emit({"type": "problem", "text": f"The greeting did not work ({type(error).__name__})."})
            await asyncio.sleep(45)

    async def _morning(self, now: datetime | None = None, idle=idle_seconds) -> bool:
        """The first time each day that somebody is at the PC after 5 am."""
        now = now or datetime.now()
        today = now.strftime("%Y-%m-%d")
        if not self.prefs["morning"] or not self.prefs["welcomed"] or self.prefs["last_greeted"] == today or now.hour < 5 or idle() > 90 or self.busy.locked():
            return False
        self.prefs.set(last_greeted=today)
        async with self.busy:
            if len(self.model.models) > 1:  # yesterday first, so today's greeting already uses it
                try:
                    if await learn.reflect(self.store, self.model):
                        self.emit({"type": "learned", "text": "I looked back at yesterday and noted what I learned. You can check it under Memory."})
                except Exception:  # noqa: BLE001 - no internet is no reason to skip the greeting
                    pass
            self.new_chat(tell=False)
            await self._run(self.morning_words(now), learn_it=False)
        return True

    def morning_words(self, now: datetime) -> str:
        return learn.morning_request(self.store, now.hour)

    def wipe(self) -> None:
        for table in ("facts", "tasks", "lessons", "turns", "habits"):
            while rows := self.store.rows(table, 500):
                for row in rows:
                    self.store.delete(table, row["id"])
        for old in (*self.folder.glob("trace.*"), *(self.folder / "backups").glob("*")):
            old.unlink(missing_ok=True)
        self.new_chat(tell=False)

    def home(self) -> dict:
        """Everything on the first page. All of it is real: nothing here is sample data."""
        tasks = [t for t in self.store.rows("tasks") if t["done"] != "yes"]
        habits, days = self.store.rows("habits", 2000), []
        for back in range(13, -1, -1):
            day = datetime.now() - timedelta(days=back)
            days.append({"day": day.strftime("%a %d %b"), "count": sum(h["day"] == day.strftime("%Y-%m-%d") for h in habits)})
        modes = self.settings().modes()
        links = [{"name": name, "on": modes[key] == "live"} for name, key in (("Gmail", "gmail"), ("GitHub", "github"), ("Notion", "notion"))]
        return {"tasks": tasks, "days": days, "topics": learn.favourites(self.store), "lessons": self.store.rows("lessons", 3), "links": links,
                "recent": [t for t in self.store.rows("turns", 12) if t["role"] == "user"][:5]}

    async def inbox(self) -> dict:
        """The newest mail and issues, read straight from the services for the screen. The model does not see this."""
        async def fetch(name, work):
            if name in self.hub.missing:
                return None
            try:
                return await asyncio.wait_for(asyncio.to_thread(work), 25)
            except Exception as error:  # noqa: BLE001
                return {"problem": f"{name} did not answer ({type(error).__name__})"}
        mail, issues = await asyncio.gather(fetch("Gmail", lambda: self.hub.mail.search_mail("")[:5]), fetch("GitHub", lambda: self.hub.code.issues("issue")[:5]))
        return {"mail": mail, "issues": issues}

    # ---- What the window needs to know -------------------------------------------------------------
    def public(self) -> dict:
        p = self.prefs
        return {
            "password": self.lock.on, "prefs": {k: p[k] for k in ("name", "user", "lang", "voice", "ring", "wake", "speak", "follow_up", "autostart", "morning", "hotkey", "mic", "folders", "welcomed")},
            "languages": LANGUAGES, "state": self.state, "models": self.models.public(), "model": self.model.name, "smart": len(self.model.models) > 1,
            "sees": self.screen.vision is not None, "sources": self.session.sources, "modes": self.settings().modes(), "mic_problem": self.ears.problem if self.ears else "",
            "saved": {k: (bool(p.connection(k)) if secret else p.connection(k)) for k, secret in CONNECTION_KEYS.items()},
            "servers": [s.public() for s in self.external.servers.values()], "feed": list(self.feed),
        }


def lines(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
