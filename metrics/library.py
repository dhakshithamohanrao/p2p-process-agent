"""The metrics the agent may use: one written definition, one SQL file and one test each."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal, get_args

import duckdb

from metrics.compare import MIN_PER_CELL, compare

SQL = Path(__file__).parent / "sql"
Category = Literal["3way_before", "3way_after", "2way", "consignment"]
Start = Literal["created", "vendor_invoice", "receipt", "invoice"]
End = Literal["receipt", "invoice", "clearing"]
Factor = Literal["payment_block", "price_or_quantity_change", "cancellation", "several_receipts"]
ORDER = {"created": 0, "vendor_invoice": 1, "receipt": 2, "invoice": 3, "clearing": 4}

ONCE = "Only items where both steps happened exactly once"
DATES = "Items with a date outside 2018 and 2019 are left out"
CLEARED = "Clearing is an accounting step and stands in for payment"


@dataclass(frozen=True)
class Filters:
    """Which items a question is about. Empty means all of them."""

    category: Category | None = None
    spend_area: str | None = None
    vendor: str | None = None
    company: str | None = None
    month_from: str | None = None  # first day of the creation month, 2018-01-01
    month_to: str | None = None


@dataclass(frozen=True)
class Result:
    metric: str
    values: dict[str, Any]
    filters: dict[str, Any]
    assumptions: list[str]


@cache
def _sql(name: str) -> str:
    scope = (SQL / "scope.sql").read_text(encoding="utf-8")
    body = (SQL / f"{name}.sql").read_text(encoding="utf-8")
    return f"WITH scope AS (\n{scope}\n)\nSELECT * FROM (\n{body}\n)"  # noqa: S608


def _rows(
    db: duckdb.DuckDBPyConnection, name: str, filters: Filters, **params: Any
) -> list[dict[str, Any]]:
    if filters.category is not None and filters.category not in get_args(Category):
        raise ValueError(f"unknown category {filters.category!r}, use one of {get_args(Category)}")
    cursor = db.execute(_sql(name), asdict(filters) | params)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _result(name: str, values: dict, filters: Filters, *assumptions: str) -> Result:
    used = {key: value for key, value in asdict(filters).items() if value is not None}
    return Result(name, values, used, list(assumptions))


def log_end(db: duckdb.DuckDBPyConnection) -> str:
    """The last believable moment in the log. A few events carry dates in the future."""
    sql = "SELECT max(time_local) FROM events WHERE activity = 'Clear Invoice'"
    return str(db.execute(sql).fetchone()[0])


def waiting_time(db, start: Start, end: End, filters: Filters = Filters()) -> Result:
    if start not in get_args(Start) or end not in get_args(End) or ORDER[start] >= ORDER[end]:
        raise ValueError(f"cannot measure from {start!r} to {end!r}")
    values = _rows(db, "waiting_time", filters, start=start, end=end)[0]
    notes = [ONCE, DATES] + ([CLEARED] if end == "clearing" else [])
    if values["n_negative"]:
        notes.append("Items where the second step came first count with a negative wait")
    return _result("waiting_time", values, filters, *notes)


def compare_groups(
    db,
    factor: Factor,
    start: Start = "vendor_invoice",
    end: End = "clearing",
    filters: Filters = Filters(),
) -> Result:
    """The wait of items with a feature against items without it, simple and like-for-like."""
    if factor not in get_args(Factor):
        raise ValueError(f"unknown factor {factor!r}, use one of {get_args(Factor)}")
    if start not in get_args(Start) or end not in get_args(End) or ORDER[start] >= ORDER[end]:
        raise ValueError(f"cannot measure from {start!r} to {end!r}")
    params = asdict(filters) | {"factor": factor, "start": start, "end": end}
    frame = db.execute(_sql("comparison_items"), params).df()
    values = asdict(compare(frame)) | {"factor": factor, "start": start, "end": end}
    return _result(
        "compare_groups",
        values,
        filters,
        f"Like-for-like compares items of the same vendor and month, at least {MIN_PER_CELL} "
        "on each side",
        "This is not an experiment: other differences inside a vendor and month can remain",
        ONCE,
        DATES,
        *([CLEARED] if end == "clearing" else []),
    )


def completion(db, filters: Filters = Filters()) -> Result:
    rows = _rows(db, "completion", filters)
    note = "Items created shortly before the log ends had too little time to finish"
    return _result("completion", {"months": rows}, filters, DATES, note)


def assumed_lateness(db, term_days: int, filters: Filters = Filters()) -> Result:
    if not 0 <= term_days <= 365:
        raise ValueError("the payment term must be between 0 and 365 days")
    end = log_end(db)
    values = _rows(db, "assumed_lateness", filters, term_days=term_days, log_end=end)[0]
    term = f"Assumed payment term: {term_days} days after the vendor's invoice date"
    young = "Open items that are not yet due when the log ends count as undecided"
    return _result(
        "assumed_lateness", values | {"term_days": term_days}, filters, term, young, CLEARED, DATES
    )


def rework(db, filters: Filters = Filters()) -> Result:
    note = "Repeated goods receipts are not rework, because partial deliveries are normal"
    return _result("rework", _rows(db, "rework", filters)[0], filters, note)


def rule_violation(db, filters: Filters = Filters()) -> Result:
    return _result(
        "rule_violation",
        _rows(db, "rule_violation", filters)[0],
        filters,
        "Only cleared 3-way match items that require a goods receipt",
        DATES,
        "These are candidates for review, not proven violations",
    )


def automation_share(db, filters: Filters = Filters()) -> Result:
    rows = _rows(db, "automation_share", filters)
    known = "Actions without a recorded user are left out"
    hidden = "Activities with fewer than five human users are hidden"
    return _result("automation_share", {"activities": rows}, filters, known, hidden)


def top_variants(db, top: int = 5, filters: Filters = Filters()) -> Result:
    if not 1 <= top <= 50:
        raise ValueError("top must be between 1 and 50")
    rows = _rows(db, "top_variants", filters, top=top)
    total = rows[0].pop("n_variants") if rows else 0
    for row in rows[1:]:
        row.pop("n_variants")
    return _result("top_variants", {"variants": rows, "n_variants": total}, filters)


def clearing_weekday(db, filters: Filters = Filters()) -> Result:
    return _result("clearing_weekday", {"days": _rows(db, "clearing_weekday", filters)}, filters)
