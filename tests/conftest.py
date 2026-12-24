import asyncio

import pytest

from agent.core import Agent
from agent.llm import ModelChain
from guard.policy import Session
from tools.server import Hub


@pytest.fixture
def hub():
    return Hub.fake()


@pytest.fixture
def ask(hub):
    """ask("text") runs one turn on sample data and returns its events."""
    def run(text, session=None, model=None, lang="en"):
        async def go():
            return [e async for e in Agent(hub, model or ModelChain([])).run(session or Session(), text, lang)]
        return asyncio.run(go())
    return run
