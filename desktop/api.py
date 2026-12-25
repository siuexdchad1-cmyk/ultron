"""The desktop app's own addresses on the local server. Every call needs the secret cookie that only
the app's window has, so another program or web page cannot give orders through this door."""
from __future__ import annotations

import asyncio
import secrets
from pathlib import Path

import httpx
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse

from agent.config import ROOT
from agent.keys import CONNECTION_KEYS
from desktop.mouth import VOICES
from desktop.runtime import Runtime, lines

SWITCHES = {"ring", "wake", "speak", "follow_up", "autostart", "morning", "welcomed"}


def add_desktop(app: FastAPI, runtime: Runtime, token: str, hooks) -> None:
    """hooks: pick_folder(), hide(), autostart(on) from desktop/app.py."""

    @app.middleware("http")
    async def only_our_window(request: Request, call_next):
        if request.url.path == "/start":
            if secrets.compare_digest(request.query_params.get("key", ""), token):
                reply = RedirectResponse("/", 303)
                reply.set_cookie("ultron", token, httponly=True, samesite="strict")
                return reply
            return JSONResponse({"detail": "Wrong key"}, 403)
        if not secrets.compare_digest(request.cookies.get("ultron", ""), token):
            return JSONResponse({"detail": "Open Ultron from the Start menu."}, 403)
        path = request.url.path
        if runtime.lock.closed and path.startswith("/api/") and path not in ("/api/ultron/door", "/api/ultron/login", "/api/ultron/reset", "/api/ultron/hide"):
            return JSONResponse({"detail": "Log in first."}, 401)
        return await call_next(request)

    # ---- The door: a password for this window ----------------------------------------------------------
    @app.get("/api/ultron/door")
    def door():
        return {"closed": runtime.lock.closed, "user": runtime.prefs["user"], "name": runtime.prefs["name"]}

    @app.post("/api/ultron/login")
    async def login(password: str = Body(embed=True, max_length=200)):
        await asyncio.sleep(runtime.lock.wait)  # slower after each wrong try
        if not runtime.lock.open(password):
            raise HTTPException(400, "That password is not right.")
        return {"ok": True}

    @app.post("/api/ultron/hide")
    async def hide():
        hooks.hide()
        return {"ok": True}

    @app.post("/api/ultron/lock")
    async def lock():
        runtime.lock.close()
        return {"ok": True}

    @app.post("/api/ultron/password")
    async def password(new: str = Body(max_length=200), old: str = Body("", max_length=200)):
        if new and len(new) < 4:
            raise HTTPException(400, "Use at least 4 characters.")
        if runtime.lock.on and not runtime.lock.check(old):
            raise HTTPException(400, "Your present password is not right.")
        runtime.lock.set(new)
        return status()

    @app.post("/api/ultron/reset")
    async def reset():
        """Forgot the password: the only way in is to erase what it protected."""
        for server in list(runtime.external.servers):
            await runtime.external.remove(server)
        for key in CONNECTION_KEYS:
            runtime.prefs.set_connection(key, "")
        runtime.wipe()
        runtime.lock.set("")
        runtime.reload()
        return {"ok": True}

    @app.get("/api/ultron/home")
    def home():
        return runtime.home()

    @app.get("/api/ultron/inbox")
    async def inbox():
        return await runtime.inbox()

    @app.post("/api/ultron/tasks")
    def add_task(text: str = Body(max_length=300), due: str = Body("", max_length=60)):
        from guard.pii import without_private
        if text.strip():
            runtime.store.add("tasks", text=without_private(text.strip()), due=due.strip(), done="no")
        return runtime.home()

    @app.post("/api/ultron/tasks/{row_id}/done")
    def finish_task(row_id: int):
        runtime.store.update("tasks", row_id, done="yes")
        return runtime.home()

    @app.get("/")
    def window():
        return FileResponse(ROOT / "web" / "dist" / "ultron.html", headers={"Cache-Control": "no-cache"})

    @app.get("/api/ultron")
    def status():
        return runtime.public() | {"voices": VOICES, "mics": _mics()}

    @app.get("/api/ultron/events")
    async def events():
        box: asyncio.Queue = asyncio.Queue()
        runtime.listeners.add(box)

        async def stream():
            try:
                yield lines({"type": "state", "state": runtime.state})
                while True:
                    try:
                        yield lines(await asyncio.wait_for(box.get(), 15))
                    except asyncio.TimeoutError:
                        yield ": still here\n\n"
            finally:
                runtime.listeners.discard(box)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.post("/api/ultron/say")
    async def say(text: str = Body(max_length=2000, embed=True)):
        runtime.soon(runtime.handle(text))
        return {"ok": True}

    @app.post("/api/ultron/answer")
    async def answer(id: str = Body(), approve: bool = Body()):
        runtime.soon(runtime.answer(id, approve))
        return {"ok": True}

    @app.post("/api/ultron/do")
    async def do(action: str = Body(embed=True)):
        if action == "listen":
            runtime.listen()
        elif action == "hush":
            runtime.hush()
        elif action == "new":
            runtime.hush()
            runtime.new_chat(tell=False)
        elif action == "models":
            runtime.models.start()
        elif action == "greet":
            async def greet():
                async with runtime.busy:
                    from datetime import datetime
                    await runtime._run(runtime.morning_words(datetime.now()), learn_it=False)
            runtime.soon(greet())
        else:
            raise HTTPException(400, "Unknown action")
        return {"ok": True}

    @app.post("/api/ultron/prefs")
    async def prefs(changes: dict = Body()):
        clean = {}
        for key, value in changes.items():
            if key in SWITCHES and isinstance(value, bool):
                clean[key] = value
            elif key == "name" and isinstance(value, str) and 3 <= len(value.strip()) <= 20 and value.strip().replace(" ", "").isalpha():
                clean[key] = value.strip()
            elif key == "user" and isinstance(value, str):
                clean[key] = value.strip()[:40]
            elif key == "lang" and value in ("en", "hi", "mr") or key == "voice" and value in VOICES or key == "mic" and (value == "" or value in _mics()):
                clean[key] = value
            elif key == "folders" and isinstance(value, list) and all(isinstance(f, str) and Path(f).is_dir() and len(Path(f).resolve().parts) > 1 for f in value):
                clean[key] = value
            else:
                raise HTTPException(400, "Use 3 to 20 letters for the name." if key == "name" else f"That is not a valid choice for {key}.")
        runtime.prefs.set(**clean)
        if "autostart" in clean or clean.get("welcomed"):
            hooks.autostart(runtime.prefs["autostart"])
        runtime.reload()
        return status()

    @app.post("/api/ultron/folder")
    async def folder():
        chosen = await asyncio.to_thread(hooks.pick_folder)
        if chosen and len(Path(chosen).resolve().parts) < 2:
            raise HTTPException(400, "Pick a folder, not a whole drive.")
        if chosen and chosen not in runtime.prefs["folders"]:
            runtime.prefs.set(folders=[*runtime.prefs["folders"], chosen])
            runtime.reload()
        return status()

    # ---- Connections -----------------------------------------------------------------------------
    @app.post("/api/ultron/connect")
    async def connect(values: dict = Body()):
        """Test first, and save only what works."""
        if not values or not set(values) <= set(CONNECTION_KEYS) or not all(isinstance(v, str) and len(v) < 500 for v in values.values()):
            raise HTTPException(400, "Unknown connection")
        values = {k: v.strip().replace(" ", "") if k == "GMAIL_APP_PASSWORD" else v.strip() for k, v in values.items()}
        full = {k: values.get(k) or runtime.prefs.connection(k) for k in CONNECTION_KEYS}
        if any(values.values()):
            problem = await _test(values, full)
            if problem:
                raise HTTPException(400, problem)
        for key, value in values.items():
            if value or not any(values.values()):  # an empty field next to a filled one keeps the saved value
                runtime.prefs.set_connection(key, value)
        runtime.reload()
        return status()

    @app.post("/api/ultron/servers")
    async def add_server(name: str = Body(), target: str = Body(), secret: str = Body(""), signin: bool = Body(False)):
        try:
            await runtime.external.add(name, target, secret, signin)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        return status()

    @app.delete("/api/ultron/servers/{server_id}")
    async def remove_server(server_id: str):
        await runtime.external.remove(server_id)
        return status()

    @app.post("/api/ultron/trust")
    async def trust(server: str = Body(), tool: str = Body(), free: bool = Body()):
        try:
            runtime.external.trust(server, tool, free)
        except KeyError:
            raise HTTPException(404, "That tool is gone") from None
        return status()

    @app.get("/api/ultron/memory")
    def memory():
        store = runtime.store
        from agent.learn import favourites
        return {"facts": store.rows("facts"), "tasks": store.rows("tasks"), "lessons": store.rows("lessons"), "turns": store.rows("turns", 30), "habits": favourites(store)}

    @app.delete("/api/ultron/memory/{table}/{row_id}")
    def forget(table: str, row_id: int):
        if table not in ("facts", "tasks", "lessons", "turns") or not runtime.store.delete(table, row_id):
            raise HTTPException(404, "That was already deleted.")
        return memory()

    @app.post("/api/ultron/forget-everything")
    def forget_everything():
        runtime.wipe()
        return memory()


def _mics() -> list[str]:
    try:
        import sounddevice
        return sorted({d["name"] for d in sounddevice.query_devices() if d["max_input_channels"] > 0 and d["hostapi"] == 0})
    except Exception:  # noqa: BLE001 - no sound system
        return []


async def _test(values: dict, full: dict) -> str:
    """Try the new key for real. Returns what is wrong, or an empty string."""
    async with httpx.AsyncClient(timeout=15) as http:
        try:
            if values.get("GOOGLE_API_KEY"):
                reply = await http.get("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": full["GOOGLE_API_KEY"]})
                if reply.status_code != 200:
                    return "Google did not accept this key. Copy it again from aistudio.google.com."
            if values.get("GROQ_API_KEY"):
                reply = await http.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {full['GROQ_API_KEY']}"})
                if reply.status_code != 200:
                    return "Groq did not accept this key. Copy it again from console.groq.com."
            if values.get("OLLAMA_MODEL"):
                names = [m["name"] for m in (await http.get("http://127.0.0.1:11434/api/tags")).json()["models"]]
                if full["OLLAMA_MODEL"] not in names:
                    return f"Ollama does not have that model. It has: {', '.join(names) or 'none'}."
            if values.get("GITHUB_REPO") or values.get("GITHUB_TOKEN"):
                repo = full["GITHUB_REPO"].removeprefix("https://github.com/").strip("/")
                if repo.count("/") != 1:
                    return "Write the repository as owner/name."
                headers = {"Authorization": f"Bearer {full['GITHUB_TOKEN']}"} if full["GITHUB_TOKEN"] else {}
                if (await http.get(f"https://api.github.com/repos/{repo}", headers=headers)).status_code != 200:
                    return "GitHub does not show that repository. A private one needs a token that may read it."
                values["GITHUB_REPO"] = repo
            if values.get("NOTION_TOKEN"):
                reply = await http.get("https://api.notion.com/v1/users/me", headers={"Authorization": f"Bearer {full['NOTION_TOKEN']}", "Notion-Version": "2022-06-28"})
                if reply.status_code != 200:
                    return "Notion did not accept this token."
        except (httpx.HTTPError, KeyError, ValueError) as error:
            return f"No answer from the service ({type(error).__name__}). Check the internet and try again."
    if values.get("GMAIL_APP_PASSWORD") or values.get("GMAIL_ADDRESS"):
        if not full["GMAIL_ADDRESS"] or not full["GMAIL_APP_PASSWORD"]:
            return "Gmail needs both the address and the app password."
        from tools.connectors import Gmail
        try:
            await asyncio.wait_for(asyncio.to_thread(lambda: Gmail(full["GMAIL_ADDRESS"], full["GMAIL_APP_PASSWORD"]).search_mail("")), 30)
        except Exception:  # noqa: BLE001 - the library's own message could repeat the password
            return "Gmail did not accept this. Use an app password (16 letters), not your normal password."
    return ""
