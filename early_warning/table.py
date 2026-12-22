"""One row per open invoice and Monday, built only from facts known that morning.

The log has no invoice numbers. Items of one order whose first invoice was booked at the same minute
are treated as one invoice, because one booking often covers many order lines.

"Stuck" means: not cleared 14 days after the date on which this vendor's invoices usually clear. If
that date has already passed at booking, the 14 days start at booking.
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

GRACE = 14.0  # days
MIN_HISTORY = 5  # cleared invoices before a vendor's own habit is used
# A warning one day before the deadline is almost always right and helps nobody, because payments
# run on Thursdays. At least one payment run must be left.
MIN_LEAD = 7.0
PRIOR = 5.0  # pulls the late rate of a little-known vendor towards the average
# In the first months a vendor's habit can only be learned from its fastest clearings, so almost
# everything looks stuck (89% of the invoices booked in February). Results count from May on.
WARM_UP = 120.0  # 1 May 2018
FIRST_MONDAY = 154.0  # 4 June 2018, when the first of those results are known
NEVER = np.inf

NUMBERS = [
    "vendor_late_rate", "vendor_recent_late_rate", "vendor_known", "vendor_usual_days",
    "vendor_spread_days", "vendor_open", "all_late_rate", "days_since_booking",
    "days_to_deadline", "days_since_receipt", "no_receipt", "invoice_age", "booking_delay",
    "n_items", "n_changes", "block_released", "value_rank",
]  # fmt: skip
GROUPS = ["category", "spend_area"]
FEATURES = NUMBERS + GROUPS

# Every choice between equal values is spelled out, so that two runs give the same table.
INVOICES = """
WITH booked AS (
    SELECT i.order_id, i.vendor, m.invoice AS booked, min(i.category_code) AS category,
           mode(i.spend_area ORDER BY i.spend_area) AS spend_area,
           min(m.vendor_invoice) AS vendor_date,
           count(*) AS n_items,
           -- the invoice is done when its last item is cleared
           CASE WHEN count(m.clearing) = count(*) THEN max(m.clearing) END AS cleared
    FROM milestones m JOIN items i USING (item_id)
    WHERE m.invoice IS NOT NULL AND NOT m.bad_date
    GROUP BY i.order_id, i.vendor, m.invoice
),
worth AS (
    SELECT order_id, time_local AS booked, round(sum(net_worth), 2) AS value
    FROM events WHERE activity = 'Record Invoice Receipt' GROUP BY 1, 2
)
SELECT b.*, w.value FROM booked b LEFT JOIN worth w USING (order_id, booked)
WHERE b.vendor_date IS NOT NULL AND (b.cleared IS NULL OR b.cleared >= b.booked)
ORDER BY b.booked, b.order_id, b.vendor"""

ORDER_EVENTS = """
SELECT order_id, time_local AS happened, activity FROM events
WHERE activity IN ('Record Goods Receipt', 'Change Price', 'Change Quantity',
                   'Remove Payment Block')
GROUP BY ALL ORDER BY happened, order_id, activity"""


def _days(times: pd.Series) -> np.ndarray:
    """Days since 1 January 2018. A missing time becomes infinity: it has not happened."""
    start = pd.Timestamp("2018-01-01")
    return ((times - start).dt.total_seconds() / 86_400).fillna(NEVER).to_numpy()


def load(db: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    invoices, steps = db.execute(INVOICES).df(), db.execute(ORDER_EVENTS).df()
    for column in ("booked", "vendor_date", "cleared"):
        invoices[column] = _days(invoices[column])
    steps["happened"] = _days(steps["happened"])
    return invoices, steps


def mondays(end: float) -> np.ndarray:
    """Every Monday at midnight. 1 January 2018 was a Monday."""
    return np.arange(0.0, end, 7.0)


def _usual(known: pd.DataFrame) -> pd.DataFrame:
    took = known["cleared"] - known["vendor_date"]
    quantiles = took.groupby(known["vendor"]).quantile([0.25, 0.5, 0.75]).unstack()
    table = pd.DataFrame(
        {"usual": quantiles[0.5], "spread": quantiles[0.75] - quantiles[0.25]},
    )
    table["n"] = took.groupby(known["vendor"]).size()
    return table[table["n"] >= MIN_HISTORY]


def add_deadlines(invoices: pd.DataFrame, end: float) -> pd.DataFrame:
    """Fix each invoice's deadline in the week it is booked, from clearings before that week."""
    parts = []
    for monday in mondays(end):
        week = invoices[(invoices["booked"] >= monday) & (invoices["booked"] < monday + 7)]
        past = invoices[invoices["cleared"] < monday]
        if week.empty or len(past) < MIN_HISTORY:
            continue
        habits = _usual(past)
        overall = (past["cleared"] - past["vendor_date"]).median()
        usual = week["vendor"].map(habits["usual"]).fillna(overall)
        spread = week["vendor"].map(habits["spread"]).fillna(-1.0)
        due = np.maximum(week["vendor_date"] + usual, week["booked"]) + GRACE
        parts.append(week.assign(usual=usual, spread=spread, deadline=due))
    table = pd.concat(parts, ignore_index=True)
    table["stuck"] = table["cleared"] > table["deadline"]
    # The day on which everybody can see how it ended.
    table["known_at"] = np.minimum(table["cleared"], table["deadline"])
    return table


def _count_before(steps: pd.DataFrame, monday: float) -> pd.Series:
    return steps[steps["happened"] < monday].groupby("order_id").size()


def snapshot(invoices: pd.DataFrame, steps: dict[str, pd.DataFrame], monday: float) -> pd.DataFrame:
    """The open invoices of one Monday. Nothing here may look at a time after `monday`."""
    seen = invoices[invoices["booked"] < monday]
    judged = seen[seen["booked"] >= WARM_UP]
    known = judged[judged["known_at"] < monday]
    rows = judged[(judged["cleared"] >= monday) & (judged["deadline"] >= monday + MIN_LEAD)]
    if rows.empty or known.empty:
        return pd.DataFrame()
    average = known["stuck"].mean()

    def late_rate(past: pd.DataFrame) -> pd.Series:
        grouped = past.groupby("vendor")["stuck"].agg(["sum", "size"])
        rate = (grouped["sum"] + PRIOR * average) / (grouped["size"] + PRIOR)
        return rows["vendor"].map(rate).fillna(average)

    receipt = steps["receipt"]
    last_receipt = receipt[receipt["happened"] < monday].groupby("order_id")["happened"].max()
    since = monday - rows["order_id"].map(last_receipt)
    still_open = seen[seen["cleared"] >= monday].groupby("vendor").size()
    return pd.DataFrame(
        {
            "row": rows.index,
            "monday": monday,
            "vendor": rows["vendor"],
            "vendor_late_rate": late_rate(known),
            "vendor_recent_late_rate": late_rate(known[known["known_at"] >= monday - 56]),
            "vendor_known": rows["vendor"].map(known.groupby("vendor").size()).fillna(0),
            "vendor_usual_days": rows["usual"],
            "vendor_spread_days": rows["spread"],
            "vendor_open": rows["vendor"].map(still_open),
            "all_late_rate": average,
            "days_since_booking": monday - rows["booked"],
            "days_to_deadline": rows["deadline"] - monday,
            "days_since_receipt": since.fillna(-1.0),
            "no_receipt": since.isna().astype(float),
            "invoice_age": monday - rows["vendor_date"],
            "booking_delay": rows["booked"] - rows["vendor_date"],
            "n_items": rows["n_items"],
            "n_changes": rows["order_id"].map(_count_before(steps["change"], monday)).fillna(0),
            "block_released": rows["order_id"]
            .isin(_count_before(steps["release"], monday).index)
            .astype(float),
            "value_rank": rows["value"].rank(pct=True).fillna(0.5),
            "category": rows["category"],
            "spend_area": rows["spend_area"].fillna(""),
            "deadline": rows["deadline"],
            "stuck": rows["stuck"],
        }
    )


def split_steps(steps: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {
        "receipt": steps[steps["activity"] == "Record Goods Receipt"],
        "change": steps[steps["activity"].isin(["Change Price", "Change Quantity"])],
        "release": steps[steps["activity"] == "Remove Payment Block"],
    }


def build(invoices: pd.DataFrame, steps: pd.DataFrame, end: float, first: float = FIRST_MONDAY):
    """Every snapshot from `first` on. `judged` is false if the log cannot show the result."""
    table = add_deadlines(invoices, end)
    parts = split_steps(steps)
    frames = [snapshot(table, parts, monday) for monday in mondays(end) if monday >= first]
    rows = pd.concat([f for f in frames if len(f)], ignore_index=True)
    # The rule uses only the deadline, never the result, so it cannot favour either outcome.
    rows["judged"] = rows["deadline"] < end
    for column in NUMBERS:
        rows[column] = rows[column].astype("float32")
    for column in (*GROUPS, "vendor"):
        rows[column] = rows[column].astype("category")
    return table, rows
