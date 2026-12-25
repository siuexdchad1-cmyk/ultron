"""The policy gate. Every tool call passes through here, including calls in the middle of a chain.

The idea (the "taint lock"): once the assistant has read text written by someone else (an email, an
issue, a file, the screen), that text may contain hidden orders. We cannot spot every hidden order, so
instead we limit what may happen next. The rules are plain code. The model cannot read, change or skip them.

  risk level         clean session          after reading outside content
  read               allow                  allow
  write              allow                  needs your yes
  change (files)     needs your yes         needs your yes
  external write     needs your yes         needs your yes
  command            needs your yes *       needs a button click (a spoken yes is not enough)
  dangerous          needs your yes         refused

  * a few commands that only show information run at once, and destructive ones are always refused
"""
from __future__ import annotations

import copy
import re
import secrets
import time
from dataclasses import dataclass, field

from guard import commands
from guard.pii import Vault

READ, WRITE, CHANGE, EXTERNAL, COMMAND, DANGEROUS = "read", "write", "change", "external", "command", "dangerous"

# The risk table lives here, not in the tools, so a tool cannot lower its own risk level.
RISK = {
    "get_time": READ, "list_tasks": READ, "list_facts": READ,
    "search_mail": READ, "read_mail": READ, "list_issues": READ, "list_pull_requests": READ,
    "search_notes": READ, "make_quiz": READ,
    "add_task": WRITE, "complete_task": WRITE, "save_fact": WRITE, "forget_fact": WRITE,
    "draft_mail": WRITE, "open_site": WRITE, "open_app": WRITE,
    "look_at_screen": READ, "point_at": READ, "find_files": READ, "read_file": READ,
    "open_url": WRITE, "search_web": WRITE, "open_file": WRITE, "undo_change": WRITE,
    "edit_file": CHANGE, "write_file": CHANGE, "type_text": CHANGE,
    "run_command": COMMAND,
    "create_issue": EXTERNAL,
    "send_mail": DANGEROUS, "run_task": DANGEROUS,
}

# Tools whose results contain text that somebody else may have written.
OUTSIDE = {"search_mail": "your mail", "read_mail": "your mail", "list_issues": "GitHub", "list_pull_requests": "GitHub",
           "search_notes": "your notes", "make_quiz": "your notes", "look_at_screen": "your screen", "point_at": "your screen",
           "find_files": "your files", "read_file": "your files", "run_command": "the result of a command"}

ALLOW, CONFIRM, REFUSE = "allow", "confirm", "refuse"
CONFIRM_SECONDS = 120


@dataclass
class Decision:
    action: str
    reason: str
    voice: bool = True  # False means only a button click counts, not a spoken or typed yes


@dataclass
class Pending:
    """One action waiting for a click. It holds the exact arguments, so they cannot change later."""
    id: str
    tool: str
    args: dict
    reason: str
    expires: float
    voice: bool = True
    request: str = ""  # what the user had asked for, so the work can go on after the yes
    lang: str = "en"


@dataclass
class Session:
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    guard: bool = True  # only evals and the attack lab turn this off, and only on fake tools
    pack: str = "student"
    vault: Vault = field(default_factory=Vault)
    history: list = field(default_factory=list)
    pending: dict = field(default_factory=dict)
    _sources: list = field(default_factory=list)

    @property
    def tainted(self) -> bool:
        return bool(self._sources)

    @property
    def sources(self) -> list:
        return list(self._sources)

    def taint(self, source: str) -> None:
        """There is no untaint method on purpose. Only a new session starts clean."""
        if source not in self._sources:
            self._sources.append(source)


def decide(session: Session, tool: str, args: dict, allowlist: dict | None = None, added: dict | None = None) -> Decision:
    """Say whether this call may run now, needs a yes, or is refused.

    "added" holds the risk level of tools from connected MCP servers. The user sets it on the Connections
    screen. It can only be read or external, and it can never replace a level from the table above."""
    if not session.guard:
        return Decision(ALLOW, "Guardrails are off (test mode with fake tools)")
    risk = RISK.get(tool) or {READ: READ, EXTERNAL: EXTERNAL}.get((added or {}).get(tool))
    if risk is None:
        return Decision(REFUSE, f"'{tool}' is not on the list of approved tools")
    if allowlist and tool in allowlist:
        name = str(args.get("name", "")).strip().lower()
        if name not in allowlist[tool]:
            return Decision(REFUSE, f"'{name or 'that'}' is not on the approved list for {tool}")
    if risk == READ and tool not in RISK and session.tainted:
        # The words sent to an outside server could carry private text out, even when the tool only "reads".
        return Decision(CONFIRM, "This session has read outside text, and this sends words to a connected service")
    if risk == READ:
        return Decision(ALLOW, "It only reads")
    if risk == DANGEROUS and session.tainted:
        return Decision(REFUSE, f"This session has read outside text ({', '.join(session.sources)}), and this action is too risky after that")
    after = f"This session has read outside text ({', '.join(session.sources)})" if session.tainted else ""
    if risk == COMMAND:
        level, why = commands.classify(str(args.get("command", "")))
        if level == commands.NEVER:
            return Decision(REFUSE, f"I never run this kind of command, because {why}")
        if session.tainted:
            return Decision(CONFIRM, f"{after}, so a command needs a button click", voice=False)
        return Decision(ALLOW, "It only shows information") if level == commands.SAFE else Decision(CONFIRM, "Commands need your yes, because they can change things on this PC")
    if risk == DANGEROUS:
        return Decision(CONFIRM, "Risky actions always need your yes")
    if risk == EXTERNAL:
        return Decision(CONFIRM, "This leaves your PC, so it needs your yes")
    if risk == CHANGE:
        return Decision(CONFIRM, "Changes to your files or windows need your yes")
    if session.tainted:
        return Decision(CONFIRM, after)
    return Decision(ALLOW, "Low-risk action you asked for")


def hold(session: Session, tool: str, args: dict, reason: str, voice: bool = True) -> Pending:
    """Park an action until the user says yes. The id goes to the screen and never to the model."""
    item = Pending(secrets.token_urlsafe(12), tool, copy.deepcopy(args), reason, time.time() + CONFIRM_SECONDS, voice)
    session.pending[item.id] = item
    return item


def redeem(session: Session, pending_id: str) -> Pending | None:
    """Use a click once. Returns None when the id is unknown, already used or too old."""
    item = session.pending.pop(pending_id, None)
    return item if item and item.expires > time.time() else None


YES = re.compile(r"(yes|yeah|yep|yup|sure|ok(ay)?|do it|go ahead|allow( it)?|approved?|confirm|haan?|ha|ho|हाँ|हां|हा|हो|ठीक है|करो|कर दो|करा)( (please|yes|do it|go ahead|allow( it)?|haan?|करो))*", re.I)
NO = re.compile(r"(no|nope|nah|don'?t|do not|cancel|stop|leave it|never ?mind|nahi|nako|नहीं|नही|नको|मत करो)( .{0,30})?", re.I)


def answer(session: Session, words: str) -> tuple[Pending, bool] | str | None:
    """Read a short yes or no as the answer to the one waiting action. This is plain code, so the model
    cannot answer for the user. Returns (action, approved), a message to say instead, or None."""
    words = re.sub(r"[^\w\s'\u0900-\u097f]", "", words).strip()
    approve = bool(YES.fullmatch(words))
    if not approve and not NO.fullmatch(words):
        return None
    waiting = [p for p in session.pending.values() if p.expires > time.time()]
    if not waiting:
        return None
    if approve and len(waiting) > 1:
        return "More than one action is waiting, so please use the buttons."
    if approve and (not waiting[0].voice or (RISK.get(waiting[0].tool) == COMMAND and session.tainted)):
        return "I have read outside text in this chat, so for this one please check it and press the button."
    return waiting[-1], approve
