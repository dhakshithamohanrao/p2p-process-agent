"""Ask one question in the terminal: `uv run python -m agent.cli "Do blocks cause delay?"`"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import uuid
import warnings
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent.brain import ChatBrain
from agent.graph import MAX_QUESTION, build
from mcp_server.server import STORE, make_server
from mcp_server.store import Store

ENV = Path(__file__).resolve().parents[1] / ".env"


def load_env(path: Path = ENV) -> None:
    """Read `.env`. Variables that are already set win, and empty lines are skipped."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and value.strip() and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip())


def tracing() -> list:
    """Langfuse, only if its keys are set. Without them nothing leaves this computer."""
    if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]


def show(state: dict) -> None:
    print(f"\n{state['answer']}\n")
    print(f"[{state['status']}, confidence {state['confidence']}]")
    for item in state["evidence"]:
        print(f"  {item['shown']:>10}  {item['reference']}  {item['tool']} {item['arguments']}")
    for note in state["assumptions"]:
        print(f"  - {note}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    question = parser.parse_args().question.strip()
    if not 0 < len(question) <= MAX_QUESTION:
        sys.exit(f"ask a question of at most {MAX_QUESTION} characters")
    load_env()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from langchain.mcp import MCPAdapter

    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "callbacks": tracing()}
    async with MCPAdapter(make_server()) as adapter:
        graph = build(ChatBrain(), await adapter.list_tools(), Store(STORE), InMemorySaver())
        state = await graph.ainvoke({"question": question}, config)
        print("Plan:", *(f"{s['name']} {s['args']}" for s in state.get("plan", [])), sep="\n  ")
        show(state)
        if "__interrupt__" in state:
            draft = state["__interrupt__"][0].value
            print(f"\nProposal: {draft['title']}\n\n{draft['body']}\n")
            person = input("Your name, or nothing to reject: ").strip()
            yes = bool(person) and input("Type 'approve' to save it: ").strip() == "approve"
            decision = {"approved": yes, "person": person or "not named"}
            state = await graph.ainvoke(Command(resume=decision), config)
            print("Proposal", state["proposal"]["status"])
    return 0 if state["status"] != "failed" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
