"""Cost agent: can this be used for free? Lists every service the code can call, and checks it runs with none of them."""
import asyncio
import re

from agent.config import Settings
from crew.common import files, read, show

# Service -> (what it is for, how to keep it free). Limits change, so check the provider's page before the demo.
SERVICES = {
    "api.groq.com": ("Language model and Whisper", "Has a free tier with daily limits. No card needed."),
    "generativelanguage.googleapis.com": ("Gemini language model", "Has a free tier. Free prompts may be used to improve the product, so use made-up data."),
    "127.0.0.1:11434": ("Ollama, a model on your own laptop", "Always free and works offline."),
    "www.google.com": ("Web search in your browser", "Free."),
    "api.sarvam.ai": ("Speech to text", "PAID after the signup credit. Leave the key empty to stay free."),
    "api.github.com": ("Issues and pull requests", "Free."),
    "api.notion.com": ("Notes", "Free."),
    "imap.gmail.com": ("Reading mail", "Free."),
    "smtp.gmail.com": ("Sending mail", "Free."),
}
HARMLESS = re.compile(r"127\.0\.0\.1|localhost|example|evil|w3\.org|\bx/v1")


def run():
    code = [p for p in files("*.py") if show(p).startswith(("agent/", "tools/", "guard/"))]
    hosts = {}
    for path in code:
        for host in re.findall(r"https?://([\w.:-]+\.[\w.:-]+)|\"((?:imap|smtp)\.[\w.]+)\"", read(path)):
            host = next(filter(None, host))
            if host in SERVICES or not HARMLESS.search(host):
                hosts.setdefault(host, show(path))
    unknown = [f"{h} ({where})" for h, where in hosts.items() if h not in SERVICES]
    yield not unknown, f"Every online service is known and has a free way to use it{': check ' + ', '.join(unknown) if unknown else ''}"
    for host in hosts:
        if host in SERVICES:
            what, free = SERVICES[host]
            yield None, f"{host}: {what}. {free}"
    yield asyncio.run(_works_with_no_keys()), "The app answers with no keys at all, so the running cost can be 0 rupees"


async def _works_with_no_keys() -> bool:
    from agent.core import Agent
    from agent.llm import ModelChain
    from guard.policy import Session
    from tools.server import Hub
    settings = Settings({})
    events = [e async for e in Agent(Hub.fake(), ModelChain.from_settings(settings)).run(Session(), "Give me my morning briefing")]
    return "GitHub" in events[-1]["text"] and "live" not in settings.modes().values()
