from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from metrics.compare import compare, verdict


def world(effect: float, seed: int = 1, vendors: int = 60, per_cell: int = 12) -> pd.DataFrame:
    """Slow vendors get blocked more often, so the simple gap is always misleading."""
    rng = np.random.default_rng(seed)
    rows = []
    for vendor in range(vendors):
        slow = vendor / vendors
        for month in range(4):
            blocked = rng.random(per_cell) < 0.15 + 0.7 * slow
            days = 20 + 40 * slow + 2 * month + effect * blocked + rng.normal(0, 4, per_cell)
            rows.append(
                pd.DataFrame({"in_group": blocked, "days": days, "vendor": vendor, "month": month})
            )
    return pd.concat(rows, ignore_index=True)


def test_a_known_effect_is_found_and_the_simple_gap_is_not():
    result = compare(world(effect=5))
    assert result.simple_gap > 12
    assert result.like_for_like_gap == pytest.approx(5, abs=0.8)
    assert result.low < 5 < result.high
    assert result.verdict == "strong"


def test_no_effect_gives_no_clear_effect():
    result = compare(world(effect=0))
    assert result.simple_gap > 8
    assert result.like_for_like_gap == pytest.approx(0, abs=0.8)


def test_the_interval_covers_the_truth_about_95_percent_of_the_time():
    results = [compare(world(0, seed=s, vendors=40), draws=500) for s in range(100)]
    covered = np.mean([r.low <= 0 <= r.high for r in results])
    assert 0.88 <= covered <= 1


def test_the_result_is_repeatable():
    frame = world(2)
    assert compare(frame) == compare(frame)


def test_no_shared_cells_is_said_openly():
    frame = pd.DataFrame(
        {"in_group": [True] * 4 + [False] * 4, "days": 1.0, "vendor": list("aaaabbbb"), "month": 1}
    )
    assert compare(frame).verdict == "not comparable"
    with pytest.raises(ValueError):
        compare(frame[frame["in_group"]])


@pytest.mark.parametrize(
    ("gap", "low", "high", "word"),
    [
        (2.9, 0.1, 6.4, "uncertain"),
        (3.0, 2.0, 4.0, "strong"),
        (-3.0, -4.0, -2.0, "strong"),
        (1.0, -1.0, 3.0, "no clear effect"),
        (None, None, None, "not comparable"),
    ],
)
def test_the_verdict_follows_the_interval(gap, low, high, word):
    assert verdict(gap, low, high) == word
