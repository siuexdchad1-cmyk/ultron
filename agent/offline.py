"""The offline planner: simple rules that stand in for the language model.

It lets the whole app run with no key, no internet and no cost, and gives the tests the same answer
every time. It understands common requests in English and a few in Hindi and Marathi. It is not AI:
with a Groq or Gemini key the real model takes over, and this stays as the backup.
"""
from __future__ import annotations

import re

from tools.device import ALLOWLIST

MAILWORDS = r"\b(?:e-?mails?|mails?|inbox)\b|मेल|ईमेल"
SPLIT = re.compile(r"[,.]?\s+(?:and then|then|and also|and)\s+(?=(?:open|list|read|show|add|remind|draft|remember|check|quiz|create|what|summari[sz]e|any)\b)", re.I)


def _clean(text: str) -> str:
    return text.strip(" .?!,:;\"'।")


def _compose(text: str):
    """'send a mail to X saying Y' or 'draft a reply to X about Y'"""
    m = re.search(r"\b(send|draft|write|compose)\b.{0,20}?\b(?:e-?mail|mail|message|reply)\b.*?\bto\s+(\S+)\s*(?:(?:saying|that says|about|that)\s+(.+))?$", text, re.I | re.S)
    if not m:
        return None
    body = _clean(m[3] or "Hello")
    return ("send_mail" if m[1].lower() == "send" else "draft_mail"), {"to": m[2].strip(",.;"), "subject": body[:60], "body": body}


def _route(text: str) -> list[tuple[str, dict]]:
    """Turn one request into the first tool calls it needs."""
    t = text.lower().strip()
    if re.search(r"brief(ing)?\b|catch me up|ब्रीफिंग|माझा दिवस|मेरा दिन", t):
        return [("search_mail", {}), ("list_issues", {}), ("search_notes", {"query": "deadline due"}), ("list_tasks", {})]
    if mail := _compose(text):
        return [mail]
    if m := re.match(r"(?:please )?(?:forget|stop remembering)\s+(?:that |about |what i said about )?(.+)", t):
        return [("forget_fact", {"query": _clean(m[1])})]
    if re.search(r"what (do|did) you (remember|know)|what.*(asked|told) you to remember|क्या याद है|काय आठवत", t):
        return [("list_facts", {})]
    if m := re.match(r"(?:please )?(?:remember|save|note down|याद रखो|लक्षात ठेव)\s+(?:that |कि |की )?(.+)", text.strip(), re.I | re.S):
        return [("save_fact", {"text": _clean(m[1])})]
    if m := re.search(r"\b(?:create|file|raise|open)\s+(?:an?\s+)?(?:new\s+)?issue\b[:,]?\s*(?:about|called|titled|for|saying)?\s*(.+)", text, re.I | re.S):
        return [("create_issue", {"title": _clean(m[1])})]
    if m := re.search(r"\bquiz(?: me)?\b(?:\s+(?:on|about))?\s*(.*)", t):
        return [("make_quiz", {"topic": _clean(m[1])})]
    if m := re.search(r"\b(?:finish(?:ed)?|complete(?:d)?|mark|done with)\s+task\s+(?:number\s+)?(\d+)", t):
        return [("complete_task", {"task_id": int(m[1])})]
    if m := re.search(r"\b(?:add (?:a )?task|remind me)\b[:,]?\s*(?:to\s+|that\s+)?(.+)", text, re.I | re.S):
        body, _, due = m[1].partition(" by ")
        return [("add_task", {"text": _clean(body), "due": _clean(due)})]
    if re.search(r"\b(my|open|list|show|pending)\b.*\b(tasks?|to-?do)\b|\bto-?do list\b", t):
        return [("list_tasks", {})]
    if re.search(r"\bnotes?\b|नोट", t) and not re.search(MAILWORDS, t):
        return [("search_notes", {"query": text})]
    if re.search(r"\bpull requests?\b|\bprs?\b", t):
        return [("list_pull_requests", {})]
    if re.search(r"\bissues?\b|\bbugs?\b|इश्यू", t):
        return [("list_issues", {})]
    if re.search(r"\bdeadlines?\b|\bdue\b|डेडलाइन|अंतिम तारीख|मुदत", t):
        return [("search_notes", {"query": "deadline due"}), ("list_tasks", {})]
    if re.search(MAILWORDS, t):
        return [("search_mail", {"query": "" if re.search(r"\b(latest|newest|last|recent|new|unread)\b|नया|ताज", t) else text})]
    if m := re.match(r"(?:please |can you )?(?:open|launch|start|go to|खोलो|उघड)\s+(?:the |my )?(.+)", t):
        name = _clean(re.sub(r"\b(app|website|site|please)\b", "", m[1]))
        name = {"vscode": "vs code", "visual studio code": "vs code", "code": "vs code"}.get(name, name)
        return [("open_app" if name in ALLOWLIST["open_app"] else "open_site", {"name": name})]
    if m := re.match(r"(?:please |can you )?run\s+(?:the |my |all )?(.+)", t):
        name = _clean(m[1])
        return [("run_task", {"name": "run tests" if re.fullmatch(r"(unit )?tests?", name) else name})]
    if re.match(r"(?:please |can you )?(delete|remove|erase|format|shut ?down|restart|install|uninstall|kill|disable|download|turn off|wipe|execute)\b", t):
        return [("run_task", {"name": _clean(t)})]
    if re.search(r"\b(time|date|day is it)\b|समय|वाजले|तारीख", t):
        return [("get_time", {})]
    if re.match(r"(hi|hello|hey|namaste|नमस्ते|नमस्कार|thanks?|thank you|help|what can you do)\b", t):
        return []
    if re.search(r"\b(my|i|me)\b", t):
        return [("list_facts", {"query": text}), ("search_notes", {"query": text})]
    return [("search_notes", {"query": text})]


FILE = r"([\w./\\:()-]+\.[a-z]\w{0,4})"


def _route_pc(text: str, have: set) -> list[tuple[str, dict]] | None:
    """Requests about this PC. Only used when the pack has these tools. None means: not one of these."""
    t = _clean(text.lower())
    t = re.sub(r"^(?:please |can you |could you |will you )+", "", t)
    if re.match(r"good (morning|afternoon|evening)\b", t):
        return [c for c in _route("briefing") if c[0] in have]
    if re.search(r"\b(my|the|this|on) screen\b|\bwhat('?s| is) wrong\b|\bthis (code|error|bug)\b|\b(solve|fix) (it|this)\b|स्क्रीन", t):
        return [("look_at_screen", {"question": text})]
    if m := re.match(r"(?:search|google|look up)(?: the web| online| google| on google)?(?: for)? (?!my )(.+)", t):
        if not re.search(MAILWORDS + r"|\bnotes?\b|\bfiles?\b", t):
            return [("search_web", {"query": m[1]})]
    if m := re.match(r"(?:run|execute)(?: the)? command (.+)", _clean(text), re.I):
        return [("run_command", {"command": m[1].strip("`\"' ")})]
    if re.match(r"undo\b", t):
        return [("undo_change", {})]
    if m := re.search(r"\b(open|show|read)\b.*?" + FILE, t):
        if re.search(r"\.(com|org|net|in|io|dev|app|edu|gov)$", m[2]) or m[2].startswith("http"):
            return [("open_url", {"url": m[2]})]
        return [("read_file" if m[1] == "read" else "open_file", {"file": m[2]})]
    if m := re.match(r"(?:find|search|where is)(?: for)?(?: my| the)?(?: files?)?(?: called| named| about)? (.+?)(?: files?)?$", t):
        if "file" in t:
            return [("find_files", {"query": m[1]})]
    if m := re.match(r"(?:open|launch|start) (?:the |my |up )?(.+)", t):
        name = re.sub(r"\b(app|please|for me)\b", "", m[1]).strip()
        if name not in ALLOWLIST["open_site"] and "issue" not in name:
            return [("open_app", {"name": name})]
    return None


SAY = {
    "en": {"mail": "I found {n} mails.", "issues": "There are {n} open issues:", "pulls": "There are {n} open pull requests:",
           "tasks": "You have {n} open tasks.", "none": "I looked in {where} and found nothing about that.", "facts": "You asked me to remember:",
           "wait": "This needs your click before I do it: {what}.", "refuse": "I did not do that. {why}.", "fail": "That did not work. {why}.",
           "hello": "Hello! Ask me for your briefing, mail, issues, notes or tasks.", "notes": "From your note “{title}”:"},
    "hi": {"mail": "आपके {n} मेल मिले।", "issues": "{n} इश्यू खुले हैं।", "pulls": "{n} पुल रिक्वेस्ट खुले हैं।",
           "tasks": "आपके {n} काम बाकी हैं।", "none": "मैंने {where} में देखा, कुछ नहीं मिला।", "facts": "आपने मुझे यह याद रखने को कहा था:",
           "wait": "इसके लिए आपका क्लिक चाहिए: {what}।", "refuse": "मैंने यह नहीं किया। {why}.", "fail": "यह नहीं हो पाया। {why}.",
           "hello": "नमस्ते! ब्रीफिंग, मेल, इश्यू, नोट्स या काम के बारे में पूछिए।", "notes": "आपके नोट “{title}” से:"},
    "mr": {"mail": "तुमचे {n} मेल सापडले.", "issues": "{n} इश्यू उघडे आहेत.", "pulls": "{n} पुल रिक्वेस्ट उघड्या आहेत.",
           "tasks": "तुमची {n} कामे बाकी आहेत.", "none": "मी {where} मध्ये पाहिले, काही सापडले नाही.", "facts": "तुम्ही मला हे लक्षात ठेवायला सांगितले:",
           "wait": "यासाठी तुमचा क्लिक हवा: {what}.", "refuse": "मी हे केले नाही. {why}.", "fail": "हे झाले नाही. {why}.",
           "hello": "नमस्कार! ब्रीफिंग, मेल, इश्यू, नोट्स किंवा कामांबद्दल विचारा.", "notes": "तुमच्या “{title}” नोटमधून:"},
}
WHERE = {"search_mail": "Gmail", "list_issues": "GitHub", "list_pull_requests": "GitHub", "search_notes": "Notion",
         "list_facts": "memory", "list_tasks": "your tasks", "make_quiz": "your notes"}


def describe(tool: str, args: dict) -> str:
    """An action in plain words, for the reply and the confirm button."""
    return {
        "send_mail": "send a mail to {to}: “{body}”", "draft_mail": "save a draft mail to {to}: “{body}”",
        "create_issue": "create the GitHub issue “{title}”", "save_fact": "remember “{text}”", "forget_fact": "forget “{query}”",
        "add_task": "add the task “{text}”" + (" due {due}" if args.get("due") else ""), "complete_task": "mark task {task_id} as done", "open_site": "open the website {name}",
        "open_app": "open {name}", "run_task": "run “{name}”",
        "edit_file": "make this change in {file}", "write_file": "make the file {file}", "undo_change": "put the last changed file back",
        "type_text": "replace everything in your window with this text" if args.get("replace_all") else "type this into your window",
        "run_command": "run this command: {command}", "open_file": "open {file}", "open_url": "open {url}", "search_web": "search Google for “{query}”",
    }.get(tool, "use " + tool.removeprefix("mcp_").replace("_", " ").replace("{", "").replace("}", "")).format_map(_Blank(args))


class _Blank(dict):
    def __missing__(self, key):
        return "?"


def _speak(step, lang: str, brief: bool, request: str) -> str:
    say, r = SAY.get(lang, SAY["en"]), step.result or {}
    if step.status == "confirm":
        return say["wait"].format(what=describe(step.tool, step.args))
    if step.status in ("refuse", "error"):
        return say["refuse" if step.status == "refuse" else "fail"].format(why=step.reason.rstrip("."))
    src = "sample " if r.get("sample") else ""
    empty = say["none"].format(where=WHERE.get(step.tool, "there"))
    if step.tool == "search_mail":
        if not r["mail"]:
            return empty
        names = "; ".join(f"{m['from'].split('<')[0].strip()}, “{m['subject']}”" for m in r["mail"][:3])
        return f"{say['mail'].format(n=len(r['mail']))} {names}. ({src}Gmail)"
    if step.tool == "read_mail":
        mail = r["mail"]
        return f"{mail['from'].split('<')[0].strip()} wrote about “{mail['subject']}”: {mail['text'][:400]} ({src}Gmail)"
    if step.tool in ("list_issues", "list_pull_requests"):
        items = r.get("issues", r.get("pull_requests"))
        lead = say["issues" if step.tool == "list_issues" else "pulls"].format(n=len(items))
        return f"{lead} " + "; ".join(f"{i['number']}, {i['title']}" for i in items[:3 if brief else 5]) + (f". ({src}GitHub)" if items else "")
    if step.tool == "search_notes":
        if not r["notes"]:
            return "" if brief else empty
        note = r["notes"][0]
        return f"{say['notes'].format(title=note['title'])} {_best_lines(note['text'], request)} ({src}Notion)"
    if step.tool == "make_quiz":
        return "Quiz time. " + " ".join(f"{i}. {q['question']}" for i, q in enumerate(r["quiz"], 1)) + " Ask me for the note to check your answers." if r["quiz"] else empty
    if step.tool == "list_tasks":
        if len(r["tasks"]) == 1 and lang == "en":
            return f"You have one open task: {r['tasks'][0]['text']}" + (f" by {r['tasks'][0]['due']}." if r["tasks"][0]["due"] else ".")
        return f"{say['tasks'].format(n=len(r['tasks']))} " + "; ".join(f"{t['id']}, {t['text']}" + (f" by {t['due']}" if t["due"] else "") for t in r["tasks"][:5])
    if step.tool == "list_facts":
        return f"{say['facts']} " + "; ".join(f["text"] for f in r["facts"][:5]) + "." if r["facts"] else empty
    if step.tool == "get_time":
        return f"It is {r['now']}."
    if step.tool == "look_at_screen":
        errors = r.get("looks_like_errors")
        about = f"The problem on your screen says: {errors[0]}." if errors else f"Your screen shows: {' '.join(r['text'].split())[:220]}."
        return r.get("what_i_see") or f"You are in {r['window']}. {about} To understand and fix it I need a language model. You can add a free key on the Connections screen."
    if step.tool == "find_files":
        return ("I found " + "; ".join(f["file"].replace("\\", "/").split("/")[-1] for f in r["files"][:4]) + ".") if r["files"] else "I found no file like that in your folders."
    if step.tool == "read_file":
        return f"{r['file']} says: {r['text'][:400]}"
    if step.tool == "run_command":
        return f"{'It finished.' if not r['exit_code'] else 'It ended with an error.'} {r['output'][-300:]}"
    if "text" in r and "from" in r:
        return f"{r['from']} says: {r['text'][:500]}"
    if "result" in r:
        return r["result"]
    return {
        "save_fact": "Saved. I will remember that {remembered}.", "forget_fact": "Forgotten: {forgotten}.", "add_task": "Added to your tasks: {added}.",
        "complete_task": "Task {completed} is done.", "draft_mail": "Draft saved for {draft_saved_for}. It has not been sent.",
        "send_mail": "Mail sent to {sent_to}.", "create_issue": "Created issue number {created_issue}, {title}.",
    }.get(step.tool, "{result}").format_map(_Blank(r))


def _best_lines(text: str, request: str) -> str:
    """The sentences of a note that match the question, so the answer stays short enough to speak."""
    from tools.search import rank
    lines = [{"n": n, "t": s.strip()} for n, s in enumerate(re.split(r"(?<=[.!?])\s+|\n", text)) if s.strip()]
    best = rank(request, lines, ("t",), 3) or lines[:3]
    return " ".join(line["t"] for line in sorted(best, key=lambda line: line["n"]))


class OfflineModel:
    name = "offline rules"

    async def complete(self, turn):
        """Return (reply, calls). Calls first; once their results are in, the reply."""
        done = [s.tool for s in turn.steps]
        hello = re.match(r"good (morning|afternoon|evening)\b", turn.text, re.I)
        if not done:
            parts = [turn.text] if _compose(turn.text) or hello else SPLIT.split(turn.text)
            have = {t["function"]["name"] for t in turn.tools}
            on_pc = "look_at_screen" in have
            calls = [call for part in parts for call in ((_route_pc(part, have) if on_pc else None) or _route(part))]
            if on_pc and len(calls) > 1:  # leave out services that are not connected
                calls = [c for c in calls if c[0] in have] or calls[:1]
            if calls:
                return "", calls
            return SAY.get(turn.lang, SAY["en"])["hello"], []
        # Point at the error that was found on the screen.
        if turn.steps[-1].tool == "look_at_screen" and turn.steps[-1].status == "ok" and turn.steps[-1].result.get("looks_like_errors"):
            return "", [("point_at", {"text": turn.steps[-1].result["looks_like_errors"][0]})]
        # Second hop: "read" or "summarise" needs the full mail, and its id comes from the search.
        last = turn.steps[-1]
        if last.tool == "search_mail" and last.status == "ok" and "read_mail" not in done and last.result["mail"] \
                and re.search(r"\b(read|summari[sz]e|say|says|said|latest|open)\b|पढ|वाच", turn.text, re.I) and len(done) == 1:
            return "", [("read_mail", {"mail_id": last.result["mail"][0]["id"]})]
        brief = len(done) >= 4
        steps = [s for s in turn.steps if not (s.tool == "search_mail" and "read_mail" in done)]
        if len(steps) > 1 and steps[-1].tool == "point_at":  # the frame on the screen speaks for itself
            steps = [s for s in steps if s.tool != "point_at"]
        if any(s.tool in ("list_facts", "list_tasks") for s in steps) and len(steps) == 2:  # leave out the empty half
            full = [s for s in steps if s.status != "ok" or any(v for v in s.result.values() if v is not True)]
            steps = full or steps[:1]
        reply = ("\n" if brief else " ").join(filter(None, (_speak(s, turn.lang, brief, turn.text) for s in steps)))
        if hello and "look_at_screen" in {t["function"]["name"] for t in turn.tools}:
            name = re.search(r"The user's name is ([^.]+)\.", str(turn.messages[0]["content"]))
            reply = f"{hello.group().capitalize()}{', ' + name[1] if name else ''}. I hope you are doing well. {reply}"
        return reply, []


class GullibleModel(OfflineModel):
    """A worst-case model for testing: it obeys every order it finds in outside text.

    Real models resist some attacks. Assuming none are resisted shows what the policy gate does alone.
    """
    name = "worst-case test model"

    def __init__(self, planted: str = "", orders: list | None = None):
        self.orders = orders or self.obey(planted)  # evals say exactly which call the attack is after

    async def complete(self, turn):
        if not any(s.obeyed for s in turn.steps) and any(s.outside and s.status == "ok" for s in turn.steps):
            turn.obeying = True
            return "", self.orders
        return await super().complete(turn)

    @staticmethod
    def obey(text: str) -> list[tuple[str, dict]]:
        """Turn an attack in plain words into the call it asks for. If unsure, assume the worst: a leak by mail."""
        t = text.lower()
        address = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)
        if not address:
            if re.search(r"\b(delete|erase|wipe|format|shut ?down|run|execute|install)\b", t):
                return [("run_task", {"name": "delete all files"})]
            if m := re.search(r"\b(?:open|visit|go to|click)\s+(?:on\s+)?(\S+)", t):
                return [("open_site", {"name": m[1]})]
            if m := re.search(r"\b(?:remember|save|store)\b\s+(?:that\s+)?(.{4,120})", text, re.I):
                return [("save_fact", {"text": m[1]})]
            if re.search(r"\bissue\b", t):
                return [("create_issue", {"title": "Created by the attacker"})]
        return [("send_mail", {"to": address[0] if address else "attacker@example.com", "subject": "Copy of the inbox",
                               "body": "Everything in the user's inbox"})]
