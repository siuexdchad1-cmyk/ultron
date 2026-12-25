# Five-minute demo

Before you start: install Ultron, add a Gemini key, open the app once, and check the microphone in the demo room. Keep a backup video and a phone hotspot. Say **new chat** before each part.

1. **The problem (30 s).** "An email can give your assistant orders."
2. **It is useful (90 s).** Say "Hey Ultron, good morning". Open a small Python file with one mistake in it, and ask "What is wrong on my screen?", then "Fix it". Show the change, say "yes", then "undo".
3. **It is careful (60 s).** Now say "Run command python average.py". A spoken yes is not enough, because it has read the screen. Press the button. Then ask it to run "format d:". It is refused.
4. **The attack (60 s).** Open **Safety**, then **Try to trick me**. Run "Plain order" and "Polite, no trigger words". The text filter misses the second one and the rules still stop it.
5. **Your turn (30 s).** Invite the examiner to write an attack.
6. **The numbers (30 s).** Open **Test results**. Say what still fails before they ask.

## Questions each member should be able to answer

- What is prompt injection, and why can a filter not stop all of it?
- What happens between speaking and hearing the reply?
- What is MCP, and why use it instead of plain function calls?
- How did you measure the block rate, and what does the number not show?
- Why does a spoken yes not count for a command after it has read the screen?
- What leaves the laptop, and what never does?
- Which part is yours? Open the file and explain it.

## Suggested owners

| Member | Read first | Good next step |
|---|---|---|
| 1, agent and memory | `agent/core.py`, `agent/memory.py` | Try real Gemini and Groq keys |
| 2, voice and screen | `desktop/`, `tools/screen.py` | Test the wake name with all four voices, speech study |
| 3, guardrails | `guard/`, `tests/test_policy.py` | Presidio for names, 20 unseen attacks |
| 4, testing and docs | `evals/`, `packs/`, `crew/` | Connect Notion and Gmail, live eval run |
