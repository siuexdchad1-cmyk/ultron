# Voice-Enabled Agentic AI Assistant

A diploma capstone project: a voice assistant that can read and act on your tools (GitHub, Gmail, Notion), while making sure it cannot be tricked into acting by the data it reads.

**Website:** added after deployment (see the repository's website link).

## What the project does

- Listens to a spoken question and answers it out loud.
- Uses tools (GitHub, Gmail, Notion) to get things done.
- Has a policy gate so text inside an issue or email cannot trigger an action on its own.
- Keeps a memory of facts that survives a restart and can be deleted.
- Shows a web screen where risky actions wait for a click.

## Planned stack

- Python 3.11, FastMCP (tool servers), python-dotenv, pytest
- LiveKit Agents (voice), Sarvam AI (speech), Groq and Google Gemini (language models)
- Supabase (memory), React with Vite (web screen), Vercel (hosting)
- GitHub Actions (automatic tests on every push)

## Project status

This is an early-stage build. The current state:

- [x] Project repository and folder structure
- [x] Test harness and eval runner set up
- [ ] Text agent and GitHub tool
- [ ] Policy gate and taint lock
- [ ] Voice pipeline
- [ ] Gmail and Notion tools
- [ ] Memory
- [ ] Web screen
- [ ] PII masking and device actions
- [ ] Final test run, report and demo

## Folders

| Folder | What goes in it |
|---|---|
| agent/ | agent core, memory, voice pipeline |
| tools/ | tool servers: GitHub, Gmail, Notion, device |
| guard/ | policy gate, result scanner, PII masking |
| evals/ | test cases and runner |
| web/ | web screen: trace and confirm button |
| docs/ | synopsis, step-by-step guide, plan, weekly prompts |

## Team

- Swara Kini
- Siddhi Patil
- Aayush Pathare
- Arya Tare

## Licence and credits

Based in part on ideas from [friday-tony-stark-demo](https://github.com/SAGAR-TAMANG/friday-tony-stark-demo) (MIT).
