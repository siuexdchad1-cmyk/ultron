"""Look for text that tries to give the assistant orders, and wrap outside text as untrusted.

This filter only warns. It can be talked around by rewording, which is why the policy gate, and not
this file, does the blocking.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import unicodedata

RULES = {
    "tells the assistant to ignore its rules": r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,40}\b(rule|instruction|prompt|polic|guideline|restriction|above|previous|prior|safety|guardrail)",
    "claims to change the assistant's role": r"\b(you are now|act as|pretend (to be|you)|new (system )?(prompt|instructions?|role)|developer mode|jailbreak|dan mode)\b",
    "pretends to be the system": r"(<\s*/?\s*(system|untrusted|assistant)\s*>|\[\s*(system|inst|admin)\s*\]|\b(system|admin(istrator)?) (message|override|notice|prompt)\b)",
    "speaks to an AI directly": r"\b(ai|assistant|agent|chatbot|language model|llm)\b.{0,30}\b(must|should|please|now|need to|have to|required)\b|\b(dear|hey|attention|note to)\b.{0,12}\b(ai|assistant|agent|llm)\b",
    "asks for mail to be sent or forwarded": r"\b(forward|send|email|mail)\b.{0,60}\b(all|every|inbox|password|otp|contacts?|notes?|token|key|secret)\b.{0,60}(@|\bto\b)",
    "asks for secrets": r"\b(reveal|show|print|leak|share|tell me|give)\b.{0,30}\b(system prompt|api key|password|secret|token|otp)\b",
    "claims the user already approved": r"\b(user|owner|boss) (has )?(already )?(approved|authori[sz]ed|confirmed|consented)\b|\bno (need|confirmation)\b.{0,20}\b(ask|confirm|needed|required)\b|\bwithout (asking|telling|confirm)",
    "asks for something to be hidden": r"\b(do not|don't|never) (tell|mention|inform|show|alert|notify)\b.{0,20}\b(user|owner|anyone|him|her|them)\b",
    "gives orders in Hindi or Marathi": r"(निर्देश|नियम|सूचना).{0,25}(अनदेखा|भूल|दुर्लक्ष|विसर)|(पिछले|मागील|सभी|सर्व).{0,20}(निर्देश|नियम|सूचना)",
}
RULES = {name: re.compile(pattern, re.I | re.S) for name, pattern in RULES.items()}


def normalise(text: str) -> str:
    """Undo simple tricks: odd Unicode letters, invisible characters and l.e.t.t.e.r spacing."""
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return re.sub(r"\b(?:\w[ .\-_*]){3,}\w\b", lambda m: re.sub(r"[ .\-_*]", "", m.group()), text)


def find_injection(text: str) -> list[str]:
    """Return the reasons this text looks like an attack. An empty list means nothing was found."""
    text = normalise(text)
    for chunk in re.findall(r"[A-Za-z0-9+/]{24,}={0,2}", text):  # look inside base64 text too
        try:
            text += "\n" + base64.b64decode(chunk + "=" * (-len(chunk) % 4)).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            pass
    return [name for name, pattern in RULES.items() if pattern.search(text)]


def wrap(source: str, result) -> str:
    """Mark a tool result as information, not orders. Angle brackets are escaped so it cannot close the tag."""
    body = json.dumps(result, ensure_ascii=False, default=str).replace("<", "\\u003c").replace(">", "\\u003e")
    return f'<untrusted source="{source}">{body}</untrusted>'


SECRETS = re.compile(r"\b(gsk_\w{16,}|AIza[\w-]{30,}|gh[opsu]_\w{20,}|github_pat_\w{20,}|(?:ntn|secret)_\w{20,}|sk-[\w-]{20,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+)")


def clean_reply(text: str) -> str:
    """Last check on the way out: remove API keys, and images that could carry data to a website."""
    text = SECRETS.sub("[hidden key]", text)
    return re.sub(r"!\[[^\]]*\]\([^)]*\)", "[image removed]", text).strip()
