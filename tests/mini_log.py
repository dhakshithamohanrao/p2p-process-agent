"""A tiny log in the real file's format, small enough to check every number by hand."""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import quoteattr

CATEGORIES = {
    "before": "3-way match, invoice before GR",
    "after": "3-way match, invoice after GR",
    "2way": "2-way match",
    "consignment": "Consignment",
}
PO, VI = "Create Purchase Order Item", "Vendor creates invoice"
GR, IR, CL = "Record Goods Receipt", "Record Invoice Receipt", "Clear Invoice"

# (order, item, vendor, category, [(activity, UTC time, user), ...])
ITEMS = [
    # 1: goods 10 Jan, invoice 15 Jan (5 days), cleared 25 Jan (10 days)
    ("4001", "00010", "v1", "before", [
        (PO, "2018-01-02T09:00", "user_001"), (VI, "2018-01-12T22:59", "NONE"),
        (GR, "2018-01-10T09:00", "user_002"), (IR, "2018-01-15T09:00", "user_003"),
        (CL, "2018-01-25T09:00", "user_004")]),
    # 2: same order, cleared by the same click as item 1
    ("4001", "00020", "v1", "before", [
        (PO, "2018-01-02T09:00", "user_001"), (GR, "2018-01-10T09:00", "user_002"),
        (IR, "2018-01-15T09:00", "user_003"), (CL, "2018-01-25T09:00", "user_004")]),
    # 3: payment block, cleared after 30 days
    ("4002", "00010", "v1", "before", [
        (PO, "2018-01-03T09:00", "batch_01"), (GR, "2018-01-11T09:00", "user_002"),
        (IR, "2018-01-12T09:00", "user_003"),
        ("Remove Payment Block", "2018-02-01T09:00", "user_005"),
        (CL, "2018-02-11T09:00", "user_004")]),
    # 4: two invoices and two clearings, the case where a careless join gives a wrong number
    ("4003", "00010", "v2", "before", [
        (PO, "2018-01-04T09:00", "user_001"), (GR, "2018-01-10T09:00", "user_002"),
        (IR, "2018-01-10T09:00", "user_003"), (CL, "2018-01-20T09:00", "user_004"),
        (IR, "2018-03-01T09:00", "user_003"), (CL, "2018-03-11T09:00", "user_004")]),
    # 5: cleared without a goods receipt, a candidate rule violation
    ("4004", "00010", "v2", "before", [
        (PO, "2018-01-05T09:00", "user_001"), (IR, "2018-01-10T09:00", "user_003"),
        (CL, "2018-01-30T09:00", "user_004")]),
    # 6: young order, still open when the log ends
    ("4005", "00010", "v2", "before", [
        (PO, "2018-12-20T09:00", "user_001"), (GR, "2018-12-27T09:00", "user_002"),
        (IR, "2018-12-28T09:00", "user_003")]),
    # 7: price change and a cancelled receipt
    ("4006", "00010", "v3", "after", [
        (PO, "2018-02-01T09:00", "user_001"), ("Change Price", "2018-02-02T09:00", "user_001"),
        (GR, "2018-02-05T09:00", "user_002"),
        ("Cancel Goods Receipt", "2018-02-06T09:00", "user_002"),
        (GR, "2018-02-07T09:00", "user_002"), (IR, "2018-02-10T09:00", "user_003"),
        (CL, "2018-02-20T09:00", "user_004")]),
    # 8: 2-way match, where no goods receipt is required
    ("4007", "00010", "v3", "2way", [
        (PO, "2018-06-01T09:00", "user_001"), (IR, "2018-06-10T21:30", "user_003"),
        (CL, "2018-06-20T21:30", "user_004")]),
    # 9: consignment, which never has an invoice
    ("4008", "00010", "v4", "consignment", [
        (PO, "2018-03-01T09:00", "batch_02"), (GR, "2018-03-05T09:00", "user_002")]),
    # 10: impossible date and a deletion
    ("4009", "00010", "v4", "before", [
        (PO, "1948-01-26T22:59", "user_001"),
        ("Delete Purchase Order Item", "2018-03-02T09:00", "user_001")]),
]  # fmt: skip


def _tag(kind: str, key: str, value: str) -> str:
    return f"<{kind} key={quoteattr(key)} value={quoteattr(value)}></{kind}>"


def _trace(order: str, item: str, vendor: str, category: str, events: list) -> str:
    head = {
        "Spend area text": "CAPEX & SOCS",
        "Company": "companyID_0000",
        "Document Type": "Standard PO",
        "Sub spend area text": "Facility Management",
        "Purchasing Document": order,
        "Purch. Doc. Category name": "Purchase order",
        "Vendor": vendor,
        "Item Type": "Standard",
        "Item Category": CATEGORIES[category],
        "Spend classification text": "NPR",
        "Source": "sourceSystemID_0000",
        "Name": f"name_{vendor}",
        "Item": item,
        "concept:name": f"{order}_{item}",
    }
    text = "".join(_tag("string", k, v) for k, v in head.items())
    text += _tag("boolean", "GR-Based Inv. Verif.", str(category == "after").lower())
    text += _tag("boolean", "Goods Receipt", str(category != "2way").lower())
    for activity, when, user in events:
        text += "<event>" + _tag("string", "User", user) + _tag("string", "org:resource", user)
        text += _tag("string", "concept:name", activity)
        text += _tag("float", "Cumulative net worth (EUR)", "100.0")
        text += _tag("date", "time:timestamp", f"{when}:00.000Z") + "</event>"
    return f"<trace>{text}</trace>"


def write_log(path: Path, items: list = ITEMS) -> Path:
    body = "".join(_trace(*item) for item in items)
    name = _tag("string", "concept:name", "mini")
    path.write_text(f'<?xml version="1.0" encoding="UTF-8"?><log>{name}{body}</log>', "utf-8")
    return path
