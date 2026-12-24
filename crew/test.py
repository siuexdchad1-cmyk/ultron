"""Test agent: does it work? Runs the unit tests and the evals at the same time."""
import subprocess
import sys

from crew.common import ROOT


def run():
    jobs = {"Unit tests": ["-m", "pytest", "-q"], "Evaluation cases": ["-m", "evals.run"]}
    started = {name: subprocess.Popen([sys.executable, *command], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
               for name, command in jobs.items()}
    for name, job in started.items():
        lines = job.communicate()[0].strip().splitlines()
        yield job.returncode == 0, f"{name}: {lines[-1] if lines else 'no output'}"
        if name == "Evaluation cases":
            for line in lines:
                if line.startswith("| ") and "Test |" not in line:
                    yield None, line.strip("| ").replace(" | ", ": off ", 1).replace(" | ", ", on ")
    built = ROOT / "web/dist/index.html"
    yield built.exists(), "The web screen is built (web/dist)"
