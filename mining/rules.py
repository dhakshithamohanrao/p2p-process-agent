"""The matching rules, written separately for each of the four item categories.

A broken rule makes an item a candidate for review. It does not prove a violation, because the log
has no invoice numbers and may miss steps that happened outside the system.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb


@dataclass(frozen=True)
class Rule:
    code: str
    category: str
    text: str
    applies: str  # which items the rule can judge
    broken: str


NO_RECEIPT = "receipt IS NULL OR receipt > clearing"

RULES = [
    Rule("before-1", "3way_before", "Goods are received before the invoice is cleared",
         "goods_receipt AND clearing IS NOT NULL", NO_RECEIPT),
    Rule("before-2", "3way_before", "An invoice is recorded before it is cleared",
         "clearing IS NOT NULL", "invoice IS NULL OR invoice > clearing"),
    Rule("after-1", "3way_after", "Goods are received before the invoice is recorded",
         "invoice IS NOT NULL", "receipt IS NULL OR receipt > invoice"),
    Rule("after-2", "3way_after", "Goods are received before the invoice is cleared",
         "goods_receipt AND clearing IS NOT NULL", NO_RECEIPT),
    Rule("after-3", "3way_after", "An invoice is recorded before it is cleared",
         "clearing IS NOT NULL", "invoice IS NULL OR invoice > clearing"),
    Rule("2way-1", "2way", "An invoice is recorded before it is cleared",
         "clearing IS NOT NULL", "invoice IS NULL OR invoice > clearing"),
    Rule("consignment-1", "consignment", "No invoice is recorded on the order",
         "true", "n_invoices > 0 OR n_clearings > 0"),
]  # fmt: skip


def check_rules(
    db: duckdb.DuckDBPyConnection, category: str | None = None, examples: int = 5
) -> list[dict]:
    """Count the items each rule can judge and the ones that break it, with a few examples."""
    found = []
    for rule in RULES:
        if category not in (None, rule.category):
            continue
        sql = f"""
            SELECT count(*), count(*) FILTER ({rule.broken}),
                   list(item_id ORDER BY item_id) FILTER ({rule.broken})[1:{int(examples)}]
            FROM items JOIN milestones USING (item_id)
            WHERE category_code = $category AND NOT bad_date AND ({rule.applies})"""  # noqa: S608
        n, broken, sample = db.execute(sql, {"category": rule.category}).fetchone()
        found.append(
            {
                "rule": rule.code,
                "category": rule.category,
                "text": rule.text,
                "n_items": n,
                "n_broken": broken,
                "share_broken": broken / n if n else None,
                "examples": sample or [],
            }
        )
    return found
