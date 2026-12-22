"""What would change with a second payment run, or with a limit for releasing payment blocks?

    uv run python -m mining.what_if

A small simulation replays real order items. An item can be cleared once its invoice is booked and
any payment block is released, not before its assumed due date, and only when a payment run comes.

The log does not show due dates or why an invoice waited. So every simulated item borrows this from
a "donor": a random item of the same vendor from January to April. The donor says on which weekday
the vendor's run happens, and how long the item waited for reasons that no rule here can change.

Three assumed payment terms give three scenarios. The truth is probably between them.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from pipeline.build import DATABASE, LIMITS

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results" / "what_if.json"
WEEK = 7.0
TERMS = (30, 60, 90)  # assumed days from the vendor's invoice date
BLOCK_LIMIT = 2.0  # days from booking to releasing the block
CHANGES = {
    "unchanged": {"second_run": False, "block_limit": False},
    "two_runs": {"second_run": True, "block_limit": False},
    "block_limit": {"second_run": False, "block_limit": True},
    "both": {"second_run": True, "block_limit": True},
}
FIT = ("2018-01-01", "2018-05-01")
CHECK = ("2018-05-01", "2018-07-01")
REPEATS = 5
DRAWS = 1_000
TOLERANCE = 0.10

ITEMS = """
SELECT item_id, vendor, category_code AS category, blocked,
       (epoch(vendor_invoice) - epoch(DATE '2018-01-01')) / 86400 AS vendor_date,
       (epoch(invoice) - epoch(DATE '2018-01-01')) / 86400 AS booked,
       (epoch(block_removed) - epoch(DATE '2018-01-01')) / 86400 AS released,
       (epoch(clearing) - epoch(DATE '2018-01-01')) / 86400 AS cleared
FROM milestones JOIN items USING (item_id)
WHERE n_invoices = 1 AND n_clearings = 1 AND NOT bad_date AND vendor_invoice IS NOT NULL
  AND clearing >= invoice AND invoice >= $1::DATE AND invoice < $2::DATE
ORDER BY item_id"""


def load(db: duckdb.DuckDBPyConnection, period: tuple[str, str]) -> pd.DataFrame:
    items = db.execute(ITEMS, list(period)).df()
    # A block that was released after clearing did not hold this item back.
    waits = items["released"].notna() & (items["released"] <= items["cleared"])
    items["released"] = items["released"].where(waits, items["booked"])
    items["ready"] = np.maximum(items["booked"], items["released"])
    return items


def learn(donors: pd.DataFrame, term: float, rng: np.random.Generator) -> pd.DataFrame:
    """Split each donor's wait into a due date, a remaining delay and the wait for the run."""
    ready, cleared = donors["ready"].to_numpy(), donors["cleared"].to_numpy()
    vendor_date = donors["vendor_date"].to_numpy()
    # Cleared before the assumed term: this vendor is paid early, so its own habit is the term.
    early = np.maximum(ready, vendor_date + term) > cleared
    possible = np.where(early, ready, np.maximum(ready, vendor_date + term))
    # The item became payable at an unknown moment after the previous weekly run.
    first = np.maximum(possible, cleared - WEEK)
    payable = first + rng.random(len(donors)) * (cleared - first)
    return pd.DataFrame(
        {
            "vendor": donors["vendor"], "category": donors["category"], "early": early,
            "term": np.where(early, payable - vendor_date, term),
            "delay": np.where(early, 0.0, payable - possible),
            "run": cleared % WEEK,
        }
    )  # fmt: skip


def match(items: pd.DataFrame, donors: pd.DataFrame, rng: np.random.Generator) -> np.ndarray:
    """A random donor per item: same vendor if it has at least five, else the same category."""
    chosen = np.full(len(items), -1)
    for column, least in (("vendor", 5), ("category", 1)):
        groups = donors.groupby(column).indices
        for name, rows in items.groupby(column).indices.items():
            rows = rows[chosen[rows] < 0]
            pool = groups.get(name, [])
            if len(rows) and len(pool) >= least:
                chosen[rows] = rng.choice(pool, len(rows))
    if (chosen < 0).any():
        rows = np.flatnonzero(chosen < 0)
        chosen[rows] = rng.integers(0, len(donors), len(rows))
    return chosen


def simulate(payable: np.ndarray, run: np.ndarray, second_run: bool) -> np.ndarray:
    """Clearing times. Payment runs are events, and each run clears everything that is payable."""
    import simpy  # only the simulation needs it, not the app that shows its results

    env = simpy.Environment()
    cleared = np.empty(len(payable))
    minutes = np.round(run * 24).astype(int) % 168  # runs at the same hour share one event
    waiting: dict[int, simpy.Event] = {}

    def payment_run(hour: int, every: float, first: float):
        if first > 0:
            yield env.timeout(first)
        while True:
            # Items that become payable at this very moment still make this run.
            yield env.timeout(0)
            waiting.pop(hour).succeed()
            waiting[hour] = env.event()
            yield env.timeout(every)

    def item(number: int, hour: int):
        yield env.timeout(payable[number])
        yield waiting[hour]
        cleared[number] = env.now

    every = WEEK / 2 if second_run else WEEK
    done = [env.process(item(i, int(hour))) for i, hour in enumerate(minutes)]
    for hour in np.unique(minutes):
        waiting[int(hour)] = env.event()
        env.process(payment_run(int(hour), every, (hour / 24) % every))
    env.run(env.all_of(done))
    return cleared


def replay(
    items: pd.DataFrame, donors: pd.DataFrame, chosen: np.ndarray, term: float,
    second_run: bool, block_limit: bool,
) -> np.ndarray:  # fmt: skip
    """Days from booking to clearing for every item under one rule."""
    booked, vendor_date = items["booked"].to_numpy(), items["vendor_date"].to_numpy()
    ready = items["ready"].to_numpy()
    if block_limit:
        ready = np.minimum(ready, booked + BLOCK_LIMIT)
    donor = donors.iloc[chosen]
    due = vendor_date + donor["term"].to_numpy()
    payable = np.maximum(ready, due) + donor["delay"].to_numpy()
    return simulate(payable, donor["run"].to_numpy(), second_run) - booked


def vendor_interval(saved: np.ndarray, vendors: pd.Series, rng) -> tuple[float, float]:
    """95% interval of the mean, from drawing whole vendors again."""
    table = pd.DataFrame({"saved": saved, "vendor": vendors.to_numpy()})
    sums = table.groupby("vendor")["saved"].agg(["sum", "size"]).to_numpy()
    picks = rng.integers(0, len(sums), (DRAWS, len(sums)))
    totals = sums[picks].sum(axis=1)
    low, high = np.quantile(totals[:, 0] / totals[:, 1], [0.025, 0.975])
    return float(low), float(high)


def summary(days: np.ndarray) -> dict[str, float]:
    return {
        "median_days": float(np.median(days)),
        "p90_days": float(np.quantile(days, 0.9)),
        "mean_days": float(np.mean(days)),
    }


def study(fit: pd.DataFrame, check: pd.DataFrame, seed: int = 2019) -> dict:
    real = summary((check["cleared"] - check["booked"]).to_numpy())
    scenarios = []
    for term in TERMS:
        runs = {name: [] for name in CHANGES}
        for repeat in range(REPEATS):
            rng = np.random.default_rng([seed, term, repeat])
            donors = learn(fit, term, rng)
            chosen = match(check, donors, rng)
            for name, rule in CHANGES.items():
                runs[name].append(replay(check, donors, chosen, term, **rule))
        days = {name: np.mean(found, axis=0) for name, found in runs.items()}
        same = {
            key: float(np.mean([summary(run)[key] for run in runs["unchanged"]])) for key in real
        }
        row = {
            "term_days": term,
            "share_cleared_before_term": float(donors["early"].mean()),
            "unchanged": same,
            "largest_error": max(
                abs(same[key] / real[key] - 1) for key in ("median_days", "p90_days")
            ),
            "changes": {},
        }
        for name in CHANGES:
            if name == "unchanged":
                continue
            saved = days["unchanged"] - days[name]
            low, high = vendor_interval(saved, check["vendor"], np.random.default_rng(seed))
            row["changes"][name] = {
                "days_saved": float(saved.mean()),
                "low": low,
                "high": high,
                "days_saved_blocked_items": float(saved[check["blocked"].to_numpy()].mean()),
            }
        row["accepted"] = row["largest_error"] <= TOLERANCE
        scenarios.append(row)
    ranges = {
        name: {
            "from_days": min(s["changes"][name]["low"] for s in scenarios),
            "to_days": max(s["changes"][name]["high"] for s in scenarios),
        }
        for name in CHANGES
        if name != "unchanged"
    }
    return {
        "fitted_on": {"from": FIT[0], "before": FIT[1], "n_items": len(fit)},
        "checked_on": {"from": CHECK[0], "before": CHECK[1], "n_items": len(check)},
        "share_blocked": float(check["blocked"].mean()),
        "real": real,
        "accepted": all(s["accepted"] for s in scenarios),
        "scenarios": scenarios,
        "ranges": ranges,
    }


def main() -> None:
    with duckdb.connect(str(DATABASE), read_only=True, config=LIMITS) as db:
        fit, check = load(db, FIT), load(db, CHECK)
    found = study(fit, check)
    RESULTS.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("real", found["real"], "accepted", found["accepted"])
    for row in found["scenarios"]:
        print(row["term_days"], row["unchanged"], f"error {row['largest_error']:.1%}")
        for name, change in row["changes"].items():
            print(f"   {name:12}", {k: round(v, 2) for k, v in change.items()})


if __name__ == "__main__":
    main()
