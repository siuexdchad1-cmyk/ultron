"""How the assistant gets to know its user over time.

It learns three things, all kept on this PC and all visible (and deletable) on the Memory screen:
- habits: which abilities are used, and at what hour. This decides what the morning greeting starts with.
- lessons: short notes such as "keep answers short". Some come from fixed phrases. With a language model
  connected, one more look at the day's requests adds up to three.
- facts: only what the user says to remember (see tools/server.py).

It does not rewrite its own code. Lessons are only made from the user's own words, never from mail, files
or the screen, so nobody else can teach it. Private details are refused by guard/pii.py.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from guard import pii, scan

TOPICS = {"search_mail": "mail", "read_mail": "mail", "draft_mail": "mail", "list_issues": "GitHub", "list_pull_requests": "GitHub",
          "search_notes": "notes and deadlines", "make_quiz": "study", "list_tasks": "tasks", "add_task": "tasks", "look_at_screen": "help with the screen",
          "edit_file": "code and files", "read_file": "code and files", "open_app": "opening apps", "run_command": "commands", "search_web": "web searches"}
MAX_LESSONS = 30
TEACH = re.compile(r"\b(?:from now on|always|never|please don'?t|stop|i (?:really )?(?:prefer|like|love|hate|don'?t like|want you to)|i(?:'m| am) (?:a|an|learning|studying|working on|preparing))\b.{4,140}", re.I)
SHORT = re.compile(r"\b(too long|shorter|be brief|keep it short|less detail)\b", re.I)
LONG = re.compile(r"\b(more detail|explain more|too short|longer answers?)\b", re.I)


def may_keep(text: str) -> bool:
    return bool(text.strip()) and not pii.private(text) and not scan.find_injection(text) and not pii.TOKEN.search(text)


def add_lesson(store, text: str) -> bool:
    """Save one short note, unless it is private, suspicious or already known."""
    text = re.sub(r"\s+", " ", text).strip(" .")[:140]
    known = store.rows("lessons")
    if not may_keep(text) or any(text.lower() == row["text"].lower() for row in known):
        return False
    store.add("lessons", text=text)
    for old in known[MAX_LESSONS - 1:]:
        store.delete("lessons", old["id"])
    return True


def learn_from(store, words: str, tools: list[str], now: datetime | None = None) -> str | None:
    """Called after each clean request. Returns a new lesson, if there was one."""
    now = now or datetime.now()
    for topic in {TOPICS[t] for t in tools if t in TOPICS}:
        store.add("habits", topic=topic, hour=str(now.hour), day=now.strftime("%Y-%m-%d"))
    lesson = "Keep answers short" if SHORT.search(words) else "Give more detail in answers" if LONG.search(words) else None
    if lesson:
        opposite = "Give more detail in answers" if lesson.startswith("Keep") else "Keep answers short"
        for row in store.rows("lessons"):
            if row["text"] == opposite:
                store.delete("lessons", row["id"])
    elif (m := TEACH.search(words)) and not words.strip().endswith("?"):
        lesson = f"The user said: {m.group().strip()}"
    return lesson if lesson and add_lesson(store, lesson) else None


def favourites(store, hour: int | None = None, days: int = 30) -> list[str]:
    """Topics used most, newest month only. With an hour, only what is used around that time."""
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    rows = [r for r in store.rows("habits", 2000) if r["day"] >= since and (hour is None or abs(int(r["hour"]) - hour) <= 2)]
    return [topic for topic, _ in Counter(r["topic"] for r in rows).most_common(4)]


def about_user(store, name: str = "") -> str:
    """What goes into the system prompt."""
    parts = [f"The user's name is {name}." if name else ""]
    if lessons := [row["text"] for row in store.rows("lessons", 12)]:
        parts.append("What you have learned about how they like to work: " + "; ".join(lessons) + ".")
    if usual := favourites(store, datetime.now().hour):
        parts.append(f"Around this time they usually ask about {', '.join(usual)}.")
    return " ".join(filter(None, parts))


def morning_request(store, hour: int) -> str:
    """The words the app says to the assistant for the first greeting of the day."""
    part = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    first = favourites(store, hour) or favourites(store)
    start = f" Start with {' and '.join(first[:2])}, because that is what I usually look at." if first else ""
    return (f"Good {part}. Greet me in one friendly sentence, ask how I am, then give me my briefing: what I have to do today and what is due.{start} "
            "End with the one thing you would do first. Keep it under 90 words.")


async def reflect(store, model, now: datetime | None = None) -> int:
    """Once a day: ask the model what the user's own requests say about how they like to work."""
    since = ((now or datetime.now(timezone.utc)) - timedelta(days=1)).isoformat(timespec="seconds")
    said = [r["text"] for r in store.rows("turns", 300) if r["role"] == "user" and (r["created_at"] or "") >= since and may_keep(r["text"])]
    if len(said) < 5:
        return 0

    class Ask:  # the same shape as agent.core.Turn, without tools
        text, lang, tools, steps, failed, used, assistant_message = "", "en", [], [], {}, "", None
        messages = [{"role": "system", "content": "You help an assistant understand its user. From the user's requests below, write at most 3 short notes "
                     "about lasting preferences or routines that would make it more helpful. No personal details, no guesses about health, religion, politics "
                     "or feelings, nothing said only once by chance. Answer with a JSON list of strings, or [] if nothing is clear."},
                    {"role": "user", "content": json.dumps(said[:80], ensure_ascii=False)}]
    reply, _ = await model.complete(Ask())
    found = re.search(r"\[.*\]", reply, re.S)
    try:
        notes = json.loads(found.group()) if found else []
    except ValueError:
        return 0
    return sum(add_lesson(store, note) for note in notes[:3] if isinstance(note, str))
