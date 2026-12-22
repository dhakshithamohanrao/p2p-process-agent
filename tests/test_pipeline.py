from __future__ import annotations

from datetime import datetime

import duckdb
import pytest

from data.download import SIZE, _segments, is_valid
from pipeline.build import LIMITS, build
from pipeline.checks import fingerprint, published_checks, rule_checks
from pipeline.xes_to_parquet import convert, piece_bounds
from tests.mini_log import ITEMS, write_log


def one(db, sql, *args):
    return db.execute(sql, list(args)).fetchone()


def test_every_item_and_event_is_read_once(mini_db):
    assert one(mini_db, "SELECT count(*) FROM items") == (len(ITEMS),)
    assert one(mini_db, "SELECT count(*) FROM events") == (sum(len(i[4]) for i in ITEMS),)


@pytest.mark.parametrize("piece", [50, 700, 3_000, 10_000_000])
def test_cutting_the_file_anywhere_loses_nothing(tmp_path, piece):
    log = write_log(tmp_path / "log.xes")
    bounds = piece_bounds(log, piece)
    raw = log.read_bytes()
    assert b"".join(raw[a:b] for a, b in bounds) == raw[raw.index(b"<trace>") :]
    items, events = convert(log, tmp_path / "out", workers=1, piece=piece)
    assert (items, events) == (len(ITEMS), sum(len(i[4]) for i in ITEMS))


def test_importing_twice_gives_the_same_database(tmp_path, mini_db):
    log = write_log(tmp_path / "log.xes")
    build(log, tmp_path / "again.duckdb", workers=1, piece=1_500)
    build(log, tmp_path / "again.duckdb", workers=1)
    with duckdb.connect(str(tmp_path / "again.duckdb"), read_only=True, config=LIMITS) as db:
        assert fingerprint(db) == fingerprint(mini_db)


def test_a_changed_row_changes_the_fingerprint(tmp_path, mini_db):
    build(write_log(tmp_path / "log.xes", ITEMS[:-1]), tmp_path / "other.duckdb", workers=1)
    with duckdb.connect(str(tmp_path / "other.duckdb"), read_only=True, config=LIMITS) as db:
        assert fingerprint(db) != fingerprint(mini_db)


def test_the_rules_hold(mini_db):
    assert [check for check in rule_checks(mini_db) if not check.ok] == []


def test_times_use_the_dutch_clock_in_winter_and_summer(mini_db):
    sql = "SELECT time_local FROM events WHERE item_id = ? AND activity = ?"
    winter = one(mini_db, sql, "4001_00010", "Vendor creates invoice")
    summer = one(mini_db, sql, "4007_00010", "Record Invoice Receipt")
    assert winter == (datetime(2018, 1, 12, 23, 59),)
    assert summer == (datetime(2018, 6, 10, 23, 30),)


def test_milestones_and_flags(mini_db):
    sql = "SELECT {} FROM milestones WHERE item_id = ?"
    waits = sql.format("receipt_to_invoice_days, invoice_to_clearing_days, one_of_each, blocked")
    assert one(mini_db, waits, "4001_00010") == (5, 10, True, False)
    assert one(mini_db, waits, "4002_00010") == (1, 30, True, True)
    flags = sql.format("cancelled, unfinished, bad_date, n_receipts")
    assert one(mini_db, flags, "4006_00010") == (True, False, False, 2)
    assert one(mini_db, flags, "4005_00010") == (False, True, False, 1)
    assert one(mini_db, flags, "4009_00010") == (True, True, True, 0)


def test_one_click_on_two_items_is_one_action(mini_db):
    sql = "SELECT n_items FROM actions WHERE order_id = '4001' AND activity = 'Clear Invoice'"
    assert mini_db.execute(sql).fetchall() == [(2,)]


def test_users_are_sorted_into_kinds(mini_db):
    rows = dict(mini_db.execute("SELECT DISTINCT user_id, user_kind FROM events").fetchall())
    assert (rows["NONE"], rows["batch_01"], rows["user_001"]) == ("unknown", "batch", "human")


def test_download_segments_cover_the_file_exactly():
    ranges = _segments(SIZE)
    assert ranges[0][0] == 0 and ranges[-1][1] == SIZE - 1
    assert all(b[0] == a[1] + 1 for a, b in zip(ranges, ranges[1:], strict=False))


def test_a_damaged_download_is_noticed(tmp_path):
    path = tmp_path / "file"
    path.write_bytes(b"hello")
    assert is_valid(path, 5, "5d41402abc4b2a76b9719d911017c592")
    path.write_bytes(b"hellO")
    assert not is_valid(path, 5, "5d41402abc4b2a76b9719d911017c592")
    assert not is_valid(tmp_path / "missing")


@pytest.mark.full_data
def test_published_totals(full_db):
    checks = published_checks(full_db) + rule_checks(full_db)
    assert [check for check in checks if not check.ok] == []
