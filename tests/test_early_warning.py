"""The most important rule: nothing in a prediction may come from the future."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
import pytest

from early_warning import model as m
from early_warning.table import (
    FEATURES,
    FIRST_MONDAY,
    MIN_LEAD,
    NEVER,
    add_deadlines,
    build,
    load,
    snapshot,
    split_steps,
)  # fmt: skip
from pipeline.build import LIMITS

END = 382.0


@pytest.fixture(scope="module")
def world():
    """Invoices of 40 vendors with their own habits. Some vendors get stuck more often."""
    rng = np.random.default_rng(7)
    n = 6_000
    vendor = rng.integers(0, 40, n)
    booked = np.sort(rng.uniform(1, 360, n))
    vendor_date = booked - rng.uniform(0, 10, n)
    slow = rng.random(n) < 0.05 + 0.5 * (vendor % 4 == 0)
    cleared = np.maximum(vendor_date + 20 + vendor % 7 + rng.normal(0, 2, n), booked)
    cleared = cleared + np.where(slow, rng.uniform(18, 50, n), 0)
    invoices = pd.DataFrame(
        {"order_id": [f"o{i}" for i in range(n)], "vendor": [f"v{v}" for v in vendor],
         "booked": booked, "category": "3way_before", "spend_area": "Sales",
         "vendor_date": vendor_date, "n_items": 1, "value": rng.random(n),
         "cleared": np.where(cleared < END, cleared, NEVER)}
    )  # fmt: skip
    steps = pd.DataFrame(
        {"order_id": invoices["order_id"], "happened": booked - 3,
         "activity": "Record Goods Receipt"}
    ).sort_values("happened")  # fmt: skip
    return invoices, steps


@pytest.fixture(scope="module")
def rows(world):
    return build(*world, END)[1]


def test_changing_the_future_never_changes_a_past_prediction(world):
    invoices, steps = world
    monday = 210.0
    changed = invoices.copy()
    later = changed["cleared"] >= monday
    changed.loc[later, "cleared"] = np.random.default_rng(1).uniform(monday, 900, later.sum())
    changed = changed[(changed["booked"] < monday) | (changed.index % 2 == 0)]
    more = steps.copy()
    more.loc[more["happened"] >= monday, "activity"] = "Change Price"

    def look(data, events):
        table = add_deadlines(data, END)
        found = snapshot(table, split_steps(events), monday)
        order = found["row"].map(table["order_id"])
        return found.assign(order=order.to_numpy()).set_index("order")[FEATURES]

    before, after = look(invoices, steps), look(changed, more)
    assert len(before) > 100
    pd.testing.assert_frame_equal(before, after)


def test_training_uses_only_results_that_are_known(rows):
    for monday in (203.0, 280.0):
        known = m.known_by(rows, monday)
        assert (known["deadline"] < monday).all() and (known["monday"] < monday).all()
    assert not set(m.tuning(rows).index) & set(m.closed(rows).index)
    assert (m.tuning(rows)["deadline"] < m.TEST_FROM).all()


def test_every_warning_leaves_time_to_act(rows):
    assert rows["days_to_deadline"].min() >= MIN_LEAD
    assert rows["monday"].min() >= FIRST_MONDAY


def test_the_deadline_follows_the_definition(world):
    table = add_deadlines(world[0], END)
    base = np.maximum(table["vendor_date"] + table["usual"], table["booked"])
    assert np.allclose(table["deadline"], base + 14)
    assert (table["stuck"] == (table["cleared"] > table["deadline"])).all()


def test_the_model_learns_a_real_pattern_and_shuffled_labels_give_chance(rows):
    test = rows[rows["monday"].isin([252.0, 280.0]) & rows["judged"]]
    real = m.walk_forward(rows, test, m.boosted)
    assert m.top_tenth(test, real) > 2 * test["stuck"].mean()

    mixed = rows.assign(stuck=np.random.default_rng(3).permutation(rows["stuck"]))
    tops = [
        m.top_tenth(test, m.walk_forward(mixed, test, lambda d, s=s: m.boosted(d, s)))
        for s in range(5)
    ]
    # With features of real vendors, a shuffled model can still lean either way by accident.
    noise = [m.top_tenth(test, np.random.default_rng(s).random(len(test))) for s in range(200)]
    assert np.mean(tops) < np.quantile(noise, 0.5) + 4 * np.std(noise)


def test_training_and_loading_twice_give_the_same_result(rows, mini_db_path):
    test = rows[rows["monday"] == 280.0]
    first, second = (m.walk_forward(rows, test, m.boosted) for _ in range(2))
    assert np.array_equal(first, second)
    with duckdb.connect(str(mini_db_path), read_only=True, config=LIMITS) as db:
        for one, two in zip(load(db), load(db), strict=True):
            pd.testing.assert_frame_equal(one, two)


def test_user_ids_are_never_a_feature():
    assert not any("user" in name for name in FEATURES)


def test_one_vendor_cannot_fill_the_list():
    rows = pd.DataFrame({"monday": 0.0, "vendor": ["a"] * 80 + ["b"] * 80 + list("cdefghijkl"),
                         "stuck": True})  # fmt: skip
    chosen = m.pick_list(rows, np.r_[np.ones(80), np.full(80, 0.9), np.full(10, 0.1)])
    assert chosen["vendor"].value_counts().max() == m.PER_VENDOR
    assert len(chosen) == 20


def test_calibration_groups():
    probability = np.r_[np.full(100, 0.05), np.full(100, 0.95)]
    groups = m.calibration(probability, np.r_[np.zeros(100), np.ones(100)])
    assert [(g["happened"], g["n"]) for g in groups] == [(0, 100), (1, 100)]


def test_reasons_match_the_shap_values(rows):
    from early_warning.run import explain, top_reasons

    model = m.boosted(m.known_by(rows, 252.0))
    week = rows[rows["monday"] == 252.0].head(20)
    effects = explain(model, week)
    raw = model.booster_.predict(
        week[FEATURES], raw_score=True
    )  # fmt: skip
    base = raw - effects.sum(axis=1)
    assert np.allclose(base, base[0], atol=1e-6)  # the effects add up to the score
    for (_, row), effect in zip(week.iterrows(), effects, strict=True):
        for reason in top_reasons(row, effect):
            assert reason["effect"] == pytest.approx(
                effect[FEATURES.index(reason["fact"])], abs=1e-4
            )
            assert reason["effect"] >= 0


def test_the_lists_do_not_reveal_results(rows, world):
    from early_warning.run import warning_lists

    few = rows[(rows["monday"] < m.TEST_FROM) | (rows["monday"] == 280.0)]
    (week,) = warning_lists(few, add_deadlines(world[0], END))
    assert week["monday"] == "2018-10-08"
    for method in ("rule", "model"):
        assert 0 < len(week[method]) <= m.LIST_SIZE
        assert not {"stuck", "cleared", "judged"} & set(week[method][0])
    left = [entry["days_left"] for entry in week["rule"]]
    assert left == sorted(left)


def test_the_model_card_matches_the_results():
    from early_warning.report import CARD, render

    assert CARD.read_text(encoding="utf-8") == render()
