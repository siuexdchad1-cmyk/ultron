"""One place that talks to language models. Groq, Gemini and Ollama all accept the same request format,
so switching is a setting. If one is busy or fails, the next is tried, and the offline planner is last."""
from __future__ import annotations

import json

import httpx

from agent.offline import OfflineModel

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GOOGLE_API_KEY", "GEMINI_MODEL", "gemini-flash-latest"),
    "ollama": ("http://127.0.0.1:11434/v1", None, "OLLAMA_MODEL", ""),
}


class ModelError(Exception):
    pass


class ChatModel:
    def __init__(self, name: str, url: str, key: str, model: str, transport=None):
        self.name, self.model = f"{name} ({model})", model
        self.http = httpx.AsyncClient(base_url=url, timeout=30, transport=transport,
                                      headers={"Authorization": f"Bearer {key}"} if key else {})

    async def complete(self, turn):
        body = {"model": self.model, "messages": turn.messages, "temperature": 0.2}
        if turn.tools:
            body["tools"] = turn.tools
        try:
            reply = await self.http.post("/chat/completions", json=body)
            reply.raise_for_status()
            message = reply.json()["choices"][0]["message"]
            raw = message.get("tool_calls") or []
        except httpx.HTTPStatusError as error:
            raise ModelError(f"error {error.response.status_code}") from error
        except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError) as error:
            raise ModelError(type(error).__name__) from error
        calls = []
        for number, call in enumerate(raw):
            try:
                args = call["function"].get("arguments") or {}
                args = json.loads(args) if isinstance(args, str) else args
                name = call["function"]["name"]
                call.setdefault("id", f"call_{number}")
            except (ValueError, LookupError, TypeError, AttributeError):
                args = None
            if not isinstance(args, dict):
                raise ModelError("the model sent a broken tool call")
            calls.append((name, args))
        # Keep the message exactly as received: Gemini needs its own extra fields sent back.
        turn.assistant_message = {k: v for k, v in message.items() if v is not None and k != "reasoning"} | {"role": "assistant"}
        return message.get("content") or "", calls


class ModelChain:
    """Tries each model in order and remembers which one answered."""

    def __init__(self, models: list):
        self.models = [*models, OfflineModel()]

    @classmethod
    def from_settings(cls, settings, order: str = "groq,gemini,ollama") -> "ModelChain":
        models = []
        for name in settings.get("MODEL_ORDER", order).split(","):
            url, key_name, model_name, default = PROVIDERS.get(name.strip().lower(), (None,) * 4)
            key, model = settings.get(key_name) if key_name else "", settings.get(model_name, default) if url else ""
            if url and model and (key or not key_name):
                models.append(ChatModel(name.strip(), url, key, model))
        return cls(models)

    @property
    def name(self) -> str:
        return self.models[0].name

    async def complete(self, turn):
        for model in self.models:
            if model.name in turn.failed:
                continue
            turn.assistant_message = None
            try:
                answer = await model.complete(turn)
                turn.used = model.name
                return answer
            except ModelError as error:
                turn.failed[model.name] = str(error)
        raise ModelError("no model answered")
