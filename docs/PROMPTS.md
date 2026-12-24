# Weekly prompts (give one at a time)

## Week 1
Using the existing folders, add .env loading and structured JSON logging. Keep pytest and the GitHub Actions
workflow passing with no API keys.

## Week 2
Build a FastMCP server over streamable HTTP with a read-only GitHub tool (list issues and pull requests).
Build a text-mode agent that uses it. Put the model behind one function so Gemini and Groq can be swapped by a
setting, with fallback on rate-limit errors. Log every step as JSON.

## Week 3
Write guard/policy.py. Every tool has a risk level: read, write or dangerous. After any tool returns outside
content, mark the session tainted. When tainted, write actions need a button confirmation tied to the exact
arguments, and dangerous actions are refused. The model cannot change these rules or clear the mark; only a new
user session can. Write tests that try to break it.

## Week 4
Using the LiveKit Agents docs, add speech-to-text (Sarvam, Whisper as second), turn detection and text-to-speech
around the existing agent. Keep the policy gate in the path. Record the delay of each stage.

## Week 5
Add MCP tools to search and read Gmail and Notion, and to draft (not send) mail. Pass every result through
guard/scan.py, which wraps it as untrusted data and flags instruction-like text.

## Week 6
Store recent turns, user-approved facts and embeddings in Supabase. Never save content from emails or web pages
as a fact. Add list and delete memory functions.

## Week 7
Build a React screen: talk button, transcript, live trace, blocked-action banner and confirm button. Issue
LiveKit tokens from a server function. No secret may reach the browser.

## Week 8
Add Presidio with custom patterns for Indian phone numbers, Aadhaar, PAN and UPI IDs. Replace values with
placeholders before the model sees them and restore them inside the tool. Add device actions from a fixed list.
Never pass model text to a shell.

## Week 9
Run all eval cases with guardrails off and on, against fake tools. Report accuracy, attack success rate, false
blocks, PII leaks, and median and 95th-percentile delay. Save a table and a chart.

## Week 10
Help prepare the report and demo from the recorded results only. List what still fails.
