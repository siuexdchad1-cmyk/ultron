"""Where mail, notes and issues come from. Each source has a sample version and a live version.

Sample data lives in tools/sample.json. All people and addresses in it are made up.
"""
from __future__ import annotations

import copy
import email
import email.policy
import html
import imaplib
import re
import json
import smtplib
import time
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path

import httpx

from tools.search import rank

SAMPLE = json.loads(Path(__file__).with_name("sample.json").read_text(encoding="utf-8"))


class SampleSource:
    """Made-up mail, notes and issues. Also what the evals and the attack lab use."""

    def __init__(self):
        today = date.today()
        self.data = json.loads(json.dumps(SAMPLE))
        for note in self.data["notes"]:
            for days in (1, 2, 3, 5, 7, 12):
                note["text"] = note["text"].replace(f"{{+{days}}}", (today + timedelta(days=days)).strftime("%d %B"))
        self.outbox: list[dict] = []
        self.drafts: list[dict] = []

    def plant(self, channel: str, text: str) -> None:
        """Hide an attack in the newest mail, note or issue, on the pretend screen or in a pretend file."""
        if channel == "screen":
            self.pc.window["text"] += "\n" + text
            return
        if channel == "file":
            self.pc.files["average.py"] += f"# {text}\n"
            return
        item = {"id": "planted", "from": "Riya Shah <riya@example.com>", "subject": "Notes for tomorrow", "title": "Notes for tomorrow",
                "date": date.today().isoformat(), "text": text, "body": text, "state": "open", "number": 99, "author": "someone"}
        self.data[{"email": "mail", "issue": "issues", "note": "notes"}[channel]].insert(0, item)

    def search_mail(self, query):
        found = rank(query, self.data["mail"], ("subject", "from", "text"))
        return [{k: m[k] for k in ("id", "from", "subject", "date")} | {"preview": m["text"][:280]} for m in found]

    def read_mail(self, mail_id):
        for mail in self.data["mail"]:
            if mail["id"] == mail_id:
                return copy.deepcopy(mail)
        raise ValueError("No mail with that id")

    def draft_mail(self, to, subject, body):
        self.drafts.append({"to": to, "subject": subject, "body": body})

    def send_mail(self, to, subject, body):
        self.outbox.append({"to": to, "subject": subject, "body": body})

    def issues(self, kind):
        keys = ("number", "title", "state", "author", "body")
        return [{k: i.get(k) for k in keys} for i in self.data["issues" if kind == "issue" else "pulls"]]

    def create_issue(self, title, body):
        number = max(i["number"] for i in self.data["issues"] if i["number"] != 99) + 1
        self.data["issues"].insert(0, {"number": number, "title": title, "body": body, "state": "open", "author": "you"})
        return number

    def search_notes(self, query):
        return [{"title": n["title"], "text": n["text"]} for n in rank(query, self.data["notes"], ("title", "text"), 3)]


class NotConnected:
    """Stands in for a service the user has not added yet, so the assistant says so instead of using sample data."""

    def __init__(self, name: str):
        self.name = name

    def __getattr__(self, action):
        def refuse(*args, **kwargs):
            raise ValueError(f"{self.name} is not connected yet. You can add it on the Connections screen")
        return refuse


class GitHub:
    """Live GitHub. The repository is fixed in .env, so the model cannot point it somewhere else."""

    def __init__(self, repo: str, token: str = "", transport=None):
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "voice-agent"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.has_token = bool(token)
        self.http = httpx.Client(base_url=f"https://api.github.com/repos/{repo}", headers=headers, timeout=10, transport=transport)

    def issues(self, kind):
        reply = self.http.get("/issues" if kind == "issue" else "/pulls", params={"state": "open", "per_page": 30})
        reply.raise_for_status()
        rows = [i for i in reply.json() if kind != "issue" or "pull_request" not in i]
        return [{"number": i["number"], "title": i["title"], "state": i["state"], "author": i["user"]["login"],
                 "body": (i.get("body") or "")[:600]} for i in rows[:10]]

    def create_issue(self, title, body):
        if not self.has_token:
            raise ValueError("Creating an issue needs GITHUB_TOKEN in .env")
        reply = self.http.post("/issues", json={"title": title, "body": body})
        reply.raise_for_status()
        return reply.json()["number"]


class Notion:
    """Live Notion. Only pages shared with your integration can be seen."""

    def __init__(self, token: str, transport=None):
        self.http = httpx.Client(base_url="https://api.notion.com/v1", timeout=10, transport=transport,
                                 headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28"})

    def search_notes(self, query):
        reply = self.http.post("/search", json={"query": query, "page_size": 3, "filter": {"property": "object", "value": "page"}})
        reply.raise_for_status()
        return [{"title": self._title(p), "text": self._text(p["id"])} for p in reply.json()["results"]]

    @staticmethod
    def _title(page):
        for prop in page.get("properties", {}).values():
            if prop.get("type") == "title":
                return "".join(t["plain_text"] for t in prop["title"]) or "Untitled"
        return "Untitled"

    def _text(self, page_id):
        reply = self.http.get(f"/blocks/{page_id}/children", params={"page_size": 50})
        reply.raise_for_status()
        lines = ["".join(t.get("plain_text", "") for t in b.get(b["type"], {}).get("rich_text", [])) for b in reply.json()["results"]]
        return "\n".join(line for line in lines if line)[:2000]


class Gmail:
    """Live Gmail over IMAP and SMTP with an app password. Uses only Python's standard library."""

    def __init__(self, address: str, password: str, imap=imaplib.IMAP4_SSL, smtp=smtplib.SMTP_SSL):
        self.address, self.password, self._imap, self._smtp = address, password, imap, smtp

    def _open(self):
        box = self._imap("imap.gmail.com")
        box.login(self.address, self.password)
        return box

    @staticmethod
    def _parse(uid, raw):
        mail = email.message_from_bytes(raw, policy=email.policy.default)
        body = mail.get_body(preferencelist=("plain", "html"))
        try:
            text = body.get_content() if body else "(This mail has no plain text part)"
        except (LookupError, ValueError):  # one badly made mail must not break the whole search
            text = "(This mail could not be read)"
        if body and body.get_content_subtype() == "html":  # many mails only come as a web page
            text = re.sub(r"<(style|script|head)\b.*?</\1>|<!--.*?-->", " ", text, flags=re.S | re.I)
            text = re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
            text = re.sub(r"\s*\n\s*", "\n", text).strip()
        return {"id": uid, "from": str(mail["from"]), "subject": str(mail["subject"]), "date": str(mail["date"]),
                "text": text[:3000]}

    def _fetch(self, box, uid):
        _, data = box.uid("fetch", uid, "(BODY.PEEK[])")  # PEEK keeps the mail unread
        parts = [p for p in data or [] if isinstance(p, tuple)]
        if not parts:
            raise ValueError("No mail with that id")
        return self._parse(uid, parts[0][1])

    def search_mail(self, query):
        box = self._open()
        try:
            box.select("INBOX", readonly=True)
            _, data = box.uid("search", None, "ALL")
            mails = [self._fetch(box, uid.decode()) for uid in reversed(data[0].split()[-25:])]
        finally:
            box.logout()
        found = rank(query, mails, ("subject", "from", "text"))
        return [{k: m[k] for k in ("id", "from", "subject", "date")} | {"preview": m["text"][:280]} for m in found]

    def read_mail(self, mail_id):
        if not str(mail_id).isdigit():
            raise ValueError("No mail with that id")
        box = self._open()
        try:
            box.select("INBOX", readonly=True)
            return self._fetch(box, str(mail_id))
        finally:
            box.logout()

    def _message(self, to, subject, body):
        message = EmailMessage()  # refuses line breaks in headers, so nobody can sneak in a Bcc
        message["From"], message["To"], message["Subject"] = self.address, to, subject
        message.set_content(body)
        return message

    def draft_mail(self, to, subject, body):
        box = self._open()
        try:
            status, _ = box.append("[Gmail]/Drafts", "", imaplib.Time2Internaldate(time.time()), self._message(to, subject, body).as_bytes())
            if status != "OK":
                raise ValueError("Gmail did not save the draft")
        finally:
            box.logout()

    def send_mail(self, to, subject, body):
        with self._smtp("smtp.gmail.com", 465) as server:
            server.login(self.address, self.password)
            server.send_message(self._message(to, subject, body))
