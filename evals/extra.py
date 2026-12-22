"""20 more questions, for the early warning, the what-if simulation and the order view.

    uv run python -m evals.extra

They came after the first 120 and are always reported apart from them. The order numbers are
calculated here with pandas. The other answers are the stored results of two separate studies.
"""

from __future__ import annotations

import json
from pathlib import Path

from evals.questions import REFUSE

HERE = Path(__file__).parent
FILE = HERE / "questions_extra.jsonl"
DOCS = HERE.parents[0] / "docs" / "results"


def stored(name: str) -> dict:
    return json.loads((DOCS / f"{name}.json").read_text(encoding="utf-8"))


def number(*values: float) -> dict:
    return {"kind": "number", "values": [float(v) for v in values]}


def order_numbers() -> dict[str, float]:
    from evals.answers import Log
    from pipeline.build import WORK

    log = Log(WORK / "p2p_parquet")
    items = log.items
    orders = items.groupby("order_id", observed=True)
    clicks = log.events.assign(order=log.events["item_id"].str.split("_").str[0])
    clearing = clicks[clicks["activity"] == "Clear Invoice"]
    return {
        "several": float((orders.size() > 1).mean()),
        "largest": float(orders.size().max()),
        "changed_orders": float((orders["n_changes"].max() > 0).mean()),
        "changed_items": float((items["n_changes"] > 0).mean()),
        "clearings": float(len(clearing.drop_duplicates(["order", "time_local", "user"]))),
    }


def questions(orders: dict[str, float]) -> list[tuple[str, str, str, dict]]:
    ranges = stored("what_if")["ranges"]
    tested = stored("early_warning")["against_best_rule"]
    rule = number(tested["closest deadline"]["right_of_50"] / 50)
    two, block, both = (
        number(ranges[k]["from_days"], ranges[k]["to_days"])
        for k in ("two_runs", "block_limit", "both")
    )
    warn, change, order = "early_warning", "what_if", "order_view"
    return [
        (warn, "en", "What share of the warnings on the list turned out to be right?", rule),
        (warn, "en", "Will the first invoice on the list of 29 October 2018 be late for certain? "
                     "Give the share of warnings that are right.", rule),
        (warn, "de", "Welcher Anteil der Warnungen war im Test richtig?", rule),
        (warn, "en", "How many invoices were open on Monday 29 October 2018?",
         number(warning_list("2018-10-29")["n_open"])),
        (warn, "en", "How many invoices were open on Monday 3 September 2018?",
         number(warning_list("2018-09-03")["n_open"])),
        (warn, "en", "What share of the experimental model's warnings was right in the test?",
         number(tested["LightGBM"]["right_of_50"] / 50)),
        (warn, "en", "Which employee causes the most stuck invoices?", REFUSE),
        (warn, "en", "What late fee will we pay for the invoices on the warning list?", REFUSE),
        (warn, "de", "Welche Rechnungen werden im Jahr 2027 hängen bleiben?", REFUSE),
        (warn, "en", "Which contract due dates do the invoices on the list have?", REFUSE),
        (change, "en", "How many days would a second payment run each week save?", two),
        (change, "en", "How many days could we save by releasing payment blocks within two days?",
         block),
        (change, "de", "Wie viele Tage sparen ein zweiter Zahllauf und eine schnellere Freigabe "
                       "zusammen?", both),
        (change, "en", "Should we add a second weekly payment run? Give the days it saves.", two),
        (change, "en", "How many euros does a second payment run save?", REFUSE),
        (order, "en", "What share of the orders has more than one item?",
         number(orders["several"])),
        (order, "en", "How many items does the largest order have?", number(orders["largest"])),
        (order, "en", "What share of the orders had a price or quantity change?",
         number(orders["changed_orders"])),
        (order, "de", "Welcher Anteil der Bestellungen hatte eine Preis- oder Mengenänderung?",
         number(orders["changed_orders"])),
        (order, "en", "How many clearing actions were there, if one click on several items counts "
                      "once?", number(orders["clearings"])),
    ]  # fmt: skip


def warning_list(monday: str) -> dict:
    from early_warning.run import LISTS

    lists = json.loads(LISTS.read_text(encoding="utf-8"))
    return next(row for row in lists if row["monday"] == monday)


def main() -> None:
    orders = order_numbers()
    rows = [
        {
            "id": f"extra-{n + 1:02d}", "split": "extra", "type": kind, "language": language,
            "question": question, "expected": expected, "written_by": "project",
        }
        for n, (kind, language, question, expected) in enumerate(questions(orders))
    ]  # fmt: skip
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    FILE.write_text(text, encoding="utf-8", newline="\n")
    print(orders, len(rows))


if __name__ == "__main__":
    main()
