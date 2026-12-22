"""Discover the four process models, two at a time, and store the results."""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

CATEGORIES = ["3way_before", "3way_after", "consignment", "2way"]


def one(database: str, category: str) -> dict:
    os.environ["PM4PY_SHOW_PROGRESS_BAR"] = "False"
    import duckdb

    from mining.discover import discover, load_log
    from pipeline.build import LIMITS

    with duckdb.connect(database, read_only=True, config=LIMITS) as db:
        frame, left_out = load_log(db, category)
    return asdict(discover(frame, category, left_out)[0])


def discover_all(database: Path, target: Path, workers: int = 2) -> list[dict]:
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(one, [str(database)] * len(CATEGORIES), CATEGORIES))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    return rows
