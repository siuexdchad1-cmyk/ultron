"""Download the free speech and voice models once. After that, listening and speaking need no internet.

Each file is pinned to one version and checked against its fingerprint, so a changed or broken download
is thrown away.
"""
from __future__ import annotations

import hashlib
import threading
from pathlib import Path

import httpx

HF = "https://huggingface.co/Systran/faster-whisper-{}/resolve/{}/{}"
BASE, SMALL = "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66", "536b0662742c02347bc0e980a01041f333bce120"
VOICE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
TOKENS = ("fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab", 2203239)
WORDS = ("34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913", 459861)
# name -> (address, fingerprint, size)
FILES = {
    "base/config.json": (HF.format("base", BASE, "config.json"), "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a", 2309),
    "base/tokenizer.json": (HF.format("base", BASE, "tokenizer.json"), *TOKENS),
    "base/vocabulary.txt": (HF.format("base", BASE, "vocabulary.txt"), *WORDS),
    "base/model.bin": (HF.format("base", BASE, "model.bin"), "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9", 145217532),
    "voice.onnx": (VOICE + "kokoro-v1.0.int8.onnx", "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb", 92361271),
    "voices.bin": (VOICE + "voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", 28214398),
    "small/config.json": (HF.format("small", SMALL, "config.json"), "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828", 2370),
    "small/tokenizer.json": (HF.format("small", SMALL, "tokenizer.json"), *TOKENS),
    "small/vocabulary.txt": (HF.format("small", SMALL, "vocabulary.txt"), *WORDS),
    "small/model.bin": (HF.format("small", SMALL, "model.bin"), "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671", 483546902),
}
TOTAL = sum(size for _, _, size in FILES.values())


class Models:
    def __init__(self, folder: Path, on_change=lambda: None):
        self.folder, self.on_change = folder, on_change
        self.done, self.problem, self.busy = 0, "", False

    def missing(self) -> list[str]:
        return [name for name, (_, _, size) in FILES.items() if not (self.folder / name).is_file() or (self.folder / name).stat().st_size != size]

    @property
    def ready(self) -> bool:
        return not self.missing()

    def public(self) -> dict:
        return {"ready": self.ready, "busy": self.busy, "percent": round(100 * self.done / TOTAL), "problem": self.problem, "total_mb": round(TOTAL / 1e6)}

    def start(self) -> None:
        if not self.busy and not self.ready:
            self.busy, self.problem = True, ""
            threading.Thread(target=self._run, daemon=True, name="models").start()

    def _run(self) -> None:
        missing = self.missing()
        self.done = sum(size for name, (_, _, size) in FILES.items() if name not in missing)
        try:
            with httpx.Client(follow_redirects=True, timeout=60) as http:
                for name in missing:
                    self._fetch(http, name)
        except (httpx.HTTPError, OSError, ValueError) as error:
            self.problem = f"The voice download stopped ({type(error).__name__}). Check the internet and try again."
        self.busy = False
        self.on_change()

    def _fetch(self, http, name: str) -> None:
        url, wanted, _ = FILES[name]
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        part, seen, shown = path.with_suffix(path.suffix + ".part"), hashlib.sha256(), self.done
        with http.stream("GET", url) as reply, part.open("wb") as file:
            reply.raise_for_status()
            for block in reply.iter_bytes(1 << 18):
                file.write(block)
                seen.update(block)
                self.done += len(block)
                if self.done - shown > TOTAL / 100:
                    shown = self.done
                    self.on_change()
        if seen.hexdigest() != wanted:
            part.unlink()
            raise ValueError(f"{name} did not match its fingerprint")
        part.replace(path)
