# Setup

## 1. Run it with no keys

1. Install [Python 3.11 or newer](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH**.
2. Get the code: press **Code**, then **Download ZIP** on GitHub and unzip it, or run
   `git clone https://github.com/siuexdchad1-cmyk/voice-agent-capstone`
3. Double-click `run.bat` (Windows) or run `./run.sh` (Linux, macOS). The first start takes about two minutes.
4. Open http://localhost:8000 in **Chrome or Edge** and allow the microphone.

By hand, the same steps are:

```
python -m venv .venv
.venv\Scripts\activate          (Linux: source .venv/bin/activate)
pip install -e ".[dev]"
copy .env.example .env          (Linux: cp)
python -m agent.server
```

## 2. Add real services, one at a time

Open `.env` in a text editor, fill in a line, save, and start the app again. Every line is optional.

| Add this | You get | Where to get it |
|---|---|---|
| `GROQ_API_KEY` | A real language model, and Whisper speech recognition | console.groq.com, API Keys |
| `GOOGLE_API_KEY` | Gemini as a second model | aistudio.google.com, Get API key |
| `GITHUB_REPO` | Real issues and pull requests, for example `siuexdchad1-cmyk/voice-agent-capstone` | No key needed for a public repository |
| `GITHUB_TOKEN` | Creating issues | GitHub settings, Developer settings, Fine-grained tokens. Allow only this repository and only Issues |
| `NOTION_TOKEN` | Your notes | notion.so/my-integrations. Then share each page with the integration |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Real mail | Make a **new** Gmail account for the demo, turn on 2-Step Verification, then create an app password |
| `SUPABASE_URL`, `SUPABASE_API_KEY` | Memory in the cloud | supabase.com. Run [supabase.sql](supabase.sql) first, then use the service key |
| `SARVAM_API_KEY` | Better Hindi and Marathi speech recognition | Sarvam charges after the signup credit |
| `DEVICE_MODE=real` | Really opens apps and websites | Nothing needed |

If a model name stops working, set `GROQ_MODEL` or `GEMINI_MODEL` to one from the provider's model list.

**Keep keys safe.** They belong only in `.env`, which git ignores. Never paste one into code, chat or a screenshot. Free plans may use your prompts to improve their products, so use made-up mail for the demo.

## 3. Change the code

```
python -m crew                  check everything before you push
cd web && npm install           once, needs Node.js 22 or newer
npm run dev                     the screen, updating as you edit (keep the Python server running too)
npm run build                   when finished, then commit web/dist
```

## If something goes wrong

| Problem | Try this |
|---|---|
| "Python is needed" although it is installed | Install it again and tick **Add python.exe to PATH** |
| The microphone does nothing | Use Chrome or Edge, open `http://localhost:8000` exactly, and allow the microphone |
| "Speech recognition needs the internet" | Chrome sends speech to Google to recognise it. Type instead, or add a Groq key |
| No Marathi voice | A Hindi voice is used if there is one. Edge has more voices, and Windows can add them under Language settings |
| "Address already in use" | The app is already running. Close the other window |
| The answer came from "offline rules" although a key is set | The trace shows why the model was skipped. 401 means a wrong key, 429 means the free limit is used up, 404 means a wrong model name |
