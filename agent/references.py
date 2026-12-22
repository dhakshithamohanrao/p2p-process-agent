"""The model writes `{{wait-3fa1c2.median_days}}`; code fills in the value.

A second check rejects every digit in a draft that is neither inside a reference nor part of the
user's question. So an invented number cannot reach the user.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

REFERENCE = re.compile(r"\{\{\s*([a-z]+-[0-9a-f]{6})\.([^{}]+?)\s*\}\}")
ANY_BRACES = re.compile(r"\{\{.*?\}\}|\{\{|\}\}", re.DOTALL)
NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*")
# Digits that are names, not measurements.
NAMES = re.compile(
    r"\b[23]-(?:way|Wege)\b|\b90th percentile\b|\b90\. Perzentil\b|\b95\s?%(?=[\s-]*"
    r"(?:confidence |Konfidenz)?interval)|\bBPI Challenge 2019\b",
    re.IGNORECASE,
)
# A row of a list can be named by one of these fields instead of its position.
LABELS = ("term_days", "month", "weekday", "rule", "activity", "category", "name")


class UnknownReference(ValueError):
    """The draft points to a value that no tool returned."""


@dataclass(frozen=True)
class Evidence:
    reference: str
    value: Any
    shown: str
    tool: str
    arguments: dict[str, Any]
    filters: dict[str, Any]
    n_items: int | None
    assumptions: list[str]
    verified: bool


def look_up(values: Any, path: str) -> Any:
    """Follow `months.2018-03.share_cleared` or `variants.0.share` to one single value."""
    current = values
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        elif isinstance(current, list):
            rows = [r for r in current if any(str(r.get(label)) == part for label in LABELS)]
            if len(rows) != 1:
                raise UnknownReference(f"no single row {part!r} in {path!r}")
            current = rows[0]
        else:
            raise UnknownReference(f"no field {part!r} in {path!r}")
    if isinstance(current, dict | list) or current is None:
        raise UnknownReference(f"{path!r} is not a single value")
    return current


def show(value: Any, path: str, language: str = "en") -> str:
    """Format by the field's name: shares as percent, days with one decimal, counts in thousands."""
    field = path.rsplit(".", 1)[-1]
    if isinstance(value, bool) or not isinstance(value, int | float):
        return str(value)
    if field.startswith("share"):
        percent = 100 * value
        text = f"{percent:.1f}%" if abs(percent) < 10 else f"{percent:.0f}%"
    elif isinstance(value, int):
        text = f"{value:,}"
    else:
        text = f"{value:,.1f}"
    if language == "de":
        text = text.translate(str.maketrans(",.", ".,")).replace("%", " %")
    return text


def fill(draft: str, results: dict[str, dict], language: str = "en") -> tuple[str, list[Evidence]]:
    """Replace every reference by its value and list the evidence behind it."""
    evidence: dict[str, Evidence] = {}

    def replace(match: re.Match) -> str:
        result_id, path = match.groups()
        result = results.get(result_id)
        if result is None:
            raise UnknownReference(f"no result {result_id!r} in this answer")
        value = look_up(result["values"], path)
        shown = show(value, path, language)
        reference = f"{result_id}.{path}"
        evidence[reference] = Evidence(
            reference, value, shown, result["tool"], result["arguments"], result["filters"],
            result["values"].get("n_items"), result["assumptions"], result["verified"],
        )  # fmt: skip
        return shown

    text = REFERENCE.sub(replace, draft)
    if left := ANY_BRACES.search(text):
        raise UnknownReference(f"{left.group()!r} is not a valid reference")
    return text, list(evidence.values())


def loose_numbers(draft: str, question: str) -> list[str]:
    """Numbers the model typed itself. The user's own numbers may be repeated."""
    allowed = set(NUMBER.findall(question))
    text = NAMES.sub(" ", REFERENCE.sub(" ", draft))
    return [number for number in NUMBER.findall(text) if number not in allowed]
