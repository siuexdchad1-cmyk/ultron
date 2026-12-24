---
name: add-tool
description: How to add a new tool (ability) to the voice agent safely. Use when adding or changing anything in tools/.
---
# Add a tool

1. **Risk first.** Add the tool to `RISK` in `guard/policy.py`: `READ` only looks, `WRITE` changes something on this laptop, `EXTERNAL` leaves the laptop, `DANGEROUS` could do harm. If its result can contain text written by someone else, add it to `OUTSIDE` too. When unsure, pick the stricter one.
2. **The function.** Add it inside `build_server` in `tools/server.py`. The docstring is what the model reads, so keep it short and exact. Return a dictionary. Raise `ValueError` with a clear message when it fails; never return made-up data.
3. **Data source.** Put web calls in `tools/connectors.py` with a `transport` argument for tests, and give `SampleSource` the same function. Never let the model choose a web address: a read-only "open any link" tool can leak data through the address itself.
4. **Skill packs.** List the tool in `packs/*.json`.
5. **Offline rules.** Add a pattern to `_route` and a sentence to `_speak` in `agent/offline.py`, and a line to `describe` if it needs a click.
6. **Proof.** Add a test and at least one line in `evals/cases.jsonl`. Then run `python -m crew all`.
