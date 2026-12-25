"""The conversation engine of the Windows app, with a pretend voice and no window."""
import asyncio
import os
from datetime import datetime

import pytest

if os.name != "nt":
    pytest.skip("the desktop app needs Windows", allow_module_level=True)

from desktop.ears import split_wake
from desktop.mouth import sentences, speakable
from desktop.runtime import Runtime
from tools.pc import SamplePC


class Mouth:
    def __init__(self):
        self.said = []

    def say(self, text, lang):
        self.said.append(text)
        return True

    def stop(self):
        pass


class Ears:
    deaf = is_open = False
    problem = ""

    def __init__(self):
        self.opened = []

    def open(self, seconds):
        self.opened.append(seconds)

    def shut(self):
        pass

    stop = shut


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr("agent.config.load_dotenv", lambda *a: None)
    for key in ("GROQ_API_KEY", "GOOGLE_API_KEY", "OLLAMA_MODEL", "GITHUB_REPO"):
        monkeypatch.delenv(key, raising=False)
    app = Runtime(tmp_path, Ears(), Mouth())
    app.prefs.set(user="Arya", welcomed=True)
    app.reload()
    app.hub.pc = SamplePC()
    app.new_chat(tell=False)
    return app


def play(app, *words):
    async def go():
        app.loop = asyncio.get_running_loop()
        for text in words:
            await app.handle(text, spoken=True)
    asyncio.run(go())
    return [e for e in app.feed if e["type"] == "reply"]


def test_a_spoken_yes_runs_the_waiting_command(app):
    play(app, "run command npm test")
    assert app.session.pending and not app.hub.pc.log
    assert app.ears.opened[-1] == 25, "it listens longer while it waits for a yes"
    play(app, "Yes, do it.")
    assert app.hub.pc.log == [("run", "npm test")]


def test_a_spoken_no_cancels(app):
    replies = play(app, "run command npm test", "No.")
    assert not app.hub.pc.log and "Cancelled" in replies[-1]["text"]


def test_after_the_screen_was_read_a_command_needs_the_button(app):
    play(app, "what is on my screen", "run command npm test", "yes")
    assert not app.hub.pc.log and app.session.pending

    async def click():
        app.loop = asyncio.get_running_loop()
        await app.answer(next(iter(app.session.pending)), True)
    asyncio.run(click())
    assert app.hub.pc.log == [("run", "npm test")]


def test_new_chat_is_clean(app):
    play(app, "what is on my screen")
    assert app.session.tainted
    play(app, "new chat")
    assert not app.session.tainted and not app.session.history


def test_services_that_are_not_connected_say_so(app):
    assert "Gmail is not connected" in play(app, "check my mail")[-1]["text"]


def test_the_morning_greeting_comes_once_a_day_and_only_when_somebody_is_there(app):
    async def go():
        app.loop = asyncio.get_running_loop()
        early, morning = datetime(2027, 1, 5, 3, 0), datetime(2027, 1, 5, 7, 30)
        return [await app._morning(early, lambda: 0), await app._morning(morning, lambda: 600), await app._morning(morning, lambda: 5),
                await app._morning(morning, lambda: 5), await app._morning(datetime(2027, 1, 6, 8, 0), lambda: 5)]
    play(app, "Remind me to print the report by Friday")
    assert asyncio.run(go()) == [False, False, True, False, True]
    assert "print the report" in app.mouth.said[-1] and app.mouth.said[-1].startswith("Good morning, Arya")


def test_the_ring_shows_when_a_yes_is_needed_and_the_window_opens(app):
    rings, shown = [], []
    app.ring, app.show = rings.append, lambda: shown.append(1)
    play(app, "what time is it")
    assert rings[:2] == ["idle", "thinking"] and "speaking" in rings and not shown
    play(app, "run command npm test")
    assert rings[-1] == "asking" and shown


def test_a_request_nobody_answered_stops_asking(app, monkeypatch):
    monkeypatch.setattr("guard.policy.CONFIRM_SECONDS", 1.0)
    rings = []
    app.ring = rings.append

    async def go():
        app.loop = asyncio.get_running_loop()
        await app.handle("run command npm test")
        assert rings[-1] == "asking"
        await asyncio.sleep(2.2)
    asyncio.run(go())
    assert rings[-1] != "asking"
    play(app, "yes")
    assert not app.hub.pc.log


def test_the_password_locks_the_window(tmp_path):
    from fastapi.testclient import TestClient
    from agent.server import create_app
    from desktop.api import add_desktop
    app = Runtime(tmp_path, Ears(), Mouth())
    app.reload()
    app.new_chat(tell=False)
    web = TestClient(create_app(desktop=lambda a: add_desktop(a, app, "key", None)), headers={"X-Assistant": "1"})
    assert web.get("/api/ultron").status_code == 403 and web.get("/start?key=wrong").status_code == 403
    web.get("/start?key=key")
    assert web.post("/api/ultron/password", json={"new": "abc"}).status_code == 400
    assert web.post("/api/ultron/password", json={"new": "sesame"}).status_code == 200
    web.post("/api/ultron/lock")
    for path in ("/api/ultron", "/api/ultron/memory", "/api/ultron/home", "/api/memory", "/api/ultron/events"):
        assert web.get(path).status_code == 401, path
    assert web.post("/api/ultron/login", json={"password": "wrong"}).status_code == 400
    assert web.post("/api/ultron/login", json={"password": "sesame"}).status_code == 200
    assert web.get("/api/ultron").status_code == 200
    assert web.post("/api/ultron/password", json={"new": "", "old": "wrong"}).status_code == 400
    assert b"sesame" not in (tmp_path / "secrets.bin").read_bytes()
    from desktop.lock import Lock
    assert Lock(app.prefs).closed, "it is locked again after a restart"


def test_forgetting_the_password_erases_what_it_protected(tmp_path):
    from desktop.lock import Lock
    from fastapi.testclient import TestClient
    from agent.server import create_app
    from desktop.api import add_desktop
    app = Runtime(tmp_path, Ears(), Mouth())
    app.reload()
    app.new_chat(tell=False)
    app.prefs.set_connection("GROQ_API_KEY", "gsk_x")
    app.store.add("facts", text="my secret plan")
    app.lock.set("sesame")
    app.lock = Lock(app.prefs)
    web = TestClient(create_app(desktop=lambda a: add_desktop(a, app, "key", None)), headers={"X-Assistant": "1"})
    web.get("/start?key=key")
    assert web.post("/api/ultron/reset", json={}).status_code == 200
    assert not app.store.rows("facts") and not app.prefs.connection("GROQ_API_KEY") and web.get("/api/ultron").status_code == 200


def test_the_window_never_gets_a_key(app):
    app.prefs.set_connection("GROQ_API_KEY", "gsk_" + "very_secret")
    app.reload()
    assert "very_secret" not in str(app.public()) and app.public()["saved"]["GROQ_API_KEY"] is True


@pytest.mark.parametrize("text,want", [("Hey Ultron, open Chrome", (True, "open Chrome")), ("hey ultra on what's up", (True, "what's up")), ("Altron.", (True, "")),
                                       ("The ultra marathon is on", (False, "")), ("Hey Austin", (False, "")), ("I told him about Ultron today", (False, "")), ("so let's try it. Hey, Ultron, open Chrome", (True, "open Chrome")), ("in hay-altron", (True, "")),
                                       ("hey everyone, welcome back", (False, "")), ("a neutron star", (False, "")), ("he turned on the light", (False, ""))])
def test_wake_name(text, want):
    assert split_wake(text, "Ultron") == want


def test_what_is_read_aloud():
    assert speakable("See **C:\\Users\\a\\main.py** at https://www.x.com/long?a=1") == "See main.py at x.com"
    assert sentences("Hi. This is a longer sentence for you. And one more here now.") == ["Hi. This is a longer sentence for you.", "And one more here now."]
