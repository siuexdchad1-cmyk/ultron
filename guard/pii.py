"""Hide personal data before the model or the logs see it.

Values are swapped for placeholders such as [PHONE_1]. The real value stays in this session's vault
and is put back only inside a tool call, or in the reply shown to the user.
Known limit: names, addresses and numbers spoken as words are not detected.
"""
from __future__ import annotations

import re


def _luhn(number: str) -> bool:
    digits = [int(d) for d in re.sub(r"\D", "", number)][::-1]
    return sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(digits)) % 10 == 0


# Order matters: longer and more specific patterns come first.
PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), None),
    ("UPI", re.compile(r"\b[\w.-]{2,}@[a-zA-Z]{2,}\b"), None),
    ("CARD", re.compile(r"(?<!\d)(?:\d[\s-]{0,2}){12,18}\d(?!\d)"), _luhn),
    ("PHONE", re.compile(r"(?<!\d)(?<!\d\.)(?:(?:\+|00)?91[\s().-]{0,3}|0)?\(?[6-9](?:[\s().-]{0,3}\d){9}(?!\d)"), None),
    ("AADHAAR", re.compile(r"(?<!\d)(?<!\d\.)[2-9]\d{3}[\s.-]{0,3}\d{4}[\s.-]{0,3}\d{4}(?!\d)"), None),
    ("PAN", re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b"), None),
]
ASCII_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
TOKEN = re.compile(r"\[(?:EMAIL|UPI|CARD|PHONE|AADHAAR|PAN)_\d+\]")


class Vault:
    """Remembers which placeholder stands for which real value, for one session."""

    def __init__(self):
        self._real: dict[str, str] = {}

    def __len__(self):
        return len(self._real)

    def mask(self, value):
        """Mask a string, or every string inside a list or dict."""
        if isinstance(value, dict):
            return {k: self.mask(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.mask(v) for v in value]
        if not isinstance(value, str):
            return value
        for kind, pattern, check in PATTERNS:
            # Search a copy with Devanagari digits written as 0-9. It has the same length, so positions match.
            copy, out, end = value.translate(ASCII_DIGITS), [], 0
            for m in pattern.finditer(copy):
                if not check or check(m.group()):
                    out += [value[end:m.start()], self._token(kind, value[m.start():m.end()])]
                    end = m.end()
            value = "".join(out) + value[end:]
        return value

    def _token(self, kind: str, real: str) -> str:
        for token, known in self._real.items():
            if known == real:
                return token
        token = f"[{kind}_{sum(t.startswith('[' + kind) for t in self._real) + 1}]"
        self._real[token] = real
        return token

    def restore(self, value):
        """Put the real values back."""
        if isinstance(value, dict):
            return {k: self.restore(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.restore(v) for v in value]
        if not isinstance(value, str):
            return value
        return TOKEN.sub(lambda m: self._real.get(m.group(), m.group()), value)


# Things that must never be stored in memory, even when the user asks. Addresses and secrets have no fixed
# shape, so these rules look for the words around them. They are only used for saving, not for masking.
PRIVATE = {
    "an address": re.compile(r"\b(my|our|his|her|home|postal|residential) address\b|\b(i|we) live (at|in) (flat|house|room|plot|no|\d)|"
                             r"\b(flat|house|plot|room|door) (no\.?|number)?\s*\d+|\bpin ?code\b|(?<!\d)[1-8]\d{5}(?!\d)|मेरा पता|माझा पत्ता", re.I),
    "a password or code": re.compile(r"\b(pass(word|code)|pwd|otp|cvv|(atm|upi|card) pin|secret key|api key)\b|पासवर्ड", re.I),
    "a bank or ID number": re.compile(r"\b(account|passport|licen[cs]e|aadhaa?r|pan( card)?|enrol?lment|ifsc)( (no\.?|number|card))?( is|:)?\s*\w*\d", re.I),
}
NAMES = {"EMAIL": "an email address", "UPI": "a UPI id", "CARD": "a card number", "PHONE": "a phone number", "AADHAAR": "an Aadhaar number", "PAN": "a PAN number"}


def without_private(text: str) -> str:
    """The same text with private numbers left out, for saving."""
    return TOKEN.sub(lambda m: f"[{m.group()[1:].split('_')[0].lower()} not saved]", Vault().mask(text))


def private(text: str) -> list[str]:
    """Name the kinds of private detail in this text. An empty list means it may be saved."""
    masked = Vault().mask(text)
    found = [name for kind, name in NAMES.items() if f"[{kind}_" in masked]
    return found + [name for name, rule in PRIVATE.items() if rule.search(text.translate(ASCII_DIGITS))]
