"""Compare the database with the published totals and with its own rules."""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

PUBLISHED = {
    "events": ("SELECT count(*) FROM events", 1_595_923),
    "items": ("SELECT count(*) FROM items", 251_734),
    "orders": ("SELECT count(DISTINCT order_id) FROM items", 76_349),
    "vendors": ("SELECT count(DISTINCT vendor) FROM items", 1_975),
    "activities": ("SELECT count(DISTINCT activity) FROM events", 42),
    "3-way, invoice before receipt": (
        "SELECT count(*) FROM items WHERE category_code = '3way_before'",
        221_010,
    ),
    "3-way, invoice after receipt": (
        "SELECT count(*) FROM items WHERE category_code = '3way_after'",
        15_182,
    ),
    "consignment": ("SELECT count(*) FROM items WHERE category_code = 'consignment'", 14_498),
    "2-way": ("SELECT count(*) FROM items WHERE category_code = '2way'", 1_044),
    "items with a date outside 2018 and 2019": (
        "SELECT count(*) FROM milestones WHERE bad_date",
        266,
    ),
    "Clear Invoice events": (
        "SELECT count(*) FROM events WHERE activity = 'Clear Invoice'",
        194_393,
    ),
    "distinct clearing actions": (
        "SELECT count(*) FROM actions WHERE activity = 'Clear Invoice'",
        63_416,
    ),
}

# Each of these counts rows that must not exist.
RULES = {
    "events without an item": "SELECT count(*) FROM events ANTI JOIN items USING (item_id)",
    "items without an event": "SELECT count(*) FROM items ANTI JOIN events USING (item_id)",
    "duplicate items": "SELECT count(*) - count(DISTINCT item_id) FROM items",
    "duplicate positions": ("SELECT count(*) - count(DISTINCT (item_id, position)) FROM events"),
    "items whose order does not match their ID": (
        "SELECT count(*) FROM items WHERE order_id <> split_part(item_id, '_', 1)"
    ),
    "items in an unknown category": "SELECT count(*) FROM items WHERE category_code IS NULL",
    "milestone rows that are missing": (
        "SELECT abs((SELECT count(*) FROM items) - (SELECT count(*) FROM milestones))"
    ),
    "events lost in the actions table": (
        "SELECT abs((SELECT count(*) FROM events) - (SELECT sum(n_events) FROM actions))"
    ),
    "vendor invoices not booked at 23:59 Dutch time": (
        "SELECT count(*) FROM events WHERE activity = 'Vendor creates invoice' "
        "AND strftime(time_local, '%H:%M') <> '23:59'"
    ),
}


@dataclass(frozen=True)
class Check:
    name: str
    expected: int
    found: int

    @property
    def ok(self) -> bool:
        return self.expected == self.found


def _scalar(db: duckdb.DuckDBPyConnection, sql: str) -> int:
    return int(db.execute(sql).fetchone()[0])


def rule_checks(db: duckdb.DuckDBPyConnection) -> list[Check]:
    return [Check(name, 0, _scalar(db, sql)) for name, sql in RULES.items()]


def published_checks(db: duckdb.DuckDBPyConnection) -> list[Check]:
    return [Check(name, want, _scalar(db, sql)) for name, (sql, want) in PUBLISHED.items()]


def fingerprint(db: duckdb.DuckDBPyConnection) -> dict[str, str]:
    """A content hash per table that ignores file layout. Equal means the same rows."""
    tables = ("events", "items", "milestones", "actions")
    sql = "SELECT count(*) || ':' || sum(hash(t)::HUGEINT) FROM {} t"
    return {table: str(db.execute(sql.format(table)).fetchone()[0]) for table in tables}
