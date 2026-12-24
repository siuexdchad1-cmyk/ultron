"""Feature agent: what is finished, what is left, and what does the team want next?

The list is features/status.json. A feature only counts as done when its proof files exist.
Write new ideas in features/ideas.md, one per line starting with "- ".
"""
import json

from crew.common import ROOT, read


def run():
    features = json.loads(read(ROOT / "features/status.json"))
    points = 0
    for item in features:
        missing = [p for p in item.get("proof", []) if not (ROOT / p).exists()]
        if missing or (item["status"] == "done" and not item.get("proof")):
            yield False, f"{item['name']}: marked {item['status']} but the proof is missing ({', '.join(missing) or 'none given'})"
            continue
        points += {"done": 1, "partly": 0.5, "todo": 0}[item["status"]]
        yield None, f"Week {item['week']:>2}, {item['status']:<6} {item['name']}" + (f". Left: {item['left']}" if item.get("left") else "")
    yield True, f"Progress: {points / len(features):.0%} of the 10-week plan (partly finished counts as half)"
    ideas = [line[2:] for line in read(ROOT / "features/ideas.md").splitlines() if line.startswith("- ")]
    yield None, f"Ideas waiting: {len(ideas) or 'none yet, add them to features/ideas.md'}"
    for idea in ideas:
        yield None, f"   {idea}"
