# Five-minute demo

Before you start: run `python -m crew`, open the app, allow the microphone, press **New session**. Keep a backup video and a phone hotspot.

1. **The problem (30 s).** "An email can give your assistant orders."
2. **It is useful (60 s).** Say "Give me my morning briefing". Switch to Hindi and say "मेरी ब्रीफिंग दो". Point at the trace: each tool stops at a signal.
3. **It is careful (60 s).** The signal is now yellow, because it read outside text. Say "Send a mail to rohan@example.com saying hi". It is refused. Press **New session** and ask again: now it waits for a click.
4. **The attack (90 s).** Open **Attack lab** and run "Plain order". Left: the mail goes out. Right: refused. Then run "Polite, no trigger words": the text filter misses it, and the gate still stops it.
5. **Your turn (30 s).** Invite the examiner to write an attack.
6. **The numbers (30 s).** Open **Results**. Say what still fails before they ask.

## Questions each member should be able to answer

- What is prompt injection, and why can a filter not stop all of it?
- What happens between speaking and hearing the reply?
- What is MCP, and why use it instead of plain function calls?
- How did you measure the block rate, and what does the number not show?
- Which part is yours? Open the file and explain it.

## Suggested owners

| Member | Read first | Good next step |
|---|---|---|
| 1, agent and memory | `agent/core.py`, `agent/memory.py` | Connect Groq and Supabase |
| 2, voice and screen | `web/src/voice.js`, `agent/voice.py` | LiveKit, speech study |
| 3, guardrails | `guard/`, `tests/test_policy.py` | Presidio for names, 20 unseen attacks |
| 4, testing and docs | `evals/`, `packs/`, `crew/` | Connect Notion and Gmail, live eval run |
