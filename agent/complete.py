"""Add the facts that an honest answer needs and that a model tends to forget.

These sentences are fixed text with references, so their numbers come from the results like all
others. A draft with an invented number is still rejected: nothing here removes or corrects one.
"""

from __future__ import annotations

import re

from agent.references import REFERENCE, UnknownReference, fill, loose_numbers

# Words that keep a weak result weak, in English and German.
CAREFUL = re.compile(
    r"uncertain|unclear|not (?:clear|certain|proven|sure)|no clear|cannot (?:say|tell)|may\b|might"
    r"|unsicher|unklar|nicht (?:klar|sicher|eindeutig|belegt)"
    r"|kein(?:en)? (?:klar|eindeutig)|könnte",
    re.IGNORECASE,
)
GAP = ("simple_gap", "like_for_like_gap", "low", "high")
WEAK = {
    "uncertain": {"en": "The effect is uncertain.", "de": "Der Effekt ist unsicher."},
    "no clear effect": {"en": "There is no clear effect.", "de": "Es gibt keinen klaren Effekt."},
}
COMPARED = {
    "en": "The simple gap is {simple_gap} days. Compared with items of the same vendor and month "
    "it is {like_for_like_gap} days, with an interval from {low} to {high} days.",
    "de": "Der einfache Abstand beträgt {simple_gap} Tage. Im Vergleich mit Positionen desselben "
    "Lieferanten und Monats sind es {like_for_like_gap} Tage, mit einem Intervall von {low} bis "
    "{high} Tagen.",
}
TERM = {
    "en": "This assumes a payment term of {term_days} days, because the log contains none.",
    "de": "Das gilt für ein angenommenes Zahlungsziel von {term_days} Tagen, denn das Protokoll "
    "enthält keines.",
}
YOUNG = {
    "en": "Recent orders had less time to be cleared before the log ends, so a lower share does "
    "not show that the process got worse.",
    "de": "Junge Bestellungen hatten weniger Zeit bis zum Ausgleich, bevor das Protokoll endet. "
    "Ein kleinerer Anteil zeigt also keine Verschlechterung.",
}
YOUNG_FROM = "2018-10"  # nine in ten items are cleared within about 100 days of the invoice


def repair_ids(text: str, results: dict[str, dict]) -> str:
    """`wait-31252d` instead of `comp-31252d`: the code after the dash is unique, so use it."""
    by_code = {name.split("-")[1]: name for name in results}

    def fix(match: re.Match) -> str:
        name, path = match.groups()
        right = by_code.get(name.split("-")[1], name)
        return f"{{{{{right}.{path}}}}}"

    return REFERENCE.sub(fix, text)


def supported(text: str, question: str, results: dict[str, dict]) -> str:
    """Only the sentences without a typed number and without an unknown reference."""
    kept = []
    for sentence in re.split(r"(?<=[.!?])\s+(?![^{]*\}\})", text.strip()):
        try:
            fill(sentence, results)
        except UnknownReference:
            continue
        if not loose_numbers(sentence, question):
            kept.append(sentence)
    return " ".join(kept)


def complete(text: str, results: dict[str, dict], language: str) -> str:
    text = repair_ids(text, results)
    cited: dict[str, set[str]] = {}
    for name, path in REFERENCE.findall(text):
        cited.setdefault(name, set()).add(path)
    added = []
    for name, paths in cited.items():
        if name not in results:
            continue
        values, metric = results[name]["values"], results[name].get("metric")
        ref = {field: f"{{{{{name}.{field}}}}}" for field in (*GAP, "term_days")}
        if values.get("like_for_like_gap") is not None and not set(GAP) <= paths:
            added.append(COMPARED[language].format(**ref))
        if values.get("verdict") in WEAK and "verdict" not in paths and not CAREFUL.search(text):
            added.append(WEAK[values["verdict"]][language])
        if "term_days" in values and "term_days" not in paths:
            added.append(TERM[language].format(**ref))
        if metric == "completion" and any(
            month >= YOUNG_FROM for path in paths for month in re.findall(r"20\d\d-\d\d", path)
        ):
            added.append(YOUNG[language])
    return " ".join([text.strip(), *dict.fromkeys(added)])
