"""From a difference between two groups to a careful statement about its cause.

1. Simple gap: the difference between the two averages.
2. Like-for-like gap: the difference inside the same vendor and month, weighted by the number of
   items in the group of interest. The interval resamples whole vendors, because invoices of one
   vendor are not independent of each other.
3. Verdict: a plain word that follows from the interval by a fixed rule.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

MIN_PER_CELL = 3
DRAWS = 4_000


@dataclass(frozen=True)
class Comparison:
    simple_gap: float
    like_for_like_gap: float | None
    low: float | None
    high: float | None
    verdict: str
    n_group: int
    n_other: int
    n_group_compared: int
    n_vendors_compared: int
    top_vendor_weight: float | None
    gap_without_top_vendors: float | None


def verdict(gap: float | None, low: float | None, high: float | None) -> str:
    """strong: the end of the interval closest to zero is still a third of the gap or more."""
    if gap is None or low is None or high is None:
        return "not comparable"
    if low <= 0 <= high:
        return "no clear effect"
    return "strong" if min(abs(low), abs(high)) >= abs(gap) / 3 else "uncertain"


def compare(
    frame: pd.DataFrame, seed: int = 2019, draws: int = DRAWS, leave_out: int = 3
) -> Comparison:
    """`frame` needs the columns in_group (bool), days, vendor and month, one row per item."""
    group = frame["in_group"].to_numpy(bool)
    if not group.any() or group.all():
        raise ValueError("both groups need at least one item")
    days = frame["days"].to_numpy(float)
    simple = float(days[group].mean() - days[~group].mean())

    cells = (
        frame.groupby(["vendor", "month", "in_group"], observed=True)["days"]
        .agg(["mean", "size"])
        .unstack("in_group")
        .dropna()
    )
    cells = cells[(cells["size"] >= MIN_PER_CELL).all(axis=1)]
    base = {
        "simple_gap": simple,
        "n_group": int(group.sum()),
        "n_other": int((~group).sum()),
        "n_group_compared": 0,
        "n_vendors_compared": 0,
    }
    if cells.empty:
        return Comparison(
            **base,
            like_for_like_gap=None,
            low=None,
            high=None,
            verdict="not comparable",
            top_vendor_weight=None,
            gap_without_top_vendors=None,
        )

    weight = cells[("size", True)]
    parts = pd.DataFrame(
        {"sum": (cells[("mean", True)] - cells[("mean", False)]) * weight, "weight": weight}
    )
    vendors = parts.groupby(level="vendor", observed=True).sum()
    vendors = vendors.sort_values("weight", ascending=False, kind="stable")
    sums, weights = vendors["sum"].to_numpy(), vendors["weight"].to_numpy(float)
    gap = float(sums.sum() / weights.sum())

    n, low, high = len(vendors), None, None
    if n >= 5:  # fewer vendors cannot carry an interval
        rng = np.random.default_rng(seed)
        picks = rng.multinomial(n, np.full(n, 1 / n), size=draws)
        low, high = np.quantile((picks @ sums) / (picks @ weights), [0.025, 0.975]).tolist()
    rest = slice(leave_out, None)
    return Comparison(
        **base | {"n_group_compared": int(weights.sum()), "n_vendors_compared": n},
        like_for_like_gap=gap,
        low=low,
        high=high,
        verdict=verdict(gap, low, high),
        top_vendor_weight=float(weights[0] / weights.sum()),
        gap_without_top_vendors=(
            float(sums[rest].sum() / weights[rest].sum()) if n > leave_out else None
        ),
    )
