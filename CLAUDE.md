# Project rules
Voice agent for a diploma capstone: Python 3.11+, FastMCP, React. `desktop/` is the Windows app (Ultron); `python -m agent.server` is the browser practice version on sample data.
- Small steps; explain each file in plain words; write tests with every feature.
- Keys only in .env (browser version) or in the encrypted store of the Windows app (agent/keys.py), never in code, chat or logs. Never invent data or fake a tool result. Sample and simulated results must say so.
- Every tool call goes through guard/policy.py. The model must have no way to change the rules, clear the taint mark or approve an action.
- Ask before adding a paid service. The app must keep working with no keys.
- Before writing code, show the plan and the files you will change.
- Check with `python -m crew all`. After changing web/src, run `npm run build` in web/ and commit web/dist.
- The installer: `python -m PyInstaller installer/ultron.spec --noconfirm`, then Inno Setup with installer/ultron.iss. Check the built program with `dist/Ultron/Ultron.exe --selftest`.
