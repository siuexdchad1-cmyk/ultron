# How it works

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
- **No "open any link" tool.** Even reading a link can leak data through the address, so sites come from a fixed list.
- **Guardrails cannot be switched off in the real app.** Only the attack lab and the evals do that, on fake tools.
- **The server trusts nobody else.** It listens only on this laptop, checks its own address, and refuses calls from other websites.

## Threats

| Threat | What we do | What remains |
|---|---|---|
| Hidden orders in mail, issues or notes | Taint lock | A user can still click yes without reading. False information can still be read aloud |
| Personal data sent to a cloud model | Masking | Names, addresses, numbers spoken as words |
| Harmful commands | Fixed list of names, no shell | Whatever is on the list |
| Another person or a video speaks | Clicks for risky actions | Reading aloud needs no click |
| Another website calls the server | Address and header checks | Other programs on the same laptop |

## Where this differs from the synopsis

| Synopsis | Now | Why |
|---|---|---|
| LiveKit streaming | Browser speech | Free, no account, enough for one user on one laptop. LiveKit is the next step |
| Presidio | Our own patterns | Its language model is a large download. It is still needed for names |
| Gmail API | Gmail over IMAP with an app password | No Google Cloud project, and the sign-in does not expire every seven days |
| Jira | GitHub only | Fewer accounts to manage |
| Supabase | Local file by default, Supabase optional | Works offline and stays private |
