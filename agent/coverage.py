"""Does the evidence cover what the question names?

A model can drop a filter and give the number for all items as if it were the number for one group.
The number is then real and has evidence, but it answers another question. Only code sees that.
"""

from __future__ import annotations

import json
import re

MONTHS = {
    "january|januar": 1, "february|februar": 2, "march|märz": 3, "april": 4, "may|mai": 5,
    "june|juni": 6, "july|juli": 7, "august": 8, "september": 9, "october|oktober": 10,
    "november": 11, "december|dezember": 12,
}  # fmt: skip
GROUPS = {
    "2way": r"\b2[- ]?(?:way|wege)\b|\btwo-way\b",
    "consignment": r"\bconsignment|\bkonsignation",
}


def named_in(question: str, spend_areas: list[str]) -> dict[str, str]:
    """What the question names, as {value in the data: words for the model}."""
    found = {v: f"vendor {v}" for v in re.findall(r"\bvendorID_\d+\b", question)}
    for code, pattern in GROUPS.items():
        if re.search(pattern, question, re.IGNORECASE):
            found[code] = f"category {code}"
    # Case matters: "Sales" is an area, "sales" may be a word.
    for area in spend_areas:
        if re.search(rf"\b{re.escape(area)}\b", question) and area != "Others":
            found[area] = f"spend_area {area}"
    for names, number in MONTHS.items():
        for year in re.findall(rf"\b(?:{names})\s+(20\d\d)\b", question, re.IGNORECASE):
            month = f"{year}-{number:02d}"
            found[month] = f"month {month}"
    return found


def with_filters(args: dict, accepted: set[str], named: dict[str, str]) -> dict:
    """Set the filter that the question names, if it names exactly one value for that field."""
    fields: dict[str, list[str]] = {}
    for value, words in named.items():
        fields.setdefault(words.split(" ", 1)[0], []).append(value)
    chosen = {field: values[0] for field, values in fields.items() if len(values) == 1}
    fixed = args | {field: value for field, value in chosen.items() if field in accepted}
    # Models confuse the two kinds of group: {"category": "Logistics"} is a spend area.
    if "spend_area" in chosen and args.get("category") == chosen["spend_area"]:
        fixed.pop("category")
    return fixed


def left_out(named: dict[str, str], used: object) -> list[str]:
    """The named things that appear nowhere in the calls or in the evidence."""
    text = json.dumps(used, ensure_ascii=False, default=str)
    return [words for value, words in named.items() if value not in text]
