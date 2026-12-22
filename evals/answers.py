"""The correct answers, calculated a second time with pandas from the raw events.

This file must never import the metrics library or use the tables it builds. If both contained the
same mistake, the evaluation could not see it.
"""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

STEPS = {
    "created": "Create Purchase Order Item",
    "vendor_invoice": "Vendor creates invoice",
    "receipt": "Record Goods Receipt",
    "invoice": "Record Invoice Receipt",
    "clearing": "Clear Invoice",
}
GROUPS = {
    "3way_before": "3-way match, invoice before GR",
    "3way_after": "3-way match, invoice after GR",
    "2way": "2-way match",
    "consignment": "Consignment",
}
CHANGES = ["Change Price", "Change Quantity"]
CANCELS = ["Cancel Goods Receipt", "Cancel Invoice Receipt", "Cancel Subsequent Invoice"]

FEATURES = {
    "changes": CHANGES,
    "cancels": CANCELS,
    "reactivated": ["Reactivate Purchase Order Item"],
    "blocks": ["Set Payment Block", "Remove Payment Block"],
}


class Log:
    def __init__(self, parquet: Path) -> None:
        texts = ["item_id", "activity", "user"]
        files = [str(path) for path in sorted(parquet.glob("events_*"))]
        # Dictionary columns keep 1.6 million rows small and arrive as pandas categories.
        table = pa.concat_tables(
            pq.read_table(file, columns=[*texts, "time_local"], read_dictionary=texts)
            for file in files
        )
        self.events = table.unify_dictionaries().to_pandas(self_destruct=True)
        texts = ["order_id", "vendor", "category", "spend_area"]
        files = [str(path) for path in sorted(parquet.glob("items_*"))]
        table = pa.concat_tables(
            pq.read_table(f, columns=["item_id", *texts, "goods_receipt"], read_dictionary=texts)
            for f in files
        )
        self.items = table.unify_dictionaries().to_pandas(self_destruct=True).set_index("item_id")
        when = self.events["time_local"].dt.year
        odd = self.events.loc[~when.isin([2018, 2019]), "item_id"].unique()
        self.items["odd_date"] = self.items.index.isin(odd)
        for step, activity in STEPS.items():
            times = self._of([activity]).groupby("item_id", observed=True)["time_local"]
            self.items[step] = times.min()
            self.items[f"n_{step}"] = times.size()
        for name, activities in FEATURES.items():
            self.items[f"n_{name}"] = self._of(activities).groupby("item_id", observed=True).size()
        counts = [c for c in self.items if c.startswith("n_")]
        self.items[counts] = self.items[counts].fillna(0).astype(int)
        self.end = self._of(["Clear Invoice"])["time_local"].max()

    def _of(self, activities: list[str]) -> pd.DataFrame:
        return self.events[self.events["activity"].isin(activities)]

    def pick(self, category=None, spend_area=None, vendor=None, month=None, clean=True):
        rows = self.items
        if category:
            rows = rows[rows["category"] == GROUPS[category]]
        if spend_area:
            rows = rows[rows["spend_area"] == spend_area]
        if vendor:
            rows = rows[rows["vendor"] == vendor]
        if month:
            rows = rows[rows["created"].dt.strftime("%Y-%m") == month]
        return rows[~rows["odd_date"]] if clean else rows

    # Each public method below answers one kind of question.

    def wait(self, start, end, stat="median", **where) -> float:
        days = self._days(self.pick(**where), start, end)
        return float({"median": days.median, "mean": days.mean, "count": days.size.__int__,
                      "p90": lambda: days.quantile(0.9)}[stat]())  # fmt: skip

    @staticmethod
    def _days(rows, start, end) -> pd.Series:
        once = rows[(rows[f"n_{end}"] == 1)]
        if start in ("receipt", "invoice"):
            once = once[once[f"n_{start}"] == 1]
        return ((once[end] - once[start]).dt.total_seconds() / 86_400).dropna()

    def items_count(self, **where) -> float:
        return float(len(self.pick(clean=False, **where)))

    def orders_count(self) -> float:
        return float(self.items["order_id"].nunique())

    def vendors_count(self, **where) -> float:
        return float(self.pick(clean=False, **where)["vendor"].nunique())

    def cleared_share(self, **where) -> float:
        return float(self.pick(**where)["clearing"].notna().mean())

    def late(self, days, what="share", **where) -> float:
        rows = self.pick(**where)
        rows = rows[rows["vendor_invoice"].notna()]
        due = rows["vendor_invoice"] + pd.Timedelta(days=days)
        known = rows["clearing"].notna() | (due < self.end)
        late = (rows["clearing"] > due) | (rows["clearing"].isna() & (due < self.end))
        return float(late[known].mean() if what == "share" else late[known].sum())

    def rework(self, what="share", **where) -> float:
        rows = self.pick(clean=False, **where)
        hit = {
            "share": rows[["n_changes", "n_cancels", "n_reactivated"]].sum(axis=1) > 0,
            "changed": rows["n_changes"] > 0,
            "cancelled": rows["n_cancels"] > 0,
            "reactivated": rows["n_reactivated"] > 0,
            "several_receipts": rows["n_receipt"] > 1,
        }[what]
        return float(hit.mean() if what == "share" else hit.sum())

    def no_receipt(self, what="count", **where) -> float:
        rows = self.pick(**where)
        three = rows["category"].isin([GROUPS["3way_before"], GROUPS["3way_after"]])
        rows = rows[three & rows["goods_receipt"] & rows["clearing"].notna()]
        broken = rows["receipt"].isna() | (rows["receipt"] > rows["clearing"])
        return float(broken.sum() if what == "count" else broken.mean())

    def weekday(self, day) -> float:
        return float((self._of(["Clear Invoice"])["time_local"].dt.dayofweek == day - 1).mean())

    def automated(self, activity) -> float:
        rows = self._of([activity]).assign(order=lambda d: d["item_id"].astype(str).str[:10])
        rows = rows[rows["user"] != "NONE"]
        rows = rows.drop_duplicates(["order", "time_local", "user"])
        return float(rows["user"].astype(str).str.startswith("batch_").mean())

    @cached_property
    def _paths(self) -> pd.Series:
        """One path per item, as text of activity codes."""
        codes = self.events["activity"].cat.codes.to_numpy()
        items = self.events["item_id"].cat.codes.to_numpy()
        starts = np.flatnonzero(np.r_[True, items[1:] != items[:-1]])
        ends = np.r_[starts[1:], len(items)]
        names = self.events["item_id"].cat.categories[items[starts]]
        paths = [codes[a:b].tobytes() for a, b in zip(starts, ends, strict=True)]
        return pd.Series(paths, index=names)

    def paths(self, what="share", rank=0, **where) -> float:
        paths = self._paths.loc[self.pick(clean=False, **where).index]
        counts = paths.value_counts()
        return float(counts.size if what == "count" else counts.iloc[rank] / len(paths))

    def steps(self, item) -> float:
        return float((self.events["item_id"] == item).sum())

    def gap(self, factor, start="vendor_invoice", end="clearing", kind="like", **where) -> float:
        rows = self.pick(**where)
        days = self._days(rows, start, end)
        rows = rows.loc[days.index].assign(days=days)
        column = {"payment_block": "n_blocks", "price_or_quantity_change": "n_changes",
                  "cancellation": "n_cancels"}  # fmt: skip
        rows["hit"] = (
            rows["n_receipt"] > 1 if factor == "several_receipts" else rows[column[factor]] > 0
        )
        if kind == "simple":
            means = rows.groupby("hit")["days"].mean()
            return float(means[True] - means[False])
        month = rows[start].dt.strftime("%Y-%m")
        cell = rows.groupby(["vendor", month, "hit"], observed=True)["days"].agg(["mean", "size"])
        hit, other = (cell.xs(side, level="hit") for side in (True, False))
        both = hit.join(other, lsuffix="_hit", rsuffix="_other", how="inner")
        both = both[(both["size_hit"] >= 3) & (both["size_other"] >= 3)]
        total = (both["size_hit"] * (both["mean_hit"] - both["mean_other"])).sum()
        weight = both["size_hit"].sum()
        return float(total / weight) if weight else np.nan
