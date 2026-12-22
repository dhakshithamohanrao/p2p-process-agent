"""Runs the agent for the app: streams its steps, pauses for approval and counts questions."""

from __future__ import annotations

import json
import logging
import os
import uuid
import warnings
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from agent.brain import Brain, ChatBrain, RecordedBrain
from agent.cli import tracing
from agent.graph import build
from mcp_server.server import STORE, make_server
from mcp_server.store import Store
from pipeline.build import DATABASE

EXAMPLES = Path(__file__).with_name("examples.json")
DAILY_LIMIT = 50
log = logging.getLogger("p2p")

# What the user sees while a step runs. "answer" is left out, because the answer itself follows.
STEPS = {
    "scope": "Checked whether the data can answer this",
    "plan": "Chose the tools",
    "run": "Ran the tools",
    "write": "Wrote a draft",
    "check": "Checked every number in the draft",
    "propose": "Wrote a proposal",
}
SHOWN = ("status", "answer", "evidence", "assumptions", "confidence")


class Refused(ValueError):
    """A request the service does not carry out, with a reason the user may read."""


def step_details(name: str, update: dict) -> list[str]:
    """One line per fact, so that a reader can follow what the agent did."""
    if name == "plan":
        return [
            f"{call['name']}({', '.join(f'{k}={v}' for k, v in call['args'].items())})"
            for call in update["plan"]
        ]
    if name == "run":
        found = [f"{key}: {result['metric']}" for key, result in update["results"].items()]
        return found + [f"Failed: {error}" for error in update["errors"]]
    if name == "check":
        return update["problems"] or ["Every number comes from a tool result"]
    return []


class Service:
    def __init__(
        self,
        database: Path = DATABASE,
        store_path: Path = STORE,
        make_brain: Callable[[], Brain] = ChatBrain,
    ) -> None:
        self.server = make_server(database, store_path)
        self.store = Store(store_path)
        self.paused = store_path.with_name("paused.sqlite")
        self.make_brain = make_brain
        self.examples = {e["id"]: e for e in json.loads(EXAMPLES.read_text(encoding="utf-8"))}

    @asynccontextmanager
    async def running(self) -> AsyncIterator[Service]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from langchain.mcp import MCPAdapter
        async with (
            MCPAdapter(self.server) as adapter,
            AsyncSqliteSaver.from_conn_string(str(self.paused)) as saver,
        ):
            self.tools, self.saver = await adapter.list_tools(), saver
            yield self

    @property
    def limit(self) -> int:
        return int(os.environ.get("P2P_DAILY_LIMIT", DAILY_LIMIT))

    @property
    def public(self) -> bool:
        """On a public page nobody is signed in, so nobody can approve."""
        return os.environ.get("P2P_PUBLIC", "") == "1"

    def status(self) -> dict[str, Any]:
        return {
            "model": os.environ.get("P2P_MODEL") or None,
            "questions_left": max(0, self.limit - self.store.used_today()),
            "can_approve": not self.public,
            "examples": [
                {"id": e["id"], "question": e["question"]} for e in self.examples.values()
            ],
        }

    def _graph(self, brain: Brain):
        return build(brain, self.tools, self.store, self.saver)

    async def ask(self, question: str) -> AsyncIterator[dict]:
        if not os.environ.get("P2P_MODEL"):
            raise Refused("No language model is set up yet. The examples work without one.")
        brain = self.make_brain()
        if not self.store.count_question(self.limit):
            raise Refused(f"Today's limit of {self.limit} questions is reached.")
        return self._run(brain, question, example=False)

    async def example(self, name: str) -> AsyncIterator[dict]:
        if name not in self.examples:
            raise Refused("There is no such example.")
        chosen = self.examples[name]
        return self._run(RecordedBrain(chosen["replies"]), chosen["question"], example=True)

    async def _run(self, brain: Brain, question: str, example: bool) -> AsyncIterator[dict]:
        thread_id = str(uuid.uuid4())
        config = {
            "configurable": {"thread_id": thread_id},
            "callbacks": [] if example else tracing(),
        }
        graph = self._graph(brain)
        try:
            async for update in graph.astream(
                {"question": question}, config, stream_mode="updates"
            ):
                for name, change in update.items():
                    if name in STEPS:
                        yield {
                            "event": "step", "name": STEPS[name],
                            "details": step_details(name, change),
                        }  # fmt: skip
            state = (await graph.aget_state(config)).values
        except Exception:
            # The message of a provider can contain keys or addresses, so it stays in the log.
            log.exception("the agent stopped")
            yield {
                "event": "error",
                "message": "The language model or a tool failed. Try again in a moment.",
            }
            return
        answer = {key: state[key] for key in SHOWN}
        answer |= {"event": "answer", "question": question, "example": example, "proposal": None}
        proposal = state.get("proposal")
        if proposal and proposal["status"] == "waiting":
            self.store.wait(thread_id, question, proposal["title"], proposal["body"])
            answer["proposal"] = {"thread_id": thread_id, "title": proposal["title"]}
        else:
            await self.saver.adelete_thread(thread_id)
        yield answer

    async def decide(
        self, thread_id: str, approved: bool, person: str, title: str, body: str, comment: str
    ) -> dict[str, Any]:
        """Continue a paused run with the decision of a person."""
        if self.public:
            raise Refused("Approving is switched off on the public page.")
        if not person.strip():
            raise Refused("An approval needs the name of a person.")
        draft = self.store.claim(thread_id)
        if draft is None:
            raise Refused("This proposal was already decided.")
        decision = {
            "approved": approved, "person": person.strip(), "title": title, "body": body,
            "comment": comment,
        }  # fmt: skip
        config = {"configurable": {"thread_id": thread_id}}
        try:
            # No language model runs after the pause, so an empty one is enough.
            state = await self._graph(RecordedBrain([])).ainvoke(Command(resume=decision), config)
        except Exception:
            self.store.wait(thread_id, draft["question"], draft["title"], draft["body"])
            raise
        await self.saver.adelete_thread(thread_id)
        return state["proposal"]

    async def warnings(self, monday: str | None, method: str) -> dict[str, Any]:
        """The same tool the agent uses, so the page and an answer can never differ."""
        tool = next(tool for tool in self.tools if tool.name == "early_warning")
        message = await tool.ainvoke(
            {
                "name": tool.name, "id": "page", "type": "tool_call",
                "args": {"monday": monday, "method": method, "top": 50},
            }
        )  # fmt: skip
        if message.status == "error":
            raise Refused(" ".join(part.get("text", "") for part in message.content))
        return dict(message.artifact["structured_content"])
