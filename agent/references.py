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
    r"\b[23]-(?:way|Wege)\b|\bp90\b|\b90th percentile\b|\b90\. Perzentil\b|\b95\s?%(?=[\s-]*"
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


# The longest real name in the log has 38 characters. A longer text may be a planted instruction.
LONGEST_NAME = 40
WITHHELD = {"en": "[long text, not shown]", "de": "[langer Text, nicht angezeigt]"}


def show(value: Any, path: str, language: str = "en") -> str:
    """Format by the field's name: shares as percent, days with one decimal, counts in thousands."""
    field = path.rsplit(".", 1)[-1]
    if isinstance(value, bool) or not isinstance(value, int | float):
        text = str(value)
        return text if len(text) <= LONGEST_NAME else WITHHELD[language]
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


def every_reference(results: dict[str, dict], language: str = "en") -> list[tuple[str, str]]:
    """All (reference, shown value) pairs of the results."""
    found: list[tuple[str, str]] = []
    for name, result in results.items():

        def walk(value: Any, path: str) -> None:
            if isinstance(value, dict):
                for key, inner in value.items():
                    walk(inner, f"{path}.{key}" if path else str(key))
            elif isinstance(value, list):
                for index, inner in enumerate(value):
                    label = index
                    if isinstance(inner, dict):
                        named = [str(inner[k]) for k in LABELS if inner.get(k) is not None]
                        same = [r for r in value if any(str(r.get(k)) in named[:1] for k in LABELS)]
                        label = named[0] if named and len(same) == 1 else index
                    walk(inner, f"{path}.{label}")
            elif value is not None and "}" not in path and "{" not in path:
                found.append((f"{{{{{name}.{path}}}}}", show(value, path, language)))  # noqa: B023

        walk(result["values"], "")
    return found


def offer(results: dict[str, dict], language: str = "en", most: int = 120) -> str:
    """The list for the model: what it may write, and what the reader will see."""
    lines = []
    for reference, shown in every_reference(results, language):
        unit = " days" if "days}}" in reference.rsplit(".", 1)[-1] else ""
        lines.append(f"{reference}{unit} shows: {shown}{unit}")
    if len(lines) > most:
        lines = [*lines[:most], f"... {len(lines) - most} more, in the results above"]
    return "\n".join(lines)


def tie_numbers(draft: str, question: str, results: dict[str, dict], language: str = "en") -> str:
    """Replace a typed number by its reference, if it is exactly one of the displayed values.

    Short numbers such as 3 fit too often by chance, so they stay typed and are rejected.
    """
    by_value: dict[str, list[str]] = {}
    for reference, shown in every_reference(results, language):
        # Models also write 14498 for 14,498.
        for text in {shown, re.sub(r"(?<=\d)[.,](?=\d{3}(?:\D|$))", "", shown)}:
            by_value.setdefault(text.replace(" ", ""), []).append(reference)
    allowed = set(NUMBER.findall(question))

    def tie(match: re.Match) -> str:
        text = match.group().replace(" ", "").replace("\u00a0", "")
        long = "%" in text or len(re.sub(r"\D", "", text)) >= 3
        fits = by_value.get(text, [])
        if long and len(fits) == 1 and match.group() not in allowed:
            return fits[0]
        return match.group()

    parts = re.split(r"(\{\{.*?\}\})", draft)
    typed = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*(?:\s?%)?(?![\w%])")
    return "".join(p if p.startswith("{{") else typed.sub(tie, p) for p in parts)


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
