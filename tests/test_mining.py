from __future__ import annotations

from metrics.library import rule_violation
from mining.discover import discover, load_log, step_graph, variant_log
from mining.rules import RULES, check_rules


def test_each_category_has_its_own_rules():
    assert {rule.category for rule in RULES} == {
        "3way_before", "3way_after", "2way", "consignment",
    }  # fmt: skip
    assert len({rule.code for rule in RULES}) == len(RULES)


def test_rules_on_the_mini_log(mini_db):
    found = {row["rule"]: row for row in check_rules(mini_db)}
    assert found["before-1"]["examples"] == ["4004_00010"]
    assert (found["before-1"]["n_broken"], found["before-1"]["n_items"]) == (1, 5)
    assert found["after-1"]["n_broken"] == 0
    assert found["2way-1"]["n_items"] == 1  # judged, although it never had a receipt
    assert (found["consignment-1"]["n_items"], found["consignment-1"]["n_broken"]) == (1, 0)


def test_rules_and_metric_agree(mini_db):
    broken = sum(
        row["n_broken"] for row in check_rules(mini_db) if row["rule"] in ("before-1", "after-2")
    )
    assert broken == rule_violation(mini_db).values["n_violations"]


def test_long_items_are_left_out_and_counted(mini_db):
    frame, left_out = load_log(mini_db, "3way_before", max_events=5)
    assert left_out == 1  # item 4 has six events
    assert frame["case:concept:name"].nunique() == 6


def test_paths_keep_the_recorded_order(mini_db):
    frame, _ = load_log(mini_db, "2way")
    assert variant_log(frame) == {
        ("Create Purchase Order Item", "Record Invoice Receipt", "Clear Invoice"): 1
    }
    graph = step_graph(frame)
    assert graph["n"].tolist() == [1, 1]
    assert graph.loc[graph["target"] == "Clear Invoice", "median_days"].item() == 10


def test_discovery_fits_a_simple_log(mini_db):
    frame, left_out = load_log(mini_db, "2way")
    numbers, _ = discover(frame, "2way", left_out)
    assert (numbers.fitness, numbers.share_fitting) == (1, 1)
    assert (numbers.n_used, numbers.n_transitions) == (1, 3)
