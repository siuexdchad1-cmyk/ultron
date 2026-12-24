"""Shared by the four project agents."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def files(*patterns: str) -> list[Path]:
    """Project files that git would publish, matching any pattern."""
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.splitlines()
    return [ROOT / f for f in listed if any(Path(f).match(p) for p in patterns) and not f.startswith("web/dist/") and (ROOT / f).is_file()]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def show(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()
