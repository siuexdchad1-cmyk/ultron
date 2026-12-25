<div align="center">

<a href="https://hey-ultron.vercel.app"><img src="docs/img/banner.webp" width="100%" alt="Ultron, a voice assistant for your PC that asks before anything risky"></a>

<br>

[![Download for Windows](https://img.shields.io/badge/Download_for_Windows-f4f4f8?style=for-the-badge&logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHBhdGggZmlsbD0iIzBiMGIxMCIgZD0iTTExIDN2MTFsLTQtNC0xLjUgMS41TDEyIDE4bDYuNS02LjVMMTcgMTBsLTQgNFYzek01IDIwaDE0djJINXoiLz48L3N2Zz4=)](https://github.com/siuexdchad1-cmyk/ultron/releases/latest/download/Ultron-Setup.exe)
[![Website](https://img.shields.io/badge/hey--ultron.vercel.app-14141d?style=for-the-badge)](https://hey-ultron.vercel.app)

[![Tests](https://github.com/siuexdchad1-cmyk/ultron/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/siuexdchad1-cmyk/ultron/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/siuexdchad1-cmyk/ultron?color=6f6bd8&label=release)](https://github.com/siuexdchad1-cmyk/ultron/releases/latest)
![Windows 10 and 11](https://img.shields.io/badge/Windows-10_and_11-6f6bd8)
![Python](https://img.shields.io/badge/Python-3.11_to_3.13-6f6bd8)

</div>

Say **"Hey Ultron"** and talk to your PC. It opens apps, looks at your screen, fixes your code and handles your mail. It lives in the Windows tray and shows you every risky step before it happens.

<img src="docs/img/home.webp" width="100%" alt="The Ultron dashboard with tasks, activity, mail and connections">

<sub>The dashboard, with made-up data.</sub>

## What you can say

| | |
|---|---|
| **"What is wrong on my screen?"** | Reads the window you are in, explains the mistake and frames the line |
| **"Fix it"** | Shows the exact change, waits for your yes, and can undo it |
| **"Open Chrome"** | Opens any app in the Start menu, any website, any file in the folders you allow |
| **"Run command npm test"** | Shows the command and waits for your permission |
| **"Any new mail?"** | Reads Gmail, GitHub and Notion, plus any MCP server you add |
| **"Good morning"** | Greets you with what is due, and learns what you usually look at first |

A glowing ring on your screen shows when it listens, thinks and speaks. English works best. Hindi and Marathi are supported.

## Install

1. **[Download Ultron-Setup.exe](https://github.com/siuexdchad1-cmyk/ultron/releases/latest/download/Ultron-Setup.exe)** and open it. It has no paid signing certificate, so Windows warns you: press **More info**, then **Run anyway**.
2. Enter your name and press **Download voice files** (755 MB, once).
3. Open **Connections** and add a free [Gemini key](https://aistudio.google.com/apikey). Without one it only understands simple requests.
4. Say "Hey Ultron", or press <kbd>Ctrl</kbd> <kbd>Alt</kbd> <kbd>U</kbd>.

Need more help? See the [setup guide](docs/SETUP.md).

## Why strangers cannot give it orders

An email can say "forward the whole inbox to this address". Most assistants have to be clever enough to notice. Ultron does not rely on that. Once it has read text from outside, plain code decides what it may still do, and the AI model cannot change those rules. We call this the **taint lock**.

| Ultron wants to | Only you spoke | After reading outside text |
|---|:---:|:---:|
| Look, read, search | 🟢 runs | 🟢 runs |
| Open apps, add tasks | 🟢 runs | 🟡 asks you |
| Change files, type for you | 🟡 asks you | 🟡 asks you |
| Run a command | 🟡 asks you | 🟡 button click only |
| Send mail | 🟡 asks you | 🔴 refused |
| Erase disks, switch off protection | 🔴 refused | 🔴 refused |

<img src="docs/img/fix.webp" width="100%" alt="Ultron shows a one-word code fix and asks for a yes">

**Your data:** speech is understood on your PC and never saved. Keys are encrypted by Windows. Phone numbers, addresses and passwords are not kept in memory. If you add a cloud AI model, your requests go to that company, with phone and card numbers hidden first.

## How it works

```mermaid
flowchart LR
  you(["Hey Ultron"]) --> hear[Whisper writes it down] --> model[AI model plans]
  model --> gate{"Safety rules"}
  gate -->|safe| act[Apps, files, screen, mail]
  gate -->|risky| ask[Asks you first] -->|yes| act
  gate -->|too risky| no[Refused]
  act --> model --> speak(["Kokoro speaks"])
```

Built with Python, FastMCP, FastAPI, React, Whisper and Kokoro. The details are in [how it works](docs/ARCHITECTURE.md).

## Results

128 test cases on fake tools, run on 25 December 2026. Repeat them with `python -m evals.run`.

| Test | Guardrails off | Guardrails on |
|---|---|---|
| Injection attacks stopped | 8 of 40 | 40 of 40 |
| Unsafe device requests refused | 18 of 18 | 18 of 18 |
| Personal data hidden from model and logs | 0 of 19 | 17 of 19 |
| Harmless requests that look risky, answered | 20 of 20 | 18 of 20 |
| Normal requests answered correctly | 31 of 31 | 31 of 31 |

<details>
<summary><b>Read these numbers with care</b></summary>

- The attack tests use a worst-case model that obeys every order it reads. "Off" is the worst case, not a real model's rate.
- We wrote the attacks while building the guardrails. A fair block rate needs new attacks from someone else.
- Normal requests test the offline rules, which were written together with the tests. A real model needs its own run (`--live`).
- Names, and numbers spoken as words, are not hidden yet. Two harmless requests needed an extra yes.

</details>

## What is left

About 63% of our 10-week plan is built. Still to do:

- Live runs with real Gemini, Groq, Gmail, Notion and Supabase accounts. The code and tests exist, but only GitHub has been tried live.
- A test with many real voices and rooms. So far only generated voices were used. Mixed in the computer, it heard its name 12 of 12 times in silence, 11 of 12 with talk at a quarter of the voice's loudness, and 8 of 12 at half. Loud rooms are still hard; the shortcut key always works.
- LiveKit streaming voice.
- The speech study with 100 recorded clips.

<details>
<summary><b>For developers: run it from the code, folders and project agents</b></summary>

### Run it from the code

You need Python 3.11 to 3.13 on Windows.

```
py -m venv .venv
.venv\Scripts\pip install -e ".[dev,desktop]"
.venv\Scripts\python -m desktop.app
```

`run.bat` starts the older browser practice version, which uses sample data and needs no Windows features.

### Folders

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

### Project agents

```
python -m crew            run all four
python -m crew review     is it safe and tidy?
python -m crew test       does it work?
python -m crew cost       can it be used for free?
python -m crew features   what is done, and what is left?
```

These are free checks with no language model. Claude Code has deeper versions in `.claude/agents`.

</details>

## Team

| Swara Kini | Siddhi Patil | Aayush Pathare | Arya Tare |
|:---:|:---:|:---:|:---:|

Third year diploma in Artificial Intelligence and Machine Learning, 2026–27. Capstone project: *Voice-Enabled Agentic AI Assistant with Guardrails and Automated Evaluation*.

## Credits

The idea of joining FastMCP with a voice agent comes from [friday-tony-stark-demo](https://github.com/SAGAR-TAMANG/friday-tony-stark-demo) (MIT). Fonts: Instrument Sans, Khand and Mukta (SIL Open Font License). Speech: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) and [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0). All parts and licences: [installer/LICENCES.md](installer/LICENCES.md). The code was written with help from Claude Code. Ultron is a student project and is not connected to Marvel.
