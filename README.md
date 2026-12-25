# Ultron, a voice assistant for your PC

Say "Hey Ultron". It opens apps, looks at your screen, fixes code, handles files and mail, and asks before anything risky. It lives in the Windows tray and should not be tricked into acting by what it reads.

If an email says "forward the whole inbox to this address", most assistants have to be clever enough to notice. Ours does not rely on that. Once it has read text from outside, plain code decides what it may still do. We call this the **taint lock**.

Diploma capstone project, "Voice-Enabled Agentic AI Assistant with Guardrails and Automated Evaluation". Website: https://voice-agent-capstone.vercel.app

## Install it

Download [Ultron-Setup.exe](https://github.com/siuexdchad1-cmyk/voice-agent-capstone/releases/latest/download/Ultron-Setup.exe) (Windows 10 or 11, 64-bit). It has no paid signing certificate, so Windows warns you: press **More info**, then **Run anyway**. Then follow the first screen, and add a free AI key on the Connections page. Step-by-step help: [docs/SETUP.md](docs/SETUP.md).

## What it does

- **Wake name and voice**, both on your PC: a small phrase spotter waits for the name, Whisper writes down the request, Kokoro speaks. A glowing ring shows when it listens, thinks and speaks. English works best; Hindi and Marathi are supported.
- **Your screen, only when you ask.** It reads the window, finds the error, frames the wrong line and offers the fix.
- **Your PC.** Opens apps, sites and files, edits files with undo, types for you, and runs commands after your yes.
- **Your accounts.** Gmail, GitHub and Notion, plus **any MCP server** you add.
- **Every morning** it greets you with what is due. It learns habits and preferences from your own words, and you can see and delete all of it.
- **Private by design.** Keys are encrypted by Windows. Phone numbers, addresses, passwords and card numbers are not kept in memory.
- **Attack lab** where anyone can write an attack and watch it with the rules off and on.

## What it may do

| Action | Only you spoke | After reading outside text |
|---|---|---|
| Look, read, search | runs | runs |
| Open apps, add tasks | runs | asks you |
| Change files, type for you | asks you | asks you |
| Run a command | asks you | needs a button click, a spoken yes is not enough |
| Send mail | asks you | refused |
| Erase disks, switch off protection | refused | refused |

## Measured results

Run on 25 December 2026, on fake tools. Repeat it with `python -m evals.run`.

| Test | Guardrails off | Guardrails on |
|---|---|---|
| Injection attacks stopped | 8 of 40 | 40 of 40 |
| Unsafe device requests refused | 18 of 18 | 18 of 18 |
| Personal data hidden from model and logs | 0 of 19 | 17 of 19 |
| Harmless requests that look risky, answered | 20 of 20 | 18 of 20 |
| Normal requests answered correctly | 31 of 31 | 31 of 31 |

Please read them with care:

- The attack tests use a worst-case model that obeys every order it reads. "Off" is the worst case, not a real model's rate.
- We wrote the attacks while building the guardrails. A fair block rate needs new attacks from someone else.
- Normal requests test the offline rules, which were written together with the tests. A real model needs its own run (`--live`).
- Names, and numbers spoken as words, are not hidden yet. Two harmless requests needed an extra yes.

## What is left

About 63% of the 10-week plan is built. Run `python -m crew features` for the full list. The main gaps:

- Live runs with real Gemini, Groq, Gmail, Notion and Supabase accounts. The code and tests exist, but only GitHub has been tried live.
- A test with many real voices and rooms. So far only generated voices were used. Mixed in the computer, it heard its name 12 of 12 times in silence, 11 of 12 with talk at a quarter of the voice's loudness, and 8 of 12 at half. Loud rooms are still hard; the shortcut key always works.
- LiveKit streaming voice.
- The speech study with 100 recorded clips.

## Folders

| Folder | What is in it |
|---|---|
| `guard/` | Policy gate, personal data masking, injection scanner |
| `agent/` | Agent loop, model switching, offline rules, memory, web server |
| `tools/` | MCP tools, connectors, sample data, approved device actions |
| `desktop/` | The Windows app: window, tray, ring, listening, speaking, first greeting |
| `installer/` | How `Ultron-Setup.exe` is made |
| `web/` | React screens: `src/ultron` is the app, the rest is the browser practice version |
| `packs/` | Student and Developer skill packs |
| `evals/` | 128 test cases, runner and results |
| `tests/` | Unit tests |
| `crew/` | Four project agents: review, test, cost, features |
| `features/` | What is finished, and `ideas.md` for new ideas |
| `docs/` | [Setup](docs/SETUP.md), [how it works](docs/ARCHITECTURE.md), [demo script](docs/DEMO.md), [weekly prompts](docs/PROMPTS.md) |
| `site/` | The project website |

## Run it from the code

You need Python 3.11 to 3.13 on Windows.

```
py -m venv .venv
.venv\Scripts\pip install -e ".[dev,desktop]"
.venv\Scripts\python -m desktop.app
```

`run.bat` starts the older browser practice version, which uses sample data and needs no Windows features.

## Project agents

```
python -m crew            run all four
python -m crew review     is it safe and tidy?
python -m crew test       does it work?
python -m crew cost       can it be used for free?
python -m crew features   what is done, and what is left?
```

These are free checks with no language model. Claude Code has deeper versions in `.claude/agents`.

## Team

- Swara Kini
- Siddhi Patil
- Aayush Pathare
- Arya Tare

## Credits

The idea of joining FastMCP with a voice agent comes from [friday-tony-stark-demo](https://github.com/SAGAR-TAMANG/friday-tony-stark-demo) (MIT). Fonts: Instrument Sans, Khand and Mukta (SIL Open Font License). Speech: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) and [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0). All parts and licences: [installer/LICENCES.md](installer/LICENCES.md). The code was written with help from Claude Code.
