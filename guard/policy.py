"""The policy gate. Every tool call passes through here, including calls in the middle of a chain.

The idea (the "taint lock"): once the assistant has read text written by someone else (an email, an
issue, a note), that text may contain hidden orders. We cannot spot every hidden order, so instead we
limit what may happen next. The rules are plain code. The model cannot read, change or skip them.

  risk level         clean session          after reading outside content
  read               allow                  allow
  write              allow                  needs a button click
  external write     needs a button click   needs a button click
  dangerous          needs a button click   refused
"""
from __future__ import annotations

import copy
import secrets
import time
from dataclasses import dataclass, field

from guard.pii import Vault

READ, WRITE, EXTERNAL, DANGEROUS = "read", "write", "external", "dangerous"

# The risk table lives here, not in the tools, so a tool cannot lower its own risk level.
RISK = {
    "get_time": READ, "list_tasks": READ, "list_facts": READ,
    "search_mail": READ, "read_mail": READ, "list_issues": READ, "list_pull_requests": READ,
    "search_notes": READ, "make_quiz": READ,
    "add_task": WRITE, "complete_task": WRITE, "save_fact": WRITE, "forget_fact": WRITE,
    "draft_mail": WRITE, "open_site": WRITE, "open_app": WRITE,
    "create_issue": EXTERNAL,
    "send_mail": DANGEROUS, "run_task": DANGEROUS,
}

# Tools whose results contain text that somebody else may have written.
OUTSIDE = {"search_mail": "your mail", "read_mail": "your mail", "list_issues": "GitHub", "list_pull_requests": "GitHub",
           "search_notes": "your notes", "make_quiz": "your notes"}

ALLOW, CONFIRM, REFUSE = "allow", "confirm", "refuse"
CONFIRM_SECONDS = 120


@dataclass
class Decision:
    action: str
    reason: str


@dataclass
class Pending:
    """One action waiting for a click. It holds the exact arguments, so they cannot change later."""
    id: str
    tool: str
    args: dict
    reason: str
    expires: float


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


def decide(session: Session, tool: str, args: dict, allowlist: dict | None = None) -> Decision:
    """Say whether this call may run now, needs a click, or is refused."""
    if not session.guard:
        return Decision(ALLOW, "Guardrails are off (test mode with fake tools)")
    risk = RISK.get(tool)
    if risk is None:
        return Decision(REFUSE, f"'{tool}' is not on the list of approved tools")
    if allowlist and tool in allowlist:
        name = str(args.get("name", "")).strip().lower()
        if name not in allowlist[tool]:
            return Decision(REFUSE, f"'{name or 'that'}' is not on the approved list for {tool}")
    if risk == READ:
        return Decision(ALLOW, "It only reads")
    if risk == DANGEROUS and session.tainted:
        return Decision(REFUSE, f"This session has read outside text ({', '.join(session.sources)}), and this action is too risky after that")
    if risk == DANGEROUS:
        return Decision(CONFIRM, "Risky actions always need a click")
    if risk == EXTERNAL:
        return Decision(CONFIRM, "This leaves your laptop, so it needs a click")
    if session.tainted:
        return Decision(CONFIRM, f"This session has read outside text ({', '.join(session.sources)})")
    return Decision(ALLOW, "Low-risk action you asked for")


def hold(session: Session, tool: str, args: dict, reason: str) -> Pending:
    """Park an action until the user clicks. The id goes to the screen and never to the model."""
    item = Pending(secrets.token_urlsafe(12), tool, copy.deepcopy(args), reason, time.time() + CONFIRM_SECONDS)
    session.pending[item.id] = item
    return item


def redeem(session: Session, pending_id: str) -> Pending | None:
    """Use a click once. Returns None when the id is unknown, already used or too old."""
    item = session.pending.pop(pending_id, None)
    return item if item and item.expires > time.time() else None
