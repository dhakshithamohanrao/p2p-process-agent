"""The order view: one event per action, linked to an order, its vendor and all its items.

    uv run python -m mining.order_view                      write the OCEL 2.0 file and the numbers
    uv run python -m mining.order_view --compare BPIC19.zip and compare with the published version

The log is flat: a click that books one invoice for 40 items appears as 40 events. OCEL 2.0 is the
standard for logs in which one event can touch several objects.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import zipfile
from collections import Counter
from contextlib import closing
from pathlib import Path

import duckdb

from pipeline.build import DATABASE, LIMITS, WORK

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results" / "order_view.json"
TARGET = WORK / "p2p_ocel.sqlite"
BATCH = 50_000

# One action: the same step on the same order at the same time by the same user.
LINKS = """
CREATE TEMP TABLE links AS
SELECT dense_rank() OVER (ORDER BY time_utc, order_id, activity, user_id) AS event,
       activity, time_utc, order_id, item_id
FROM events"""


def table_name(name: str) -> str:
    """The table of a type, named the way the OCEL 2.0 examples do: letters and digits only."""
    return "".join(part[:1].upper() + part[1:] for part in name.replace("-", " ").split())


def _copy(db, target: sqlite3.Connection, query: str, insert: str) -> None:
    rows = db.execute(query)
    while batch := rows.fetchmany(BATCH):
        target.executemany(insert, batch)


def write_ocel(db: duckdb.DuckDBPyConnection, path: Path) -> None:
    """The relational form of OCEL 2.0. User IDs are left out on purpose."""
    path.unlink(missing_ok=True)
    db.execute("DROP TABLE IF EXISTS links")
    db.execute(LINKS)
    found = db.execute("SELECT DISTINCT activity FROM links ORDER BY 1").fetchall()
    activities = [row[0] for row in found]
    with closing(sqlite3.connect(path)) as target, target:
        target.executescript(
            """
            PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF;
            CREATE TABLE event_map_type (ocel_type TEXT PRIMARY KEY, ocel_type_map TEXT);
            CREATE TABLE object_map_type (ocel_type TEXT PRIMARY KEY, ocel_type_map TEXT);
            CREATE TABLE event (ocel_id TEXT PRIMARY KEY, ocel_type TEXT);
            CREATE TABLE object (ocel_id TEXT PRIMARY KEY, ocel_type TEXT);
            CREATE TABLE event_object (ocel_event_id TEXT, ocel_object_id TEXT, ocel_qualifier TEXT,
                PRIMARY KEY (ocel_event_id, ocel_object_id, ocel_qualifier)) WITHOUT ROWID;
            CREATE TABLE object_object (ocel_source_id TEXT, ocel_target_id TEXT,
                ocel_qualifier TEXT,
                PRIMARY KEY (ocel_source_id, ocel_target_id, ocel_qualifier)) WITHOUT ROWID;
            CREATE TABLE object_Order (ocel_id TEXT PRIMARY KEY, ocel_time TEXT,
                ocel_changed_field TEXT);
            CREATE TABLE object_Vendor (ocel_id TEXT PRIMARY KEY, ocel_time TEXT,
                ocel_changed_field TEXT);
            CREATE TABLE object_Item (ocel_id TEXT PRIMARY KEY, ocel_time TEXT,
                ocel_changed_field TEXT, category TEXT, spend_area TEXT);
            """
        )
        target.executemany(
            "INSERT INTO event_map_type VALUES (?, ?)", [(a, table_name(a)) for a in activities]
        )
        target.executemany(
            "INSERT INTO object_map_type VALUES (?, ?)",
            [("order", "Order"), ("item", "Item"), ("vendor", "Vendor")],
        )
        _copy(db, target, "SELECT DISTINCT 'e' || event, activity FROM links ORDER BY 1",
              "INSERT INTO event VALUES (?, ?)")  # fmt: skip
        for activity in activities:
            name = table_name(activity)
            target.execute(
                f'CREATE TABLE "event_{name}" (ocel_id TEXT PRIMARY KEY, ocel_time TEXT)'
            )
            rows = db.execute(
                "SELECT DISTINCT 'e' || event, strftime(time_utc, '%Y-%m-%d %H:%M:%S') FROM links "
                "WHERE activity = $1 ORDER BY 1",
                [activity],
            )
            while batch := rows.fetchmany(BATCH):
                target.executemany(f'INSERT INTO "event_{name}" VALUES (?, ?)', batch)
        # Objects have no history in this log, so they start at the beginning of time.
        start = "1970-01-01 00:00:00"
        for kind, table, query in (
            ("order", "Order", "SELECT DISTINCT 'order:' || order_id FROM items"),
            ("vendor", "Vendor", "SELECT DISTINCT 'vendor:' || vendor FROM items"),
        ):
            rows = db.execute(f"{query} ORDER BY 1").fetchall()
            target.executemany("INSERT INTO object VALUES (?, ?)", [(r[0], kind) for r in rows])
            target.executemany(
                f"INSERT INTO object_{table} VALUES (?, ?, NULL)",
                [(r[0], start) for r in rows],
            )
        _copy(db, target, "SELECT 'item:' || item_id, 'item' FROM items ORDER BY 1",
              "INSERT INTO object VALUES (?, ?)")  # fmt: skip
        _copy(
            db, target,
            f"SELECT 'item:' || item_id, '{start}', NULL, category_code, spend_area FROM items "
            "ORDER BY 1", "INSERT INTO object_Item VALUES (?, ?, ?, ?, ?)",
        )  # fmt: skip
        _copy(
            db, target,
            """SELECT DISTINCT 'e' || event, 'item:' || item_id, 'item' FROM links
            UNION ALL SELECT DISTINCT 'e' || event, 'order:' || order_id, 'order' FROM links
            UNION ALL SELECT DISTINCT 'e' || l.event, 'vendor:' || i.vendor, 'vendor'
                FROM links l JOIN items i USING (item_id)""",
            "INSERT INTO event_object VALUES (?, ?, ?)",
        )  # fmt: skip
        _copy(
            db, target,
            """SELECT DISTINCT 'order:' || order_id, 'item:' || item_id, 'has item' FROM items
            UNION ALL SELECT DISTINCT 'order:' || order_id, 'vendor:' || vendor, 'placed with'
                FROM items""",
            "INSERT INTO object_object VALUES (?, ?, ?)",
        )  # fmt: skip


def count_file(path: Path) -> dict[str, int]:
    with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as db:
        kinds = dict(db.execute("SELECT ocel_type, count(*) FROM object GROUP BY 1").fetchall())
        n_events = db.execute("SELECT count(*) FROM event").fetchone()[0]
        links = db.execute(
            "SELECT count(*) FROM event_object WHERE ocel_qualifier = 'item'"
        ).fetchone()[0]
    return {"events": n_events, "item_links": links} | {f"{k}s": n for k, n in kinds.items()}


def count_published(archive: Path) -> dict:
    """Count the published version line by line, because it is 1.5 GB of JSON."""
    kinds, activities, items = Counter(), Counter(), set()
    with zipfile.ZipFile(archive) as outer, outer.open("BPIC19.jsonocel") as file:
        for line in file:
            text = line.lstrip()
            if text.startswith(b'"ocel:activity"') and b"__INVALID__" not in text:
                activities[text.split(b'"')[3].decode()] += 1
            elif text.startswith(b'"ocel:type"') and b"__INVALID__" not in text:
                kinds[text.split(b'"')[3].decode()] += 1
            elif text.startswith(b'"cID":'):
                items.add(text.split(b'"')[3])
    return {
        "source": "https://doi.org/10.4121/46a7e15b-10c7-4ab2-988d-ee67d8ea515a.v1",
        "events": activities.total(), "items_named_in_events": len(items),
        "objects": dict(sorted(kinds.items())), "activities": dict(sorted(activities.items())),
    }  # fmt: skip


def two_views(db: duckdb.DuckDBPyConnection) -> dict:
    """The same questions, once per item and once per order."""
    names = ("payment_block", "price_or_quantity_change", "cancelled")
    items = db.execute(
        "SELECT avg(blocked::INT), avg((n_changes > 0)::INT), avg(cancelled::INT) FROM milestones"
    ).fetchone()
    orders = db.execute(
        """SELECT avg(b), avg(c), avg(x) FROM (
            SELECT max(blocked::INT) b, max((n_changes > 0)::INT) c, max(cancelled::INT) x
            FROM milestones JOIN items USING (item_id) GROUP BY order_id)"""
    ).fetchone()
    single = db.execute(
        """SELECT avg(b), avg(c), avg(x) FROM (
            SELECT max(blocked::INT) b, max((n_changes > 0)::INT) c, max(cancelled::INT) x
            FROM milestones JOIN items USING (item_id) GROUP BY order_id HAVING count(*) = 1)"""
    ).fetchone()
    size = db.execute(
        """SELECT count(*), sum(n), avg((n > 1)::INT), max(n), median(n) FROM
        (SELECT count(*) AS n FROM items GROUP BY order_id)"""
    ).fetchone()
    steps = db.execute(
        "SELECT activity, sum(n_events)::BIGINT, count(*) FROM actions GROUP BY 1 "
        "ORDER BY 2 DESC, 1 LIMIT 10"
    ).fetchall()
    return {
        "n_orders": size[0],
        "n_items": int(size[1]),
        "share_orders_with_several_items": size[2],
        "largest_order": size[3],
        "shares": [
            {"name": name, "share_items": i, "share_orders": o, "share_orders_with_one_item": s}
            for name, i, o, s in zip(names, items, orders, single, strict=True)
        ],
        "steps": [{"activity": a, "n_events": e, "n_actions": n} for a, e, n in steps],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path, metavar="BPIC19.zip")
    args = parser.parse_args()
    stored = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    with duckdb.connect(str(DATABASE), read_only=True, config=LIMITS) as db:
        write_ocel(db, TARGET)
        found = two_views(db)
        flat = dict(db.execute("SELECT activity, count(*) FROM events GROUP BY 1").fetchall())
    found["file"] = count_file(TARGET)
    if args.compare:
        published = count_published(args.compare)
        published["same_events_per_step"] = published.pop("activities") == flat
        found["published"] = published
    elif "published" in stored:
        found["published"] = stored["published"]
    RESULTS.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(found, indent=1))


if __name__ == "__main__":
    main()
