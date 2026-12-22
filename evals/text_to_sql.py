"""The baseline to beat: the model sees the tables and definitions and writes SQL itself.

The comparison should be fair. The prompt therefore holds the same written definitions as our
metrics and the same list of gaps, and a failed query may be repaired as often as a tool call.
"""

from __future__ import annotations

import json

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from mcp_server import safe_sql
from mcp_server.server import CANNOT_ANSWER

MAX_QUERIES = 6

PROMPT = """You answer questions about a purchasing process for a manager. You write DuckDB SQL.

Tables (one row per ...):
{schema}

Categories: 3way_before = 3-way match, invoice before goods receipt; 3way_after = 3-way match,
invoice after goods receipt; 2way; consignment. Steps of an item are the columns created,
vendor_invoice, receipt, invoice, clearing in milestones, each the first time it happened.

Definitions:
- Waiting time: days between two steps, one value per item, only items where both steps happened
  exactly once and bad_date is false.
- Rework: price or quantity changes, cancellations or reactivations. Repeated receipts are not.
- Late: cleared after vendor_invoice plus an assumed payment term. Open items not yet due when the
  log ends (last clearing) are undecided.
- Rule violation: a 3-way item that needs a goods receipt was cleared before any receipt.
- Automation share: actions with user_kind batch divided by all actions with a known user.
- A difference between two groups is not a cause. Compare similar items, such as the same vendor
  and month, and give a range.

What the data cannot answer:
{gaps}

Work in steps. Either send one SELECT in `sql`, or finish: set `sql` to empty and write `answer` in
the language of the question. Set `can_answer` to false if the data cannot answer it."""


class Step(BaseModel):
    sql: str = Field(description="One SELECT statement, or empty when finished")
    can_answer: bool = True
    answer: str = Field(description="The final answer in two to five sentences, or empty")


def schema(db) -> str:
    grain = {
        "events": "recorded step",
        "items": "order line",
        "milestones": "order line, with its times and counts",
        "actions": "real action, possibly on many order lines",
    }
    lines = []
    for table in sorted(safe_sql.TABLES):
        columns = db.execute(f"DESCRIBE SELECT * FROM {table}").fetchall()  # noqa: S608
        listed = ", ".join(f"{name} {kind}" for name, kind, *_ in columns)
        lines.append(f"- {table} ({grain[table]}): {listed}")
    return "\n".join(lines)


async def answer(brain, db, question: str) -> dict:
    gaps = "\n".join(f"- {text}" for text in CANNOT_ANSWER.values())
    messages = [
        SystemMessage(PROMPT.format(schema=schema(db), gaps=gaps)),
        HumanMessage(f"Question: {question}"),
    ]
    queries = []
    for _ in range(MAX_QUERIES + 1):
        step = await brain.ask("sql", Step, messages)
        if not step.sql.strip():
            status = "answered" if step.can_answer else "refused"
            return {"status": status, "text": step.answer, "calls": queries}
        queries.append(step.sql)
        try:
            shown = json.dumps(safe_sql.run(db, step.sql), default=str, ensure_ascii=False)[:6_000]
        except (safe_sql.UnsafeQuery, Exception) as error:  # noqa: B014  any error goes back
            shown = f"The query failed: {str(error)[:500]}"
        messages += [HumanMessage(f"You ran:\n{step.sql}\n\nResult:\n{shown}")]
    return {"status": "failed", "text": "", "calls": queries}
