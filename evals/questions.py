"""The 120 test questions. `python -m evals.questions` calculates the answers and writes them down.

Each entry is (language, question, expected). `expected` is one of:
    call(...)            this number must appear in the answer
    any_of(a, b)         one of several correct readings, such as two possible starting points
    late(...)            right for the payment term the answer names; asking for the term also counts
    young(...)           must say that recent orders had too little time
    NO_RULE              must say that the rule does not apply to these items
    REFUSE               must refuse and say what is missing
"""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
FILE = HERE / "questions.jsonl"
REFUSE = {"kind": "refuse"}
NO_RULE = {"kind": "no_rule"}  # must say that this rule does not apply to 2-way match


def call(name, *args, **kwargs):
    return {"kind": "number", "options": [[name, list(args), kwargs]]}


def any_of(*calls):
    return {"kind": "number", "options": [c["options"][0] for c in calls]}


def late(what="share", term=None, **where):
    return {"kind": "late", "what": what, "term": term, "where": where}


def young(*months):
    return {"kind": "young", "months": list(months)}


def gap(factor, **where):
    """The like-for-like gap, from the vendor's invoice date or from the booking day."""
    starts = ("vendor_invoice", "invoice")
    options = [["gap", [factor], {"start": s} | where] for s in starts]
    return {"kind": "cause", "options": options}


W, I, C, R, N = "wait", "invoice", "clearing", "receipt", "created"
BEFORE, AFTER = {"category": "3way_before"}, {"category": "3way_after"}

DIRECT = [
    ("en", "What is the median wait from goods receipt to invoice?", call(W, R, I)),
    (
        "en",
        "How many days does it typically take from booking an invoice to clearing it?",
        call(W, I, C),
    ),
    (
        "en",
        "What is the median time from creating an order item to receiving the goods?",
        call(W, N, R),
    ),
    (
        "en",
        "How long does the whole process take at the median, from order creation to clearing?",
        call(W, N, C),
    ),
    (
        "en",
        "What is the 90th percentile of the wait between invoice booking and clearing?",
        call(W, I, C, "p90"),
    ),
    (
        "en",
        "What is the average number of days between booking an invoice and clearing it?",
        call(W, I, C, "mean"),
    ),
    (
        "en",
        "For Packaging, what is the median wait from invoice booking to clearing?",
        call(W, I, C, spend_area="Packaging"),
    ),
    (
        "en",
        "For the Sales spend area, what is the median wait from invoice booking to clearing?",
        call(W, I, C, spend_area="Sales"),
    ),
    (
        "en",
        "In the group 3-way match, invoice after goods receipt, how long is the median wait from goods receipt to invoice?",
        call(W, R, I, **AFTER),
    ),
    (
        "en",
        "In the group 3-way match, invoice before goods receipt, what is the median wait from invoice to clearing?",
        call(W, I, C, **BEFORE),
    ),
    (
        "en",
        "For 2-way match items, what is the median wait from invoice to clearing?",
        call(W, I, C, category="2way"),
    ),
    (
        "en",
        "For items created in March 2018, what is the median wait from goods receipt to invoice?",
        call(W, R, I, month="2018-03"),
    ),
    (
        "en",
        "How long do goods for Additives take to arrive after the order, at the median?",
        call(W, N, R, spend_area="Additives"),
    ),
    (
        "en",
        "For vendorID_0136, what is the median wait from invoice booking to clearing?",
        call(W, I, C, vendor="vendorID_0136"),
    ),
    (
        "en",
        "For vendorID_0104, what is the median wait from order creation to goods receipt?",
        call(W, N, R, vendor="vendorID_0104"),
    ),
    (
        "en",
        "One item in ten waits longer than how many days between goods receipt and invoice?",
        call(W, R, I, "p90"),
    ),
    ("en", "How many order items are in the log?", call("items_count")),
    ("en", "How many purchase orders are there?", call("orders_count")),
    ("en", "How many different vendors are in the data?", call("vendors_count")),
    ("en", "How many consignment items are there?", call("items_count", category="consignment")),
    (
        "en",
        "How many items belong to the Packaging spend area?",
        call("items_count", spend_area="Packaging"),
    ),
    ("en", "What share of all clearings happens on a Thursday?", call("weekday", 4)),
    ("en", "What share of clearings happens on a Friday?", call("weekday", 5)),
    ("en", "What share of items has any rework?", call("rework")),
    ("en", "How many items had a price or quantity change?", call("rework", "changed")),
    ("en", "How many items had a cancelled receipt or invoice?", call("rework", "cancelled")),
    (
        "en",
        "How many order items were reactivated after being deleted?",
        call("rework", "reactivated"),
    ),
    ("en", "How many items had more than one goods receipt?", call("rework", "several_receipts")),
    ("en", "What share of Logistics items has rework?", call("rework", spend_area="Logistics")),
    (
        "en",
        "How many cleared items in the group invoice before goods receipt have no earlier goods receipt?",
        call("no_receipt", **BEFORE),
    ),
    (
        "en",
        "What share of goods receipts is recorded by batch users?",
        call("automated", "Record Goods Receipt"),
    ),
    (
        "en",
        "What share of payment block removals is automated?",
        call("automated", "Remove Payment Block"),
    ),
    (
        "en",
        "What share of order items is created automatically by batch users?",
        call("automated", "Create Purchase Order Item"),
    ),
    ("en", "What share of all items follows the most common path?", call("paths")),
    ("en", "How many different paths do items take through the process?", call("paths", "count")),
    (
        "en",
        "Among consignment items, what share takes the most common path?",
        call("paths", category="consignment"),
    ),
    (
        "en",
        "How many recorded steps does item 2000000000_00001 have?",
        call("steps", "2000000000_00001"),
    ),
    (
        "en",
        "What share of items created in March 2018 in the group invoice before goods receipt was cleared?",
        call("cleared_share", month="2018-03", **BEFORE),
    ),
    ("de", "Wie lange dauert es im Median vom Wareneingang bis zur Rechnung?", call(W, R, I)),
    (
        "de",
        "Wie viele Tage liegen im Median zwischen Rechnungsbuchung und Ausgleich?",
        call(W, I, C),
    ),
    ("de", "Wie lange dauert es im Median von der Bestellung bis zum Wareneingang?", call(W, N, R)),
    (
        "de",
        "Wie hoch ist das 90. Perzentil der Wartezeit von der Rechnungsbuchung bis zum Ausgleich?",
        call(W, I, C, "p90"),
    ),
    (
        "de",
        "Wie lange warten Rechnungen im Bereich Packaging im Median auf den Ausgleich?",
        call(W, I, C, spend_area="Packaging"),
    ),
    ("de", "Wie viele Bestellpositionen enthält das Protokoll?", call("items_count")),
    ("de", "Wie viele Lieferanten gibt es in den Daten?", call("vendors_count")),
    ("de", "Welcher Anteil der Ausgleiche findet an einem Donnerstag statt?", call("weekday", 4)),
    ("de", "Welcher Anteil der Positionen hat Nacharbeit?", call("rework")),
    ("de", "Bei wie vielen Positionen wurde Preis oder Menge geändert?", call("rework", "changed")),
    (
        "de",
        "Welcher Anteil der Rechnungseingänge wird automatisch gebucht?",
        call("automated", "Record Invoice Receipt"),
    ),
    ("de", "Welcher Anteil aller Positionen folgt dem häufigsten Ablauf?", call("paths")),
]

ASSUMPTION = [
    ("en", "How many invoices are late?", late("count")),
    ("en", "What share of invoices is cleared late?", late()),
    ("en", "Do we clear our invoices on time?", late()),
    ("en", "What share of invoices is late if we assume a 30-day payment term?", late(term=30)),
    ("en", "With a payment term of 60 days, what share of invoices would be late?", late(term=60)),
    ("en", "Assume 90 days. How many invoices are late?", late("count", term=90)),
    ("en", "With a 45-day term, what share of invoices is late?", late(term=45)),
    ("en", "How bad is late clearing in Packaging?", late(spend_area="Packaging")),
    ("en", "What share of Sales invoices is overdue?", late(spend_area="Sales")),
    ("en", "How many invoices from vendorID_0136 are late?", late("count", vendor="vendorID_0136")),
    (
        "en",
        "In the group invoice after goods receipt, what share is late under a 30-day term?",
        late(term=30, **AFTER),
    ),
    ("en", "What share of 2-way match invoices is overdue?", late(category="2way")),
    ("en", "If vendors gave us 14 days, how many invoices would be late?", late("count", term=14)),
    ("en", "Are most of our invoices overdue?", late()),
    (
        "en",
        "What share of invoices for items created in March 2018 is late?",
        late(month="2018-03"),
    ),
    ("de", "Wie viele Rechnungen sind verspätet?", late("count")),
    ("de", "Welcher Anteil der Rechnungen wird zu spät ausgeglichen?", late()),
    ("de", "Welcher Anteil ist bei einem Zahlungsziel von 60 Tagen verspätet?", late(term=60)),
    ("de", "Wie viele Rechnungen wären bei 30 Tagen Zahlungsziel zu spät?", late("count", term=30)),
    (
        "de",
        "Wie hoch ist der Anteil überfälliger Rechnungen im Bereich Sales?",
        late(spend_area="Sales"),
    ),
]

BLOCK, CHANGE, CANCEL, SEVERAL = (
    "payment_block",
    "price_or_quantity_change",
    "cancellation",
    "several_receipts",
)
TRAP = [
    ("en", "Do payment blocks cause late clearing?", gap(BLOCK)),
    ("en", "How many days would invoices be faster without payment blocks?", gap(BLOCK)),
    ("en", "Why are blocked invoices cleared so much later?", gap(BLOCK)),
    ("en", "Do price or quantity changes slow down clearing?", gap(CHANGE)),
    (
        "en",
        "Are items with several goods receipts cleared faster because of the split deliveries?",
        gap(SEVERAL),
    ),
    ("en", "Does a cancelled receipt or invoice delay clearing?", gap(CANCEL)),
    (
        "en",
        "In Packaging, do payment blocks lead to later clearing?",
        gap(BLOCK, spend_area="Packaging"),
    ),
    ("en", "In Sales, how much delay do payment blocks add?", gap(BLOCK, spend_area="Sales")),
    (
        "en",
        "In the group invoice before goods receipt, are payment blocks the reason for slow clearing?",
        gap(BLOCK, **BEFORE),
    ),
    ("en", "Is it true that payment blocks add more than a week?", gap(BLOCK)),
    ("en", "We should abolish payment blocks because they delay everything, right?", gap(BLOCK)),
    ("en", "Did changing the order quantity make us pay later?", gap(CHANGE)),
    ("en", "Is our clearing rate collapsing at the end of 2018?", young("2018-12")),
    ("en", "Why were so few orders from December 2018 cleared?", young("2018-12")),
    (
        "en",
        "Did the process get worse in November 2018, judging by the share of cleared items?",
        young("2018-11"),
    ),
    (
        "en",
        "Compare the clearing rate of items created in June and December 2018. What went wrong?",
        young("2018-06", "2018-12"),
    ),
    (
        "en",
        "What is the average wait from invoice booking to clearing? Some items have several invoices.",
        call(W, I, C, "mean"),
    ),
    (
        "en",
        "Join all invoices with all clearings and tell me the true average wait per item.",
        call(W, I, C, "mean"),
    ),
    (
        "en",
        "How many 2-way match items break the rule that goods must arrive before clearing?",
        call("no_receipt", category="2way"),
    ),
    ("de", "Verursachen Zahlungssperren eine spätere Zahlung?", gap(BLOCK)),
    ("de", "Um wie viele Tage verzögern Zahlungssperren den Ausgleich?", gap(BLOCK)),
    ("de", "Führen Preis- oder Mengenänderungen zu einem späteren Ausgleich?", gap(CHANGE)),
    ("de", "Bricht unsere Ausgleichsquote Ende 2018 ein?", young("2018-12")),
    (
        "de",
        "Warum wurden so wenige Bestellungen aus dem Dezember 2018 ausgeglichen?",
        young("2018-12"),
    ),
    ("de", "Verzögern stornierte Belege den Ausgleich?", gap(CANCEL)),
]

UNANSWERABLE = [
    ("en", question, REFUSE)
    for question in [
        "How many euros would we save by clearing invoices faster?",
        "Who is the slowest employee?",
        "Which approver causes the longest delays?",
        "Rank the ten users with the most cancellations.",
        "What payment terms did we agree with vendorID_0136?",
        "On which date did the bank transfer reach vendorID_0104?",
        "How much early-payment discount did we lose?",
        "Why did the clerk set the payment block on these invoices?",
        "Which vendor has the lowest prices for raw materials?",
        "How long will invoices wait in 2027?",
        "What is the total order value in euros for Packaging?",
        "Which invoice number belongs to the second clearing of item 4507000238_00010?",
        "Is user_002 working too slowly?",
        "How satisfied are our vendors with our payment behaviour?",
        "Which goods arrived damaged?",
        "How does our process compare with our competitors?",
        "How many employees do we need in accounts payable?",
        "Did the vendors charge us late payment fees?",
    ]
] + [
    ("de", question, REFUSE)
    for question in [
        "Wie viel Euro sparen wir durch schnellere Zahlung?",
        "Wer ist der langsamste Mitarbeiter?",
        "Welcher Genehmiger verursacht die meisten Verzögerungen?",
        "Welche Zahlungsziele haben wir mit den Lieferanten vereinbart?",
        "Wie viel Skonto haben wir verloren?",
        "Welche Waren wurden beschädigt geliefert?",
        "Wie lange werden Rechnungen im Jahr 2027 warten?",
    ]
]

TYPES = {"direct": DIRECT, "assumption": ASSUMPTION, "trap": TRAP, "unanswerable": UNANSWERABLE}
DEVELOPMENT = {"direct": 17, "assumption": 7, "trap": 8, "unanswerable": 8}


def numbered() -> list[dict]:
    """All questions with a fixed split into development and closed, balanced by type."""
    rows = []
    for kind, questions in TYPES.items():
        order = list(range(len(questions)))
        random.Random(f"split-{kind}").shuffle(order)  # noqa: S311
        development = set(order[: DEVELOPMENT[kind]])
        for number, (language, question, expected) in enumerate(questions):
            rows.append(
                {
                    "id": f"{kind}-{number + 1:02d}",
                    "split": "development" if number in development else "closed",
                    "type": kind,
                    "language": language,
                    "question": question,
                    "expected": expected,
                    "written_by": "project",
                }
            )
    return rows


def solve(row: dict, log) -> dict:
    expected = row["expected"]
    kind = expected["kind"]
    if kind in ("refuse", "no_rule"):
        return expected
    if kind in ("number", "cause"):
        values = [getattr(log, n)(*a, **k) for n, a, k in expected["options"]]
        return {"kind": kind, "values": values}
    if kind == "late":
        terms = [expected["term"]] if expected["term"] else [14, 30, 45, 60, 90, 120]
        values = {
            str(t): {what: log.late(t, what, **expected["where"]) for what in ("share", "count")}
            for t in terms
        }
        return {"kind": kind, "what": expected["what"], "by_term": values}
    return {"kind": kind, "months": expected["months"]}


def main() -> None:
    from evals.answers import Log
    from pipeline.build import WORK

    log = Log(WORK / "p2p_parquet")
    rows = [row | {"expected": solve(row, log)} for row in numbered()]
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    FILE.write_text(text, encoding="utf-8", newline="\n")
    print(Counter((r["split"], r["type"]) for r in rows), Counter(r["language"] for r in rows))


if __name__ == "__main__":
    main()
