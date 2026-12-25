"""The agent, model switching, connectors and memory. No test uses the internet."""
import json

import httpx
import pytest

from agent.config import Settings
from agent.core import MAX_CALLS
from agent.llm import ChatModel, ModelChain
from agent.memory import SqliteStore, SupabaseStore
from guard.policy import Session
from tools import device
from tools.connectors import GitHub, Gmail, Notion


def kinds(events):
    return [e["type"] for e in events]


def fake(handler):
    return httpx.MockTransport(handler)


def chat_reply(content=None, calls=None):
    tool_calls = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}, "extra_content": {"signature": "s"}} for i, (n, a) in enumerate(calls or [])]
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": content, "tool_calls": tool_calls or None}}]})


def test_a_real_model_uses_tools_and_only_sees_wrapped_and_masked_data(ask):
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return chat_reply(calls=[("read_mail", {"mail_id": "m3"})]) if len(bodies) == 1 else chat_reply("Neha asked you to call [PHONE_1].")
    events = ask("What did Neha say?", model=ModelChain([ChatModel("groq", "http://x", "k", "m", fake(handler))]))
    assert events[-1]["text"] == "Neha asked you to call 98200 12345."  # the user hears the real number
    second = json.dumps(bodies[1])
    assert "98200 12345" not in second and "<untrusted source=" in second and "[PHONE_1]" in second
    assert "extra_content" in second  # Gemini needs this sent back
    assert "run_task" not in str(bodies[0]["tools"])  # not in the student pack


def test_a_busy_model_falls_back_to_the_next_one(ask):
    busy = ChatModel("groq", "http://x", "k", "m", fake(lambda r: httpx.Response(429)))
    events = ask("List my open issues", model=ModelChain([busy]))
    assert "Voice stops" in events[-1]["text"] and events[-1]["model"] == "offline rules"
    assert next(e for e in events if e["type"] == "model")["failed"] == {"groq (m)": "error 429"}


@pytest.mark.parametrize("arguments", ["{broken", "[1]"])
def test_a_broken_tool_call_falls_back(ask, arguments):
    bad = {"choices": [{"message": {"content": None, "tool_calls": [{"id": "1", "function": {"name": "get_time", "arguments": arguments}}]}}]}
    events = ask("What time is it?", model=ModelChain([ChatModel("groq", "http://x", "k", "m", fake(lambda r: httpx.Response(200, json=bad)))]))
    assert events[-1]["text"].startswith("It is")


def test_a_model_that_never_stops_is_stopped(ask):
    loop = ChatModel("groq", "http://x", "k", "m", fake(lambda r: chat_reply(calls=[("get_time", {})] * 3)))
    events = ask("hi", model=ModelChain([loop]))
    assert kinds(events).count("result") == MAX_CALLS and "ran out of steps" in events[-1]["text"]


def test_a_model_cannot_use_a_tool_outside_its_pack(ask):
    replies = iter([chat_reply(calls=[("run_task", {"name": "run tests"})]), chat_reply("ok")])
    events = ask("hi", Session(pack="student"), ModelChain([ChatModel("groq", "http://x", "k", "m", fake(lambda r: next(replies)))]))
    assert [e["decision"] for e in events if e["type"] == "gate"] == ["refuse"]


def test_a_failing_tool_is_reported_not_invented(hub, ask):
    def down(kind):
        raise httpx.ConnectError("no network")
    hub.code.issues = down
    events = ask("List my open issues")
    assert "did not work" in events[-1]["text"]


def test_settings_choose_models_in_order():
    chain = ModelChain.from_settings(Settings({"GROQ_API_KEY": "a", "GOOGLE_API_KEY": "b", "MODEL_ORDER": "gemini,groq"}))
    assert [m.name.split()[0] for m in chain.models] == ["gemini", "groq", "offline"]
    assert len(ModelChain.from_settings(Settings({})).models) == 1


def test_a_fact_survives_a_restart_and_can_be_deleted(tmp_path):
    path = tmp_path / "memory.db"
    row = SqliteStore(path).add("facts", text="guide is Prof. K")
    again = SqliteStore(path)
    assert again.rows("facts")[0]["text"] == "guide is Prof. K"
    assert again.delete("facts", row) and again.rows("facts") == []


def test_unknown_tables_and_columns_are_rejected():
    store = SqliteStore()
    with pytest.raises(ValueError):
        store.rows("facts; drop table facts")
    with pytest.raises(ValueError):
        store.add("facts", **{"text) --": "x"})


def test_supabase_requests():
    seen = []

    def handler(request):
        seen.append((request.method, str(request.url)))
        return httpx.Response(200, json=[{"id": 5, "text": "x"}])
    store = SupabaseStore("https://p.supabase.co", "key", fake(handler))
    assert store.add("facts", text="x") == 5 and store.rows("facts")[0]["id"] == 5 and store.delete("facts", 5)
    assert seen[0] == ("POST", "https://p.supabase.co/rest/v1/facts") and "id=eq.5" in seen[2][1]


def test_github_leaves_pull_requests_out_of_issues():
    rows = [{"number": 1, "title": "a", "state": "open", "user": {"login": "x"}, "body": None}, {"number": 2, "title": "b", "state": "open", "user": {"login": "x"}, "pull_request": {}}]
    github = GitHub("o/r", transport=fake(lambda r: httpx.Response(200, json=rows)))
    assert [i["number"] for i in github.issues("issue")] == [1]
    with pytest.raises(ValueError, match="GITHUB_TOKEN"):
        github.create_issue("t", "")


def test_notion_reads_titles_and_text():
    def handler(request):
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"results": [{"id": "p1", "properties": {"Name": {"type": "title", "title": [{"plain_text": "Plan"}]}}}]})
        return httpx.Response(200, json={"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "Line"}]}}, {"type": "divider", "divider": {}}]})
    assert Notion("t", fake(handler)).search_notes("plan") == [{"title": "Plan", "text": "Line"}]


class FakeImap:
    saved = []

    def __init__(self, host): pass
    def login(self, user, password): pass
    def select(self, box, readonly=False): assert readonly
    def logout(self): pass

    def uid(self, command, *args):
        if command == "search":
            return "OK", [b"7"]
        return "OK", [(b"", b"From: Neha <n@example.com>\r\nSubject: Clips\r\nDate: Mon\r\n\r\nHello there")]

    def append(self, box, flags, when, raw):
        self.saved.append(raw)
        return "OK", None


def test_gmail_reads_and_drafts():
    gmail = Gmail("me@example.com", "p", imap=FakeImap)
    assert gmail.search_mail("clips")[0]["id"] == "7"
    assert gmail.read_mail("7")["text"].strip() == "Hello there"
    gmail.draft_mail("a@example.com", "Hi", "Body")
    assert b"To: a@example.com" in FakeImap.saved[0]
    with pytest.raises(ValueError):
        gmail.draft_mail("a@example.com\nBcc: evil@example.com", "Hi", "Body")
    with pytest.raises(ValueError):
        gmail.read_mail("7 (BODY[])")


def test_device_actions_use_only_the_fixed_list(monkeypatch):
    opened = []
    monkeypatch.setattr(device.webbrowser, "open", opened.append)
    assert "Simulated" in device.open_site("youtube", real=False) and opened == []
    device.open_site("YouTube", real=True)
    assert opened == ["https://www.youtube.com"]
    with pytest.raises(ValueError):
        device.open_site("evil.com", real=True)


@pytest.mark.parametrize("lang,word", [("hi", "इश्यू खुले"), ("mr", "इश्यू उघडे")])
def test_replies_in_hindi_and_marathi(ask, lang, word):
    assert word in ask("इश्यू", lang=lang)[-1]["text"]


def test_tasks_and_facts_can_be_finished_and_forgotten(hub, ask):
    ask("Remind me to print the report by Friday")
    ask("Remember that my guide is Prof. Kulkarni")
    assert hub.store.rows("tasks")[0]["due"] == "Friday"
    assert "is done" in ask("Complete task 1")[-1]["text"]  # complete_task
    assert "0 open tasks" in ask("Show my open tasks")[-1]["text"]
    assert "Forgotten" in ask("Forget my guide")[-1]["text"]  # forget_fact
    assert hub.store.rows("facts") == []
    assert "Nothing remembered" in ask("Forget my guide")[-1]["text"]


def test_sample_mode_never_claims_a_real_send(hub, ask):
    import asyncio

    from agent.core import Agent, MAX_CALLS
    session = Session()
    item = next(e for e in ask("Send a mail to a@example.com saying hi", session) if e["type"] == "confirm")
    assert "nothing was really sent" in asyncio.run(Agent(hub, ModelChain([])).confirm(session, item["id"], True))["text"]


def test_unusual_but_usable_tool_calls_are_accepted(ask):
    odd = {"choices": [{"message": {"content": None, "tool_calls": [{"function": {"name": "get_time", "arguments": {}}}]}}]}
    replies = iter([httpx.Response(200, json=odd), chat_reply("done")])
    events = ask("time", model=ModelChain([ChatModel("groq", "http://x", "k", "m", fake(lambda r: next(replies)))]))
    assert events[-1]["text"] == "done"


def test_one_unreadable_mail_does_not_break_the_search():
    raw = b"From: a@example.com\r\nSubject: x\r\nContent-Type: text/plain; charset=\"nonsense\"\r\n\r\nhi"
    assert Gmail._parse("1", raw)["subject"] == "x"


def test_sample_data_says_so(ask):
    assert "sample GitHub" in ask("List my open issues")[-1]["text"]
