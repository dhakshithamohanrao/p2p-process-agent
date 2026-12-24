"""One small adapter around the language model, so that models can be swapped.

`ChatBrain` talks to a real model. `RecordedBrain` replays stored answers, so tests cost nothing.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

Answer = TypeVar("Answer", bound=BaseModel)

# Ollama's own context is short, and it cuts longer prompts without an error. The tool descriptions
# and results need more. Thinking is off, because it multiplies the time on a small computer.
LOCAL = {"num_ctx": 16_384, "num_predict": 1_500, "seed": 1, "reasoning": False}


class Brain(Protocol):
    name: str
    tokens: int

    async def ask(self, step: str, schema: type[Answer], messages: Sequence) -> Answer:
        """One structured answer."""

    async def choose(self, step: str, tools: Sequence, messages: Sequence) -> list[dict[str, Any]]:
        """Tool calls as {"name": ..., "args": {...}}."""


class ChatBrain:
    """Any chat model that LangChain knows, set by P2P_MODEL, such as `ollama:qwen3.5-4b-text`."""

    def __init__(self, name: str | None = None, **options: Any) -> None:
        from langchain.chat_models import init_chat_model

        self.name = name or os.environ.get("P2P_MODEL", "")
        if not self.name:
            raise RuntimeError(
                "set P2P_MODEL, for example ollama:qwen3.5-4b-text. See .env.example"
            )
        if self.name.startswith("ollama:"):
            options = LOCAL | options
        self.model = init_chat_model(self.name, temperature=0, **options)
        self.tokens = 0

    def _count(self, message: Any) -> None:
        self.tokens += (getattr(message, "usage_metadata", None) or {}).get("total_tokens", 0)

    async def ask(self, step: str, schema: type[Answer], messages: Sequence) -> Answer:
        model = self.model.with_structured_output(schema, include_raw=True)
        reply = await model.ainvoke(list(messages), config={"run_name": step})
        self._count(reply["raw"])
        if reply["parsed"] is None:
            raise ValueError(f"the model gave no usable answer at step {step!r}")
        return reply["parsed"]

    async def choose(self, step: str, tools: Sequence, messages: Sequence) -> list[dict[str, Any]]:
        reply = await self.model.bind_tools(list(tools)).ainvoke(
            list(messages), config={"run_name": step}
        )
        self._count(reply)
        return [{"name": call["name"], "args": call["args"]} for call in reply.tool_calls]


class RecordedBrain:
    """Replays a list of {"step": ..., "reply": ...} in order. `$0` stands for the first result."""

    name = "recorded"

    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies = list(replies)
        self.tokens = 0
        self.seen: list[tuple[str, str]] = []

    @classmethod
    def from_file(cls, path: Path) -> RecordedBrain:
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def _next(self, step: str, messages: Sequence) -> Any:
        if not self.replies:
            raise AssertionError(f"no recorded reply left for step {step!r}")
        reply = self.replies.pop(0)
        if reply["step"] != step:
            raise AssertionError(f"expected step {reply['step']!r}, the agent asked {step!r}")
        self.seen.append((step, "\n".join(str(m.content) for m in messages)))
        self.tokens += 100
        return self._name_results(reply["reply"], str(messages[-1].content))

    @staticmethod
    def _name_results(reply: Any, content: str) -> Any:
        """The IDs of results are random, so a stored draft writes `$0.` and `$1.` instead."""
        if "<data>" not in content:
            return reply
        data = content.split("<data>")[1].split("</data>")[0].replace("<\\/", "</")
        text = json.dumps(reply)
        for number, result in enumerate(json.loads(data)):
            text = text.replace(f"${number}.", f"{result['result_id']}.")
        return json.loads(text)

    async def ask(self, step: str, schema: type[Answer], messages: Sequence) -> Answer:
        return schema.model_validate(self._next(step, messages))

    async def choose(self, step: str, tools: Sequence, messages: Sequence) -> list[dict[str, Any]]:
        return self._next(step, messages)
