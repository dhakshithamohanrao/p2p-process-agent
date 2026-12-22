"""Compare systems with 95% intervals. Whole questions are resampled, never single repeats."""

from __future__ import annotations

from collections import defaultdict

import numpy as np

DRAWS = 10_000


def per_question(records: list[dict], wanted=lambda r: True) -> dict[str, float]:
    """The share of repeats that were right, for each question."""
    groups = defaultdict(list)
    for record in records:
        if wanted(record):
            groups[record["id"]].append(record["correct"])
    return {key: float(np.mean(value)) for key, value in sorted(groups.items())}


def interval(values: list[float], seed: int = 2019) -> tuple[float, float, float]:
    data = np.asarray(values, float)
    if not len(data):
        raise ValueError("no answers to score")
    picks = np.random.default_rng(seed).integers(0, len(data), (DRAWS, len(data)))
    low, high = np.quantile(data[picks].mean(axis=1), [0.025, 0.975])
    return float(data.mean()), float(low), float(high)


def difference(ours: list[dict], other: list[dict]) -> tuple[float, float, float]:
    """Paired on the same questions, which removes how hard each question is."""
    a, b = per_question(ours), per_question(other)
    if a.keys() != b.keys():
        raise ValueError("both systems must have answered the same questions")
    return interval([a[key] - b[key] for key in a])


def summary(records: list[dict]) -> dict:
    answerable = [r for r in records if r["type"] != "unanswerable"]
    return {
        "correct": interval(list(per_question(answerable).values())),
        "refused_correctly": interval(
            list(per_question(records, lambda r: r["type"] == "unanswerable").values())
        ),
        "wrong_refusals": float(np.mean([r["reason"] == "wrong refusal" for r in answerable])),
        "median_seconds": float(np.median([r["seconds"] for r in records])),
        "tokens_per_question": float(np.mean([r["tokens"] for r in records])),
        "errors": dict(
            sorted(
                ((reason, sum(r["reason"] == reason for r in records if not r["correct"]))
                 for reason in {r["reason"] for r in records if not r["correct"]}),
                key=lambda pair: -pair[1],
            )
        ),
    }  # fmt: skip
