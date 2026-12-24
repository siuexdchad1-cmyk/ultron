"""Small keyword search (BM25) used to find the right notes, mail and facts. No key or download needed."""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("a an the of to in on for is are was my me i you it and or about what which who how do does did have has any "
           "with from at by this that please show find tell give read note notes mail email latest".split())


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9\u0900-\u097F]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in found if w not in STOP]


def rank(query: str, docs: list[dict], fields: tuple[str, ...], limit: int = 5) -> list[dict]:
    """Best matches first. An empty query returns the first documents unchanged."""
    asked = set(words(query))
    if not asked:
        return docs[:limit]
    bags = [Counter(words(" ".join(str(d.get(f, "")) for f in fields))) for d in docs]
    average = sum(sum(b.values()) for b in bags) / max(len(bags), 1) or 1
    scored = []
    for doc, bag in zip(docs, bags):
        score = 0.0
        for word in asked & set(bag):
            seen = sum(word in b for b in bags)
            rarity = math.log(1 + (len(bags) - seen + 0.5) / (seen + 0.5))
            score += rarity * bag[word] * 2.2 / (bag[word] + 1.2 * (0.25 + 0.75 * sum(bag.values()) / average))
        if score > 0:
            scored.append((score, doc))
    return [doc for _, doc in sorted(scored, key=lambda pair: -pair[0])[:limit]]
