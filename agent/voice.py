"""Optional cloud speech-to-text. The browser's own free speech recognition is the default, so this is
only used when the user picks it on screen and a key is set. Sarvam is tried first, then Groq Whisper."""
from __future__ import annotations

import httpx


class VoiceError(Exception):
    pass


def engines(settings) -> list[str]:
    return [name for name, key in (("sarvam", "SARVAM_API_KEY"), ("groq whisper", "GROQ_API_KEY")) if settings.get(key)]


async def transcribe(settings, audio: bytes, mime: str, lang: str, transport=None) -> dict:
    """Return {"text", "engine"}. Raises VoiceError when every engine failed."""
    problems = []
    file = {"file": ("speech." + ("mp4" if "mp4" in mime else "ogg" if "ogg" in mime else "webm"), audio, mime.split(";")[0])}
    async with httpx.AsyncClient(timeout=20, transport=transport) as http:
        for engine in engines(settings):
            try:
                if engine == "sarvam":
                    reply = await http.post("https://api.sarvam.ai/speech-to-text", files=file,
                                            headers={"api-subscription-key": settings.get("SARVAM_API_KEY")},
                                            data={"model": settings.get("SARVAM_STT_MODEL", "saarika:v2.5"), "language_code": f"{lang}-IN"})
                    key = "transcript"
                else:
                    reply = await http.post("https://api.groq.com/openai/v1/audio/transcriptions", files=file,
                                            headers={"Authorization": f"Bearer {settings.get('GROQ_API_KEY')}"},
                                            data={"model": settings.get("GROQ_STT_MODEL", "whisper-large-v3-turbo"), "language": lang})
                    key = "text"
                reply.raise_for_status()
                return {"text": reply.json()[key].strip(), "engine": engine}
            except (httpx.HTTPError, ValueError, KeyError) as error:
                code = getattr(getattr(error, "response", None), "status_code", type(error).__name__)
                problems.append(f"{engine}: {code}")
    raise VoiceError("; ".join(problems) or "no speech key is set")
