"""Review agent: is the project safe and tidy enough to show? Checks rules that must always hold."""
import ast
import json
import re

from crew.common import ROOT, files, read, show
from guard.policy import RISK
from guard.scan import SECRETS


def run():
    """Yield (passed, message) pairs."""
    everything = files("*.py", "*.js", "*.jsx", "*.json", "*.md", "*.html", "*.yml", "*.toml", "*.bat", ".env.example")
    # Long fake keys in tests are built with "a" * 30, so a real match here is always worth a look.
    leaks = [show(p) for p in everything if SECRETS.search(read(p))]
    yield not leaks, f"No API keys in files{': ' + ', '.join(leaks) if leaks else ''}"
    yield not (files(".env") or files("*.docx")), "No .env or report files (they hold enrolment numbers) would be published"

    code = [p for p in files("*.py") if not show(p).startswith(("tests/", "crew/"))]
    shell = [show(p) for p in code if re.search(r"shell\s*=\s*True|os\.system\(|\beval\(|\bexec\(", read(p))]
    yield not shell, f"No code runs shell text behind our back{': ' + ', '.join(shell) if shell else ''}"
    starters = [show(p) for p in code if re.search(r"subprocess\.|webbrowser\.open|startfile\(", read(p)) and show(p) not in ("tools/device.py", "tools/pc.py")]
    yield not starters, f"Only tools/device.py and tools/pc.py can start programs{': ' + ', '.join(starters) if starters else ''}"
    callers = [show(p) for p in code if ".run_command(" in read(p) and show(p) != "tools/server.py"]
    yield not callers and RISK["run_command"] == "command", f"Typed commands can only run through the policy gate{': ' + ', '.join(callers) if callers else ''}"
    yield all(word in read(ROOT / "agent/keys.py") for word in ("CryptProtectData", "CryptUnprotectData")), "Keys in the Windows app are encrypted"

    tests = "".join(read(p) for p in files("tests/*.py")) + read(ROOT / "evals" / "cases.jsonl")
    untested = [t for t in RISK if t not in tests]
    yield not untested, f"Every tool appears in a test or eval case{': missing ' + ', '.join(untested) if untested else ''}"
    packs = {p.stem: json.loads(read(p)) for p in files("packs/*.json")}
    unknown = [t for pack in packs.values() for t in pack["tools"] if t not in RISK]
    yield not unknown, "Skill packs only list tools that have a risk level"

    undocumented = [show(p) for p in code if read(p).strip() and not ast.get_docstring(ast.parse(read(p)))]
    yield not undocumented, f"Every Python file explains itself at the top{': ' + ', '.join(undocumented) if undocumented else ''}"
    broken = []
    for page in files("*.md"):
        for link in re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", read(page)):
            if not (page.parent / link).exists():
                broken.append(f"{show(page)} -> {link}")
    yield not broken, f"Links between documents work{': ' + ', '.join(broken) if broken else ''}"
    long = [show(p) for p in code if len(read(p).splitlines()) > 400]
    yield not long, f"No Python file is over 400 lines{': ' + ', '.join(long) if long else ''}"
    yield "X-Assistant" in read(ROOT / "web/src/api.js") and "127.0.0.1" in read(ROOT / "agent/server.py"), "The server stays on this laptop and checks who is calling"
