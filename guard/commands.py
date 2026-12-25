"""Sort a typed command into: safe (only looks), ask (needs your yes) or never (refused outright).

The list of refused commands is a seat belt, not the lock: a clever command could avoid it. The lock is
that everything outside the very short safe list is shown to the user in full and waits for their yes.
"""
from __future__ import annotations

import re

SAFE, ASK, NEVER = "safe", "ask", "never"

# Commands that only show information. They must match completely, so nothing can be added after them.
ONLY_LOOKS = re.compile(
    r"(?:dir|ls|get-childitem|whoami|hostname|ipconfig|systeminfo|tasklist|get-process|get-date|date|get-volume|"
    r"(?:python|node|npm|git|java|gcc|pip) --version|pip list|get-computerinfo)", re.I)

BLOCKED = {
    "erases a disk": r"\b(format(\.com)?\s+[a-z]:|format-volume|clear-disk|diskpart|initialize-disk|cipher\s+/w)",
    "deletes whole folders without a way back": r"\b(rd|rmdir)\b.*?/s|\bdel\b.*?/[sq]|\b(remove-item|rm|ri|del|erase|rd|rmdir)\b.*?-(r\b|rf\b|fr\b|rec)",
    "breaks the way Windows starts": r"\b(bcdedit|bootrec|vssadmin|wbadmin|reagentc)\b",
    "turns off protection": r"\b(set-mppreference|add-mppreference|netsh\s+(adv)?firewall|set-netfirewall\w*|set-executionpolicy|uninstall-windowsfeature)\b|\bsc(\.exe)?\s+(stop|delete|config)\b",
    "changes the registry or accounts": r"\breg(\.exe)?\s+(add|delete|import)\b|\bhk(lm|cu):|\bnet1?(\.exe)?\s+(user|localgroup)\b|\bnew-localuser\b",
    "hides what it does": r"(^|\s)-e(nc|ncodedcommand|c)?\s+[a-z0-9+/=]{12,}|frombase64string|\bcertutil\b.*(-decode|-urlcache)",
    "runs a program straight from the internet": r"\b(iex|invoke-expression)\b|\bmshta\b|\bregsvr32\b|\b(bitsadmin|rundll32)\b|(curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b.*\|\s*(sh|bash|cmd|powershell|pwsh|python)",
    "reads saved passwords or keys": r"\b(cmdkey|vaultcmd)\b|\bid_(rsa|ed25519)\b|login data|(^|[\s\\/\"'])\.env\b|\bsam\b.*\bsystem32\b",
    "starts something with full administrator power": r"-verb\s+['\"]?runas|\brunas\b|\bsudo\b|\bgsudo\b|\bpsexec\b",
}
BLOCKED = {why: re.compile(rule, re.I | re.S) for why, rule in BLOCKED.items()}


def classify(command: str) -> tuple[str, str]:
    """Return (level, reason)."""
    command = command.strip()
    plain = command.replace("`", "").replace("^", "")  # both are used to break up words so filters miss them
    if not plain or len(command) > 1000 or any(ord(c) < 32 and c not in "\n\t" for c in command):
        return NEVER, "that is not a command I can show you clearly"
    for why, rule in BLOCKED.items():
        if rule.search(plain):
            return NEVER, f"it {why}"
    if ONLY_LOOKS.fullmatch(command):
        return SAFE, "it only shows information"
    return ASK, "it can change things on this PC"
