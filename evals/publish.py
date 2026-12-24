"""Turn stored answers into docs/results/agent.json, for the README and the app.

uv run python -m evals.publish
"""

from __future__ import annotations

import json
from collections import Counter

from evals.report import interval, per_question
from evals.run import RESULTS, ROOT, read
from evals.scoring import refuses

TARGET = ROOT / "docs" / "results" / "agent.json"
MODEL = "ollama-qwen3.5-4b-text"
RUNS = {
    "first try": f"development_full_{MODEL}_run1",
    "after the fixes": f"development_full_{MODEL}",
    "text-to-SQL": f"development_sql_{MODEL}",
}
KINDS = ("direct", "assumption", "trap", "unanswerable")


def summarise(records: list[dict]) -> dict:
    share, low, high = interval(list(per_question(records).values()))
    kinds = {
        kind: [sum(r["correct"] for r in records if r["type"] == kind),
               sum(r["type"] == kind for r in records)]
        for kind in KINDS
    }  # fmt: skip
    return {
        "n_questions": len(records),
        "n_correct": sum(r["correct"] for r in records),
        "share_correct": share, "low": low, "high": high,
        "by_kind": kinds,
        # The dangerous kind of mistake: a wrong answer that looks like a right one.
        "n_confidently_wrong": sum(
            r["status"] == "answered" and not refuses(r) and not r["correct"] for r in records
        ),
        "median_seconds": sorted(r["seconds"] for r in records)[len(records) // 2],
        "mistakes": dict(Counter(r["reason"] for r in records if not r["correct"]).most_common()),
    }  # fmt: skip


def main() -> None:
    runs = {}
    for name, file in RUNS.items():
        if records := read(RESULTS / f"{file}.jsonl"):
            runs[name] = summarise(records)
    found = {
        "model": "Qwen 3.5, 4 billion parameters, on this computer's processor",
        "split": "development",
        "runs": runs,
    }
    text = json.dumps(found, indent=2, ensure_ascii=False) + "\n"
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    for name, run in runs.items():
        print(name, run)


if __name__ == "__main__":
    main()
