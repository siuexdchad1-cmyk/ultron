# Project rules
Voice agent for a diploma capstone: Python 3.11+, FastMCP, React. It runs offline on sample data with no keys.
- Small steps; explain each file in plain words; write tests with every feature.
- Keys only in .env. Never invent data or fake a tool result. Sample and simulated results must say so.
- Every tool call goes through guard/policy.py. The model must have no way to change the rules, clear the taint mark or approve an action.
- Ask before adding a paid service. The app must keep working with no keys.
- Before writing code, show the plan and the files you will change.
- Check with `python -m crew all`. After changing web/src, run `npm run build` in web/ and commit web/dist.
