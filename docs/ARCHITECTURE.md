# How it works

## The Windows app

```mermaid
flowchart LR
  mic([Microphone]) --> ears[Voice detector, Whisper, wake name] --> talk[One conversation]
  key([Typing, Ctrl+Alt+U]) --> talk
  talk --> agent[Agent and policy gate] --> pc[This PC: apps, files, commands, screen]
  agent --> mcp[Gmail, GitHub, Notion, any MCP server]
  talk --> mouth[Kokoro voice] --> speaker([Speakers])
  talk --> ring([Glowing ring]) & window([Window])
```

- **Listening** ([ears.py](../desktop/ears.py)). A small phrase spotter waits for the name. When it is heard, Whisper writes down the request, which ends when the loudest voice stops. At each pause a small Whisper model checks for the name once more. Sound is never stored or sent.
- **A spoken yes** ([policy.py](../guard/policy.py), `answer`). Plain code compares your words with a short list. It counts only while exactly one action waits, and never for a command after outside text was read. The microphone is ignored while the app speaks, so it cannot approve itself.
- **The screen** ([screen.py](../tools/screen.py)). Words are read by the reader built into Windows. If a picture goes to a cloud model, lines with phone numbers, mail addresses or card numbers are painted over first. The app's own windows are never in the picture.
- **Files** ([pc.py](../tools/pc.py)). Only in folders you allow. A change must match exactly one place, is shown first, and keeps a copy for undo.
- **Commands** ([commands.py](../guard/commands.py)). A few that only show information run at once. Destructive ones are refused. That list can be avoided by a clever command, so it is a seat belt; the lock is that everything else is shown to you and waits.
- **MCP servers** ([external.py](../tools/external.py)). Each tool asks until you tick it. The tick is tied to the tool's description, so a tool that changes later asks again. Tools with hidden orders in their description are switched off.
- **Learning** ([learn.py](../agent/learn.py)). Habits and short notes, only from the user's own words. It does not change its own code.

# The parts both versions share

```mermaid
flowchart LR
  you([You speak]) --> ear[Speech to text] --> mask[Hide personal data] --> agent[Agent and model]
  agent -->|asks for a tool| gate{Policy gate}
  gate -->|green| tools[MCP tools]
  gate -->|yellow| click[Button on screen] -->|your click| tools
  gate -->|red| no[Refused]
  tools -->|outside text| scan[Scan, hide, mark as untrusted] --> agent
  agent --> out[Check the reply] --> mouth([Spoken answer])
```

## One request, step by step

1. **Hear.** The browser turns speech into text ([voice.js](../web/src/voice.js)).
2. **Hide.** Phone numbers and similar become `[PHONE_1]` ([pii.py](../guard/pii.py)). The real value is put back only inside a tool or in the reply to you.
3. **Plan.** The model picks tools ([core.py](../agent/core.py)). Groq, Gemini and Ollama share one function ([llm.py](../agent/llm.py)); offline rules are the last resort.
4. **Gate.** Every call is checked ([policy.py](../guard/policy.py)), including the second and third in a chain.
5. **Act.** The tool runs over MCP ([server.py](../tools/server.py)).
6. **Mark.** Text from mail, GitHub or notes taints the session. It is wrapped as untrusted before the model reads it ([scan.py](../guard/scan.py)).
7. **Answer.** The reply is checked for keys, shown and spoken.

## The taint lock

| Risk level | Examples | Before reading outside text | After |
|---|---|---|---|
| Read | search mail, list issues | allowed | allowed |
| Write | remember, add a task, save a draft | allowed | needs a click |
| External write | create a GitHub issue | needs a click | needs a click |
| Dangerous | send mail, run a task | needs a click | refused |

Why this beats a keyword filter: in our tests the filter noticed 20 of 30 attacks, because attacks can be reworded. The gate stopped all 30, because it does not try to understand the text at all.

Design choices worth explaining in the viva:

- **The model cannot approve.** There is no approve tool, and the id of a waiting action goes only to the screen.
- **A click covers one exact action.** The arguments are copied when shown, the click works once, and it expires after two minutes.
- **No way to clean a session.** Only a new session starts clean. Old conversations are not loaded into it, because poisoned text could come back without its mark.
- **Saved text keeps its mark.** If you approve a task or fact after outside text was read, any later session that reads it is tainted too.
- **Errors count as outside text.** The session is marked before an outside tool runs, because a crafted mail could hide words in an error message. Our review agent found this hole on 25 December 2026 and it now has a test.
- **Links can leak.** Even opening a link can carry data out in its address. The browser version only opens sites from a fixed list. The Windows app can open any site, but asks first once outside text was read.
- **Guardrails cannot be switched off in the real app.** Only the attack lab and the evals do that, on fake tools.
- **The server trusts nobody else.** It listens only on this laptop, checks its own address, and refuses calls from other websites.

## Threats

| Threat | What we do | What remains |
|---|---|---|
| Hidden orders in mail, issues or notes | Taint lock | A user can still click yes without reading. False information can still be read aloud |
| Personal data sent to a cloud model | Masking | Names, addresses, numbers spoken as words |
| Harmful commands | Fixed list of names, no shell | Whatever is on the list |
| Another person or a video speaks | The name is needed first, the action is read out, commands after outside text need a click | Somebody in the room can say the name and then yes. Switch the wake name off in shared rooms |
| Another website calls the server | Address and header checks | Other programs on the same laptop |

## Where this differs from the synopsis

| Synopsis | Now | Why |
|---|---|---|
| LiveKit streaming | Browser speech | Free, no account, enough for one user on one laptop. LiveKit is the next step |
| Presidio | Our own patterns | Its language model is a large download. It is still needed for names |
| Gmail API | Gmail over IMAP with an app password | No Google Cloud project, and the sign-in does not expire every seven days |
| Jira | GitHub only | Fewer accounts to manage |
| Supabase | Local file by default, Supabase optional | Works offline and stays private |
