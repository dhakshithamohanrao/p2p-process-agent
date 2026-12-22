"""Discover a process model per category with pm4py and measure how well it fits.

Very long items make discovery and replay explode, so they are left out first. The report always
says how many.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

MAX_EVENTS = 30
NOISE = 0.2


@dataclass(frozen=True)
class Discovery:
    category: str
    n_items: int
    n_left_out: int
    n_used: int
    fitness: float
    share_fitting: float
    n_transitions: int


def load_log(
    db: duckdb.DuckDBPyConnection, category: str, max_events: int = MAX_EVENTS
) -> tuple[pd.DataFrame, int]:
    """Events of one category in pm4py's column names, and the number of items left out."""
    left_out = db.execute(
        "SELECT count(*) FROM items JOIN milestones USING (item_id) "
        "WHERE category_code = $1 AND n_events > $2",
        [category, max_events],
    ).fetchone()[0]
    # A row number keeps the recorded order when several steps share one time.
    frame = db.execute(
        """SELECT e.item_id AS "case:concept:name", e.activity AS "concept:name",
               e.time_utc AS "time:timestamp"
        FROM events e JOIN items USING (item_id) JOIN milestones USING (item_id)
        WHERE category_code = $1 AND n_events <= $2
        ORDER BY e.item_id, e.position""",
        [category, max_events],
    ).df()
    return frame, left_out


def variant_log(frame: pd.DataFrame) -> dict[tuple[str, ...], int]:
    """Each distinct path and its item count. Replaying a path once is enough."""
    paths = frame.groupby("case:concept:name", sort=False)["concept:name"].agg(tuple)
    return paths.value_counts().to_dict()


def discover(frame: pd.DataFrame, category: str, left_out: int, noise: float = NOISE):
    """Return the numbers and the Petri net."""
    import pm4py

    variants = variant_log(frame)
    # One example item per path, so identical items are not replayed again and again.
    stamps = pd.Timestamp("2018-01-01", tz="UTC")
    rows = [
        (str(number), activity, stamps + pd.Timedelta(minutes=step))
        for number, path in enumerate(variants)
        for step, activity in enumerate(path)
    ]
    single = pd.DataFrame(rows, columns=["case:concept:name", "concept:name", "time:timestamp"])
    # The miner needs the real frequencies, or rare paths would look as normal as common ones.
    net, start, end = pm4py.discover_petri_net_inductive(
        frame, noise_threshold=noise, multi_processing=False
    )
    replay = pm4py.conformance_diagnostics_token_based_replay(single, net, start, end)
    counts = list(variants.values())
    total = sum(counts)
    fitness = sum(r["trace_fitness"] * n for r, n in zip(replay, counts, strict=True)) / total
    fitting = sum(n for r, n in zip(replay, counts, strict=True) if r["trace_is_fit"]) / total
    visible = sum(1 for t in net.transitions if t.label)
    numbers = Discovery(
        category, total + left_out, left_out, total, float(fitness), float(fitting), visible
    )
    return numbers, (net, start, end)


def step_graph(frame: pd.DataFrame) -> pd.DataFrame:
    """How often one step directly follows another, with the median days in between."""
    case = frame["case:concept:name"]
    following = case.eq(case.shift(-1))
    days = (frame["time:timestamp"].shift(-1) - frame["time:timestamp"]).dt.total_seconds() / 86400
    pairs = pd.DataFrame(
        {"source": frame["concept:name"], "target": frame["concept:name"].shift(-1), "days": days}
    )[following]
    graph = pairs.groupby(["source", "target"])["days"].agg(n="size", median_days="median")
    return graph.reset_index().sort_values("n", ascending=False, ignore_index=True)


def all_steps(db: duckdb.DuckDBPyConnection, min_share: float = 0.01) -> dict[str, dict]:
    """The steps of every category for the interactive map. Very rare steps are left out."""
    found = {}
    for (category,) in db.execute(
        "SELECT category_code FROM items GROUP BY 1 ORDER BY count(*) DESC"
    ).fetchall():
        frame, left_out = load_log(db, category)
        n_items = int(frame["case:concept:name"].nunique())
        graph = step_graph(frame)
        found[category] = {
            "n_items": n_items,
            "n_left_out": left_out,
            "steps": [
                {
                    "source": row.source, "target": row.target, "n": int(row.n),
                    "share": round(row.n / n_items, 4), "median_days": round(row.median_days, 2),
                }
                for row in graph[graph["n"] >= min_share * n_items].itertuples()
            ],
        }  # fmt: skip
    return found
