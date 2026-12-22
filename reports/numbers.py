"""Every number in the two reports, calculated once and stored as JSON."""

from __future__ import annotations

from typing import Any

from metrics import library as lib
from metrics.library import Filters
from mining.rules import check_rules

# The blueprint's early test: exactly one receipt, invoice and clearing, and no cancellation.
STRICT = """
    SELECT blocked AS in_group, vendor, date_trunc('month', {start})::DATE AS month,
           (epoch(clearing) - epoch({start})) / 86400 AS days
    FROM milestones JOIN items USING (item_id)
    WHERE one_of_each AND NOT bad_date AND n_cancellations = 0 AND {start} IS NOT NULL"""


def _one(db, sql: str) -> tuple:
    return db.execute(sql).fetchone()


def data_numbers(db) -> dict[str, Any]:
    flags = _one(
        db,
        """SELECT count(*), count(*) FILTER (bad_date), count(*) FILTER (n_deletions > 0),
                  count(*) FILTER (n_cancellations > 0), count(*) FILTER (unfinished),
                  count(*) FILTER (n_invoices > 1) FROM milestones""",
    )
    names = ["items", "bad_date", "deleted", "cancelled", "unfinished", "several_invoices"]
    release = _one(
        db, "SELECT count(DISTINCT item_id) FROM events WHERE activity = 'Release Purchase Order'"
    )[0]
    return {
        "flags": dict(zip(names, flags, strict=True)),
        "released_items": release,
        "events": _one(db, "SELECT count(*) FROM events")[0],
        "actions": _one(db, "SELECT count(*) FROM actions")[0],
        "users": dict(
            db.execute("SELECT user_kind, count(*) FROM actions GROUP BY 1 ORDER BY 1").fetchall()
        ),
        "log_end": lib.log_end(db),
        "categories": dict(
            db.execute("SELECT category_code, count(*) FROM items GROUP BY 1 ORDER BY 1").fetchall()
        ),
        "lateness": [lib.assumed_lateness(db, days).values for days in (30, 60, 90)],
        "completion": lib.completion(db, Filters(category="3way_before")).values["months"],
    }


def process_numbers(db) -> dict[str, Any]:
    from dataclasses import asdict

    from metrics.compare import compare

    main = Filters(category="3way_before")
    steps = [
        ("created", "receipt"),
        ("receipt", "invoice"),
        ("invoice", "clearing"),
        ("created", "clearing"),
    ]
    joined = _one(
        db,
        """SELECT avg((epoch(c.time_local) - epoch(i.time_local)) / 86400)
        FROM events i JOIN events c USING (item_id)
        WHERE i.activity = 'Record Invoice Receipt' AND c.activity = 'Clear Invoice'""",
    )[0]
    usable = "n_invoices = 1 AND n_clearings = 1 AND NOT bad_date"
    vendor_share = _one(
        db,
        f"""WITH b AS (
            SELECT invoice_to_clearing_days AS d,
                   avg(invoice_to_clearing_days) OVER (PARTITION BY vendor) AS m
            FROM milestones JOIN items USING (item_id) WHERE {usable})
        SELECT 1 - avg((d - m) ** 2) / var_pop(d) FROM b""",  # noqa: S608
    )[0]
    areas = db.execute(
        f"""SELECT spend_area, count(*), median(invoice_to_clearing_days)
        FROM milestones JOIN items USING (item_id) WHERE {usable}
        GROUP BY 1 HAVING count(*) >= 2500 ORDER BY 2 DESC"""  # noqa: S608
    ).fetchall()
    release = _one(
        db,
        f"""SELECT median((epoch(block_removed) - epoch(invoice)) / 86400),
                   median((epoch(clearing) - epoch(block_removed)) / 86400), count(*)
        FROM milestones WHERE {usable} AND block_removed IS NOT NULL""",  # noqa: S608
    )
    strict = {
        start: asdict(compare(db.execute(STRICT.format(start=start)).df()))
        for start in ("vendor_invoice", "invoice")
    }
    return {
        "waits": {f"{a}_{b}": lib.waiting_time(db, a, b, main).values for a, b in steps},
        "joined_mean_days": joined,
        "per_item_mean_days": lib.waiting_time(db, "invoice", "clearing").values["mean_days"],
        "vendor_share_of_variance": vendor_share,
        "areas": [dict(zip(("area", "n_items", "median_days"), a, strict=True)) for a in areas],
        "block_release": dict(
            zip(("days_to_release", "days_after", "n_items"), release, strict=True)
        ),
        "comparisons": {
            f"{factor}_{start}": lib.compare_groups(db, factor, start).values
            for factor in ("payment_block", "price_or_quantity_change", "several_receipts")
            for start in ("vendor_invoice", "invoice")
        },
        "strict_payment_block": strict,
        "weekday": lib.clearing_weekday(db).values["days"],
        "rework": lib.rework(db).values,
        "rules": check_rules(db),
    }
