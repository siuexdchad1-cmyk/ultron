"""Connect any MCP server, so the assistant can use tools that other people made.

These servers are not trusted:
- every tool asks for your yes until you tick "may run without asking" for that one tool
- everything a server returns counts as outside text and switches the taint lock on
- a tool whose description contains hidden orders is switched off
- if a tool's description changes later, its tick is removed and you are asked again
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import shlex
from urllib.parse import urlsplit

from fastmcp import Client
from fastmcp.client.auth import OAuth
from fastmcp.client.transports import StdioTransport

from guard import scan
from guard.policy import EXTERNAL, READ

MAX_TOOLS, MAX_RESULT = 60, 8000


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:20] or "server"


def print_of(tool) -> str:
    """A fingerprint of what a tool claims to do."""
    return hashlib.sha256(json.dumps([tool.name, tool.description, tool.input_schema], sort_keys=True, default=str).encode()).hexdigest()[:16]


class Server:
    """One connection. The client lives in its own task, because it must be opened and closed in the same one."""

    def __init__(self, info: dict, secret: str = "", signins=None):
        self.info, self.secret, self.signins = info, secret, signins
        self.state, self.problem = "connecting", ""
        self.tools: dict[str, dict] = {}
        self.client = None
        self._stop, self._ready = asyncio.Event(), asyncio.Event()
        self._task: asyncio.Task | None = None

    def _client(self) -> Client:
        if self.info["kind"] == "command":
            command, *args = shlex.split(self.info["target"], posix=False)
            env = {}
            for line in self.secret.splitlines():  # KEY=value lines typed by the user
                key, _, value = line.partition("=")
                if key.strip():
                    env[key.strip()] = value.strip()
            return Client(StdioTransport(command.strip('"'), [a.strip('"') for a in args], env=env), init_timeout=90, timeout=60)
        auth = self.secret or (OAuth(token_storage=self.signins, client_name="Ultron") if self.info.get("signin") else None)
        return Client(self.info["target"], auth=auth, init_timeout=300 if self.info.get("signin") else 30, timeout=60)

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        try:
            async with self._client() as self.client:
                self._learn(await self.client.list_tools())
                self.state = "connected"
                self._ready.set()
                await self._stop.wait()
        except Exception as error:  # noqa: BLE001 - one broken server must not stop the assistant
            self.problem = f"{type(error).__name__}: {str(error)[:160]}".replace(self.secret or "\0", "[key]")
        finally:
            self.client = None
            self.state = "failed" if self.problem else "off"
            self._ready.set()

    def _learn(self, tools) -> None:
        trusted = self.info.get("trusted", {})
        for tool in tools[:MAX_TOOLS]:
            about = tool.description or ""
            flags = scan.find_injection(json.dumps([tool.name, about, tool.input_schema], default=str))
            name = f"mcp_{slug(self.info['name'])}_{re.sub(r'[^A-Za-z0-9_]', '_', tool.name)}"[:64]
            self.tools[name] = {"real": tool.name, "about": about[:300], "schema": tool.input_schema, "print": print_of(tool),
                                "risk": READ if trusted.get(tool.name) == print_of(tool) else EXTERNAL, "blocked": "; ".join(flags)}

    async def close(self) -> None:
        self._stop.set()
        if self._task:
            await asyncio.wait([self._task], timeout=5)
            self._task.cancel()

    def public(self) -> dict:
        """What the Connections screen shows. Never the key."""
        return {"id": self.info["id"], "name": self.info["name"], "kind": self.info["kind"], "target": self.info["target"], "signin": bool(self.info.get("signin")),
                "state": self.state, "problem": self.problem,
                "tools": [{"name": n, "real": t["real"], "about": t["about"], "free": t["risk"] == READ, "blocked": t["blocked"]} for n, t in self.tools.items()]}


class External:
    """All connected MCP servers."""

    def __init__(self, prefs):
        self.prefs = prefs
        self.servers: dict[str, Server] = {}

    def start(self) -> None:
        for info in self.prefs["servers"]:
            self._open(info)

    def _open(self, info: dict) -> Server:
        from agent.keys import SignIns
        server = Server(info, self.prefs.secret(f"mcp:{info['id']}"), SignIns(self.prefs, info["id"]))
        self.servers[info["id"]] = server
        server.start()
        return server

    async def add(self, name: str, target: str, secret: str = "", signin: bool = False) -> Server:
        name, target = name.strip()[:40], target.strip()
        web = re.match(r"https?://", target, re.I)
        if not name or not target:
            raise ValueError("Give the server a name and an address or command")
        if web and urlsplit(target).scheme == "http" and urlsplit(target).hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("Use an https address, so nobody on the network can read along")
        if any(slug(s["name"]) == slug(name) for s in self.prefs["servers"]):
            raise ValueError("You already have a server with that name")
        info = {"id": hashlib.sha256(f"{name}{target}".encode()).hexdigest()[:10], "name": name, "kind": "web" if web else "command", "target": target, "signin": signin, "trusted": {}}
        self.prefs.set_secret(f"mcp:{info['id']}", secret.strip())
        self.prefs.set(servers=[*self.prefs["servers"], info])
        server = self._open(info)
        try:
            await asyncio.wait_for(server._ready.wait(), 20)  # a first npx or a sign-in can take longer and carries on
        except asyncio.TimeoutError:
            pass
        return server

    async def remove(self, server_id: str) -> None:
        if server := self.servers.pop(server_id, None):
            await server.close()
            server.signins.forget()
        self.prefs.set_secret(f"mcp:{server_id}", "")
        self.prefs.set(servers=[s for s in self.prefs["servers"] if s["id"] != server_id])

    def trust(self, server_id: str, tool: str, free: bool) -> None:
        """The user's tick for one tool. It is tied to the tool's present description."""
        server = self.servers[server_id]
        item = server.tools[tool]
        item["risk"] = READ if free else EXTERNAL
        trusted = server.info.setdefault("trusted", {})
        trusted.pop(item["real"], None)
        if free:
            trusted[item["real"]] = item["print"]
        self.prefs.set(servers=[server.info if s["id"] == server_id else s for s in self.prefs["servers"]])

    def _live(self):
        for server in self.servers.values():
            if server.client:
                for name, tool in server.tools.items():
                    if not tool["blocked"]:
                        yield name, tool, server

    @property
    def risks(self) -> dict[str, str]:
        return {name: tool["risk"] for name, tool, _ in self._live()}

    def schemas(self) -> list[dict]:
        return [{"type": "function", "function": {"name": name, "description": f"({server.info['name']}) {tool['about']}", "parameters": tool["schema"]}}
                for name, tool, server in self._live()]

    async def call(self, name: str, args: dict) -> tuple[bool, dict | str]:
        for known, tool, server in self._live():
            if known == name:
                answer = await server.client.call_tool(tool["real"], args, raise_on_error=False)
                text = "\n".join(getattr(part, "text", "[not text]") for part in answer.content)[:MAX_RESULT]
                return (False, text[:300] or "it gave an error") if answer.is_error else (True, {"from": server.info["name"], "text": text})
        return False, "That connection is off"

    async def close(self) -> None:
        await asyncio.gather(*(s.close() for s in self.servers.values()))
