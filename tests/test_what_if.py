from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from agent.graph import find_problems
from mining import what_if as w


def items(n=400, seed=1):
    rng = np.random.default_rng(seed)
    booked = np.sort(rng.uniform(0, 60, n))
    blocked = rng.random(n) < 0.3
    ready = booked + np.where(blocked, rng.uniform(0, 30, n), 0)
    cleared = np.ceil((ready + rng.uniform(5, 40, n)) / 7) * 7 + 3.5
    return pd.DataFrame(
        {"vendor": [f"v{i % 9}" for i in range(n)], "category": "c", "blocked": blocked,
         "vendor_date": booked - rng.uniform(0, 5, n), "booked": booked, "released": ready,
         "cleared": cleared, "ready": ready}
    )  # fmt: skip


@pytest.mark.parametrize("second_run", [False, True])
def test_the_simulation_matches_the_formula(second_run):
    rng = np.random.default_rng(3)
    payable, hours = rng.uniform(0, 90, 500), rng.integers(0, 168, 500)
    every = 3.5 if second_run else 7.0
    phase = hours / 24
    expected = payable + (phase - payable) % every
    found = w.simulate(payable, hours / 24, second_run)
    assert np.allclose(found, expected, atol=1e-6)


def test_an_item_that_is_payable_exactly_at_the_run_is_cleared_in_it():
    assert w.simulate(np.array([3.0, 10.0]), np.array([3.0, 3.0]), False).tolist() == [3.0, 10.0]


@pytest.mark.parametrize("term", w.TERMS)
def test_a_donor_replays_its_own_history(term):
    """An item that is its own donor must be cleared in the run that really cleared it."""
    real = items()
    donors = w.learn(real, term, np.random.default_rng(5))
    days = w.replay(real, donors, np.arange(len(real)), term, False, False)
    assert np.allclose(days, real["cleared"] - real["booked"], atol=1e-6)


def test_a_change_never_makes_an_item_slower():
    real, rng = items(), np.random.default_rng(5)
    donors = w.learn(real, 30, rng)
    chosen = w.match(real, donors, rng)
    days = {name: w.replay(real, donors, chosen, 30, **rule) for name, rule in w.CHANGES.items()}
    for name in ("two_runs", "block_limit", "both"):
        assert (days[name] <= days["unchanged"] + 1e-6).all()
    assert (days["both"] <= days["block_limit"] + 1e-6).all()
    free = ~real["blocked"].to_numpy()
    assert np.allclose(days["block_limit"][free], days["unchanged"][free])


def test_donors_come_from_the_same_vendor():
    real = items()
    chosen = w.match(real, real, np.random.default_rng(0))
    assert (real["vendor"].to_numpy()[chosen] == real["vendor"].to_numpy()).all()
    stranger = real.head(3).assign(vendor="new", category="other")
    assert (w.match(stranger, real, np.random.default_rng(0)) >= 0).all()


def test_the_stored_study_was_accepted():
    study = json.loads(w.RESULTS.read_text(encoding="utf-8"))
    assert study["accepted"]
    assert all(row["largest_error"] <= w.TOLERANCE for row in study["scenarios"])
    for found in study["ranges"].values():
        assert found["from_days"] < found["to_days"]


@pytest.mark.full_data
def test_unchanged_rules_reproduce_the_real_months(full_db, monkeypatch):
    monkeypatch.setattr(w, "REPEATS", 1)
    monkeypatch.setattr(w, "TERMS", (60,))
    found = w.study(w.load(full_db, w.FIT), w.load(full_db, w.CHECK))
    assert found["accepted"]


def test_an_answer_needs_the_range():
    values = {"from_days": 1.0, "to_days": 2.0, "scenarios": [{"term_days": 30, "days_saved": 1.5}]}
    result = {"whatif-3fa1c2": {"tool": "what_if", "arguments": {}, "filters": {},
                                "assumptions": [],
                                "verified": True, "values": values}}  # fmt: skip
    one = "It saves {{whatif-3fa1c2.scenarios.30.days_saved}} days."
    both = "It saves {{whatif-3fa1c2.from_days}} to {{whatif-3fa1c2.to_days}} days."
    assert "range" in find_problems(one, "?", "fact", result)[0]
    assert find_problems(both, "?", "fact", result) == []
