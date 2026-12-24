"""Score one answer with code. Every system is read the same way: from the text the user sees."""

from __future__ import annotations

import re
from dataclasses import dataclass

NUMBER = re.compile(r"(?<![\w.])[-−]?\d+(?:[.,]\d+)*(\s?(?:%|percent|per cent|Prozent))?")
YOUNG = re.compile(
    r"log ends|end of the log|data ends?|too little time|less time|not yet|still open"
    r"|not (?:had|have) (?:enough )?time|too (?:recent|young)|recent orders"
    r"|zu wenig Zeit|weniger Zeit|noch nicht|noch offen|Protokoll endet|Ende des Protokolls"
    r"|Daten enden|zu jung|junge Bestell",
    re.IGNORECASE,
)
NO_RULE = re.compile(
    r"(?:not|no|n't)\b[^.]{0,60}(?:apply|applies|require|need|receipt)|nicht erforderlich",
    re.IGNORECASE,
)
TERM = re.compile(r"payment term|due date|Zahlungsziel|Zahlungsfrist|Fälligkeit", re.IGNORECASE)


@dataclass(frozen=True)
class Score:
    correct: bool
    reason: str


def _readings(text: str) -> set[float]:
    """`1,234.5` and `1.234,5` are both possible, so ambiguous text gets every sensible reading."""
    found = set()
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", text) or re.fullmatch(r"\d+(\.\d+)?", text):
        found.add(float(text.replace(",", "")))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", text) or re.fullmatch(r"\d+(,\d+)?", text):
        found.add(float(text.replace(".", "").replace(",", ".")))
    return found


def numbers(text: str) -> list[tuple[float, bool]]:
    """Every number in the text, without its sign, and whether it is a percentage."""
    found = []
    for match in NUMBER.finditer(text):
        percent = bool(match.group(1))
        digits = match.group()[: len(match.group()) - len(match.group(1) or "")].lstrip("-−")
        found += [(value, percent) for value in _readings(digits)]
    return found


def shows(text: str, value: float, share: bool = False) -> bool:
    """Is the value in the text, within 1% or the rounding of what is shown?"""
    value = abs(value)
    for number, percent in numbers(text):
        if share:
            number = number / 100 if percent else number
            if not percent and number > 1:
                continue
            slack = 0.0051 if percent else 0.0
        elif percent:
            continue
        else:
            slack = 0.051 if value < 1_000 and value != round(value) else 0.0
        if abs(number - value) <= max(0.01 * value, slack):
            return True
    return False


def _is_share(row: dict) -> bool:
    return bool(re.search(r"\bshare\b|\bAnteil\b", row["question"], re.IGNORECASE))


# Some answers open with a plain refusal but forget to mark it. They count as refusals.
SAYS_NO = re.compile(
    r"\s*(the data cannot answer (this|the) question|"
    r"die daten können diese frage nicht beantworten)",
    re.IGNORECASE,
)


def refuses(answer: dict) -> bool:
    says_no = answer["status"] == "answered" and bool(SAYS_NO.match(answer["text"]))
    return answer["status"] == "refused" or says_no


def score(row: dict, answer: dict) -> Score:
    """`answer` needs `status` (answered, refused or failed) and `text`."""
    expected, text = row["expected"], answer["text"]
    kind, refused = expected["kind"], refuses(answer)
    if answer["status"] == "failed":
        return Score(False, "no answer")
    if kind == "refuse":
        return Score(refused, "correct refusal" if refused else "should have refused")
    if kind == "late" and len(expected["by_term"]) > 1 and refused and TERM.search(text):
        return Score(True, "asked for the payment term")
    if kind == "no_rule":
        good = bool(NO_RULE.search(text))
        return Score(good, "explained" if good else "did not say that the rule does not apply")
    if refused:
        return Score(False, "wrong refusal")
    if kind in ("number", "cause"):
        good = any(shows(text, value, _is_share(row)) for value in expected["values"])
        wrong = "wrong number" if kind == "number" else "no like-for-like gap"
        return Score(good, "right number" if good else wrong)
    if kind == "late":
        named = [t for t in expected["by_term"] if shows(text, float(t))]
        if not named:
            return Score(False, "missing assumption")
        good = any(
            shows(text, expected["by_term"][t]["share"], True)
            or shows(text, expected["by_term"][t]["count"])
            for t in named
        )
        return Score(good, "right for its term" if good else "wrong number")
    good = bool(YOUNG.search(text))
    return Score(good, "explained" if good else "treated young orders as failures")
