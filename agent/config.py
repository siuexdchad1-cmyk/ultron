"""Settings from .env. Everything is optional: with no keys the app runs offline on sample data."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def desktop_folder() -> Path:
    """Where the installed app keeps this user's memory, settings and log."""
    return Path(os.environ.get("ULTRON_HOME") or Path(os.environ.get("APPDATA", Path.home())) / "Ultron")


@dataclass
class Settings:
    env: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(ROOT / ".env")
        return cls(dict(os.environ))

    def get(self, name: str, default: str = "") -> str:
        return (self.env.get(name) or default).strip()

    @property
    def device_real(self) -> bool:
        return self.get("DEVICE_MODE", "simulate").lower() == "real"

    def modes(self) -> dict:
        """Which parts are live and which use sample data. Shown on screen so nothing is passed off as real."""
        return {
            "github": "live" if self.get("GITHUB_REPO") else "sample",
            "notion": "live" if self.get("NOTION_TOKEN") else "sample",
            "gmail": "live" if self.get("GMAIL_ADDRESS") and self.get("GMAIL_APP_PASSWORD") else "sample",
            "memory": "supabase" if self.get("SUPABASE_URL") and self.get("SUPABASE_API_KEY") else "this laptop",
            "device": "real" if self.device_real else "simulate",
        }
