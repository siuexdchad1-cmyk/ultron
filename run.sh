#!/usr/bin/env bash
# Linux and macOS: ./run.sh
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -c "import fastmcp, fastapi, uvicorn, dotenv" 2>/dev/null || .venv/bin/python -m pip install -q -e ".[dev]"
[ -f .env ] || cp .env.example .env
exec .venv/bin/python -m agent.server
