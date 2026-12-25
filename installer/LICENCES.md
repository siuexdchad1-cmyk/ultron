# Parts inside Ultron-Setup.exe

| Part | Used for | Licence |
|---|---|---|
| FastMCP, FastAPI, uvicorn, httpx | Tools and local server | Apache 2.0, MIT, BSD |
| faster-whisper, CTranslate2 | Understanding speech | MIT |
| sherpa-onnx with its GigaSpeech phrase model, sentencepiece | Hearing the name | Apache 2.0 |
| kokoro-onnx, ONNX Runtime | Speaking | MIT |
| espeak-ng (through espeakng-loader), phonemizer | Turning words into sounds | GPL 3.0 or later |
| pystray | Tray icon | LGPL 3.0 |
| pywebview | Window | BSD 3-Clause |
| PyAV with FFmpeg | Used by faster-whisper | BSD, LGPL |
| Pillow, NumPy, mss, sounddevice, pyperclip, pywin32, PyWinRT | Pictures, sound, Windows features | HPND, BSD, MIT, PSF |
| React | Screens | MIT |
| Instrument Sans, Mukta, Khand | Fonts | SIL Open Font License |

Downloaded on first use: Whisper base and small (MIT), Kokoro-82M voices (Apache 2.0).

Because espeak-ng is GPL, anyone who passes the installer on must also offer the source code. It is all in this repository. This table was written by hand, so check each project's page before any commercial use.
