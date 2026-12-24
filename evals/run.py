"""Run the questions through one system and store every answer.

    uv run python -m evals.run --system full --split development
    uv run python -m evals.run --system sql --split development

A stopped run continues where it ended. The closed questions stay locked until every choice is
written down in decision record 002.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
import warnings
from pathlib import Path

import httpx

from evals.extra import FILE as EXTRA
from evals.questions import FILE
from evals.scoring import score

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evals" / "results"
FIXED = ROOT / "docs" / "decisions" / "002-choices-before-the-closed-set.md"
SYSTEMS = ("full", "tools", "sql")


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def pick(split: str, fixed: Path = FIXED) -> list[dict]:
    if split == "closed" and not fixed.exists():
        raise PermissionError(f"the closed set stays closed until {fixed.name} exists")
    if split == "extra":
        return read(EXTRA)
    return [row for row in read(FILE) if row["split"] == split]


async def ask_agent(graph, question: str, thread: str) -> dict:
    config = {"configurable": {"thread_id": thread}}
    state = await graph.ainvoke({"question": question}, config)
    calls = [f"{call['name']} {json.dumps(call['args'])}" for call in state.get("plan", [])]
    problems = [] if state["status"] == "answered" else state.get("problems", [])
    return {
        "status": state["status"], "text": state["answer"], "calls": calls, "problems": problems,
    }  # fmt: skip


async def run(system: str, rows: list[dict], repeats: int, brain, target: Path, server=None,
              store=None, sql_db=None) -> list[dict]:  # fmt: skip
    from langgraph.checkpoint.memory import InMemorySaver

    from agent.graph import build
    from evals import text_to_sql

    target.parent.mkdir(parents=True, exist_ok=True)
    done = {(row["id"], row["repeat"]) for row in read(target)}
    todo = [(r, n) for n in range(1, repeats + 1) for r in rows if (r["id"], n) not in done]

    async def work(ask) -> None:
        with target.open("a", encoding="utf-8", newline="\n") as out:
            for row, repeat in todo:
                tokens, started = brain.tokens, time.perf_counter()
                try:
                    answer = await ask(row["question"], f"{row['id']}-{repeat}")
                except (httpx.ConnectError, ConnectionError) as error:
                    # The model was never asked, so this says nothing about the answer.
                    raise SystemExit(f"No connection to the model, stopped: {error}") from error
                except Exception as error:  # a crash is a wrong answer, never a missing one
                    answer = {
                        "status": "failed",
                        "text": "",
                        "calls": [],
                        "error": str(error)[:300],
                    }
                result = score(row, answer)
                record = {"id": row["id"], "type": row["type"], "language": row["language"],
                          "repeat": repeat, "system": system, "model": brain.name,
                          "correct": result.correct, "reason": result.reason,
                          "seconds": round(time.perf_counter() - started, 2),
                          "tokens": brain.tokens - tokens} | answer  # fmt: skip
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()

    if system == "sql":
        await work(lambda question, _: text_to_sql.answer(brain, sql_db, question))
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from langchain.mcp import MCPAdapter
        async with MCPAdapter(server) as adapter:
            tools = await adapter.list_tools()
            graph = build(brain, tools, store, InMemorySaver(), checks=system == "full")
            await work(lambda question, thread: ask_agent(graph, question, thread))
    return read(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system", choices=SYSTEMS, required=True)
    parser.add_argument(
        "--split", choices=("development", "closed", "extra"), default="development"
    )
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--limit", type=int, help="only the first questions, to try things out")
    args = parser.parse_args()
    try:
        rows = pick(args.split)[: args.limit]
    except PermissionError as error:
        sys.exit(str(error))

    from agent.brain import ChatBrain
    from agent.cli import load_env
    from mcp_server import safe_sql
    from mcp_server.server import STORE, make_server
    from mcp_server.store import Store
    from pipeline.build import DATABASE, LIMITS

    load_env()
    brain = ChatBrain()
    name = brain.name.replace(":", "-").replace("/", "-")
    target = RESULTS / f"{args.split}_{args.system}_{name}.jsonl"
    found = asyncio.run(
        run(args.system, rows, args.repeats, brain, target, make_server(), Store(STORE),
            safe_sql.connect(DATABASE, LIMITS))
    )  # fmt: skip
    print(f"{sum(r['correct'] for r in found)} of {len(found)} correct: {target}")


if __name__ == "__main__":
    main()
