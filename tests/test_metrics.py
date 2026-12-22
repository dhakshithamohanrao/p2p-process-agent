"""Every expected value here was worked out by hand from tests/mini_log.py."""

from __future__ import annotations

import pytest

from metrics import library as lib
from metrics.library import Filters


def test_waiting_time_uses_one_value_per_item(mini_db):
    # Items 1, 2, 3, 5, 7, 8 wait 10, 10, 30, 20, 10, 10 days. Item 4 has two invoices.
    values = lib.waiting_time(mini_db, "invoice", "clearing").values
    assert values["median_days"] == 10
    assert values["mean_days"] == 15
    assert (values["n_items"], values["n_left_out"]) == (6, 1)


def test_the_joining_trap(mini_db):
    # Joining every invoice of item 4 with every clearing gives 10, 60, -40 and 10 days.
    joined = mini_db.execute(
        """SELECT avg(date_diff('day', i.time_local, c.time_local)), count(*)
        FROM events i JOIN events c USING (item_id)
        WHERE i.activity = 'Record Invoice Receipt' AND c.activity = 'Clear Invoice'
          AND item_id = '4003_00010'"""
    ).fetchone()
    assert joined == (10, 4)
    only_item_4 = lib.waiting_time(mini_db, "invoice", "clearing", Filters(vendor="v2")).values
    assert (only_item_4["n_items"], only_item_4["n_left_out"]) == (1, 1)


def test_filters_and_months(mini_db):
    wait = lib.waiting_time(mini_db, "receipt", "invoice", Filters(category="3way_before"))
    assert wait.values["n_items"] == 4  # items 1, 2, 3 and 6: 5, 5, 1 and 1 days
    assert wait.values["median_days"] == 3
    assert wait.filters == {"category": "3way_before"}
    june = Filters(month_from="2018-06-01", month_to="2018-06-01")
    assert lib.rework(mini_db, june).values["n_items"] == 1


def test_an_empty_selection_is_not_an_error(mini_db):
    values = lib.waiting_time(mini_db, "invoice", "clearing", Filters(vendor="nobody")).values
    assert (values["median_days"], values["n_items"]) == (None, 0)
    late = lib.assumed_lateness(mini_db, 30, Filters(vendor="nobody")).values
    assert late["share_late"] is None


@pytest.mark.parametrize(
    "call",
    [
        lambda db: lib.waiting_time(db, "clearing", "invoice"),
        lambda db: lib.waiting_time(db, "invoice", "receipt"),
        lambda db: lib.waiting_time(db, "invoice", "invoice; DROP TABLE items"),
        lambda db: lib.assumed_lateness(db, -1),
        lambda db: lib.top_variants(db, 0),
        lambda db: lib.compare_groups(db, "user_id"),
        lambda db: lib.rework(db, Filters(category="4way")),
    ],
)
def test_bad_requests_are_refused(mini_db, call):
    with pytest.raises(ValueError):
        call(mini_db)


def test_completion_by_month(mini_db):
    months = {row["month"]: row for row in lib.completion(mini_db).values["months"]}
    assert months["2018-01"]["share_cleared"] == 1
    assert (months["2018-12"]["n_items"], months["2018-12"]["n_cleared"]) == (1, 0)


def test_lateness_states_its_term_and_ignores_young_orders(mini_db):
    # Only item 1 has a vendor invoice date: 12 Jan 23:59, cleared 25 Jan 10:00.
    late = lib.assumed_lateness(mini_db, 10)
    assert (late.values["n_late"], late.values["n_items"]) == (1, 1)
    assert lib.assumed_lateness(mini_db, 30).values["n_late"] == 0
    assert "10 days" in late.assumptions[0]


def test_young_open_orders_never_count_as_late(tmp_path):
    import duckdb

    from pipeline.build import LIMITS, build
    from tests.mini_log import CL, IR, PO, VI, write_log

    def item(order, invoice, *rest):
        first = [(PO, "2018-01-02T09:00", "user_001"), (VI, f"{invoice}T22:59", "NONE")]
        return (order, "00010", "v1", "before", [*first, *rest])

    log = write_log(
        tmp_path / "log.xes",
        [
            item("1", "2018-01-10", (CL, "2018-12-31T09:00", "user_004")),  # late, ends the log
            item("2", "2018-06-01", (IR, "2018-06-03T09:00", "user_003")),  # open and overdue
            item("3", "2018-12-20", (IR, "2018-12-21T09:00", "user_003")),  # open and young
        ],
    )
    build(log, tmp_path / "young.duckdb", workers=1)
    with duckdb.connect(str(tmp_path / "young.duckdb"), read_only=True, config=LIMITS) as db:
        values = lib.assumed_lateness(db, 30).values
    assert (values["n_items"], values["n_late"], values["n_undecided"]) == (2, 2, 1)


def test_rework_does_not_count_partial_deliveries(mini_db):
    values = lib.rework(mini_db).values
    assert (values["n_rework"], values["n_repeated_receipts"], values["n_items"]) == (1, 1, 10)


def test_rule_violation_skips_2way_and_consignment(mini_db):
    values = lib.rule_violation(mini_db).values
    assert values["examples"] == ["4004_00010"]
    assert (values["n_violations"], values["n_items"]) == (1, 6)


def test_automation_hides_small_groups_and_unknown_users(mini_db):
    activities = [row["activity"] for row in lib.automation_share(mini_db).values["activities"]]
    assert "Vendor creates invoice" not in activities  # user NONE
    assert "Clear Invoice" not in activities  # one human user


def test_variants(mini_db):
    result = lib.top_variants(mini_db, 1).values
    assert result["n_variants"] == 9
    # Items 5 and 8 took the same path.
    top = result["variants"][0]
    assert (top["n_items"], top["share"]) == (2, 0.2)
    assert top["path"] == "Create Purchase Order Item > Record Invoice Receipt > Clear Invoice"


def test_weekday_counts_actions_and_events(mini_db):
    days = {row["weekday"]: row for row in lib.clearing_weekday(mini_db).values["days"]}
    # 25 January 2018 was a Thursday: two items cleared by one click.
    assert (days[4]["n_events"], days[4]["n_actions"]) == (2, 1)


def test_comparison_with_too_few_items_says_so(mini_db):
    # Item 3 is the only blocked one: 30 days, against 10, 10, 20, 10 and 10.
    values = lib.compare_groups(mini_db, "payment_block", "invoice", "clearing").values
    assert (values["simple_gap"], values["n_group"], values["n_other"]) == (18, 1, 5)
    assert (values["like_for_like_gap"], values["verdict"]) == (None, "not comparable")


@pytest.mark.full_data
def test_early_findings_of_the_blueprint(full_db):
    group = Filters(category="3way_before")
    assert lib.waiting_time(full_db, "invoice", "clearing", group).values[
        "median_days"
    ] == pytest.approx(43, abs=0.5)
    broken = lib.rule_violation(full_db, group).values
    assert (broken["n_violations"], broken["n_items"]) == (653, 173_504)
    shares = [lib.assumed_lateness(full_db, d).values["share_late"] for d in (30, 60, 90)]
    assert shares == pytest.approx([0.89, 0.55, 0.23], abs=0.03)
    block = lib.compare_groups(full_db, "payment_block").values
    assert block["simple_gap"] == pytest.approx(8.3, abs=0.6)
    assert block["like_for_like_gap"] == pytest.approx(2.9, abs=0.6)
