from __future__ import annotations

import json
import re
import sqlite3
import warnings
from contextlib import closing

import pytest

from evals.extra import FILE
from evals.scoring import score
from mining import order_view as o


@pytest.fixture(scope="module")
def ocel(mini_db, tmp_path_factory):
    path = tmp_path_factory.mktemp("ocel") / "mini.sqlite"
    o.write_ocel(mini_db, path)
    return path


def test_both_views_have_the_same_items(mini_db, ocel):
    counts = o.count_file(ocel)
    items, orders, vendors = mini_db.execute(
        "SELECT count(*), count(DISTINCT order_id), count(DISTINCT vendor) FROM items"
    ).fetchone()
    assert (counts["items"], counts["orders"], counts["vendors"]) == (items, orders, vendors)
    assert counts["events"] == mini_db.execute("SELECT count(*) FROM actions").fetchone()[0]


def test_pm4py_reads_the_file(ocel):
    import pm4py

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        log = pm4py.read_ocel2_sqlite(str(ocel))
    counts = o.count_file(ocel)
    assert len(log.events) == counts["events"]
    assert set(log.objects["ocel:type"]) == {"order", "item", "vendor"}
    assert len(log.objects) == counts["items"] + counts["orders"] + counts["vendors"]
    assert log.events["ocel:timestamp"].notna().all()


def test_no_user_id_is_in_the_file(mini_db, ocel):
    users = {
        r[0] for r in mini_db.execute("SELECT DISTINCT user_id FROM events").fetchall() if r[0]
    }
    with closing(sqlite3.connect(ocel)) as db:
        dump = "\n".join(db.iterdump())
    assert users and not any(re.search(rf"'{re.escape(u)}'", dump) for u in users)


def test_table_names():
    assert o.table_name("SRM: In Transfer to Execution Syst.") == "SRM:InTransferToExecutionSyst."
    assert o.table_name("Clear Invoice") == "ClearInvoice"


@pytest.mark.full_data
def test_the_stored_numbers_match_the_database_and_the_published_version(full_db):
    found = json.loads(o.RESULTS.read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(o.two_views(full_db)))
    assert {key: found[key] for key in fresh} == fresh
    published = found["published"]
    assert published["objects"]["POItem"] == found["file"]["items"] == found["n_items"]
    assert published["objects"]["PO"] == found["file"]["orders"]
    assert published["same_events_per_step"]


def test_the_extra_questions_can_be_scored():
    rows = [json.loads(line) for line in FILE.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 20 and len({row["question"] for row in rows}) == 20
    for row in rows:
        if row["expected"]["kind"] == "refuse":
            assert score(row, {"status": "refused", "text": "No."}).correct
            continue
        value = row["expected"]["values"][0]
        share = re.search(r"share|Anteil", row["question"])
        shown = f"It is {100 * value:.1f}%." if share else f"It is {value:.1f}."
        assert score(row, {"status": "answered", "text": shown}).correct, row["question"]
        assert not score(row, {"status": "answered", "text": "It is 987654."}).correct
