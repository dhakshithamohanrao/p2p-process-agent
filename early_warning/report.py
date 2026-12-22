"""Write the model card and its picture from the stored results.

uv run python -m early_warning.report
"""

from __future__ import annotations

import json
from pathlib import Path

from early_warning.run import PRODUCT, RESULTS

DOCS = RESULTS.parents[1]
CARD = DOCS / "model_card.md"
PICTURE = DOCS / "images" / "early_warning.png"


def render() -> str:
    r = json.loads(RESULTS.read_text(encoding="utf-8"))
    rule, vendor = r["against_best_rule"], r["against_vendor_rule"]
    model = rule["LightGBM"]
    order = sorted(rule, key=lambda name: -rule[name]["right_of_50"])
    table = "\n".join(
        f"| {name} | {rule[name]['right_of_50']:.1f} | {100 * rule[name]['top_tenth']:.0f}% |"
        for name in order
    )
    groups = "\n".join(
        f"| {name} | {row['n']:,} | {100 * row['promised']:.0f}% | {100 * row['happened']:.0f}% |"
        for name, row in r["vendors"].items()
    )
    hits = [week["LightGBM"] for week in r["by_week"]]
    low, high = r["calibration"][0], r["calibration"][-1]
    december = r["december"]
    against = vendor["LightGBM"]
    return f"""# Model card: early warning for stuck invoices

This page is written by `python -m early_warning.report` from the stored results.

## The result in short

**The product uses a simple rule, not the machine-learning model.** On {r["weeks"]} weeks that were
closed until every choice was fixed, LightGBM was right for {model["right_of_50"]:.1f} of 50
warnings a week. "{PRODUCT.capitalize()} first" was right for {rule[PRODUCT]["right_of_50"]:.1f}.
The gain is {model["gain"]:.1f}, with a 95% interval from {model["gain_low"]:.1f} to
{model["gain_high"]:.1f}, so it could be zero.
[Decision 003](decisions/003-what-stuck-means.md) said beforehand that the rule wins in that case.

![Right warnings per method, and promised against actual risk](images/early_warning.png)

| Method | Right of 50 | Stuck in the riskiest tenth |
|---|---:|---:|
{table}

Against the vendor's past late rate, the comparison planned first, the gain is
{against["gain"]:.1f} ({against["gain_low"]:.1f} to {against["gain_high"]:.1f}). In the riskiest
tenth of all open invoices, that rule is better than the model.

## What it is for

Every Monday it names up to 50 open invoices that a purchasing team should look at. An invoice is
stuck if it is not cleared 14 days after its vendor's usual date. It must not be used to judge
people, to judge vendors, or to pay automatically.

## Data

- BPI Challenge 2019, one company, 2018. {r["invoices"]:,} different invoices, seen
  {r["rows"]:,} times on the closed Mondays.
  {100 * r["stuck_share"]:.0f}% of these views ended stuck.
- Each Monday uses only what was known that morning. A test changes all later events and checks that
  no earlier input changes.
- User IDs are not used.

## Weak points

- **It got worse on new weeks.** On the tuning weeks LightGBM had 39.4 of 50 and a gain of 5.2 over
  the same rule. On the closed weeks it ranged from {min(hits)} to {max(hits)}.
- **December is harder:** {december["december"]["right_of_50"]:.1f} of 50, against
  {december["before"]["right_of_50"]:.1f} before. The stuck share was
  {100 * december["december"]["stuck_share"]:.0f}% instead of
  {100 * december["before"]["stuck_share"]:.0f}%.
- **The score is not a probability.** Where it says {100 * low["promised"]:.0f}%,
  {100 * low["happened"]:.0f}% got stuck. Where it says {100 * high["promised"]:.0f}%, it was
  {100 * high["happened"]:.0f}%. This was already visible on the tuning weeks and is not solved.
- **The end of the log cuts off results.** In the last weeks only invoices with a near deadline can
  be judged, so these weeks look easier or harder than they were.
- **The reasons explain the score, not the cause.** They are SHAP values: they show which facts
  moved the score, not why an invoice is stuck.

| Earlier results of the vendor | Views | Promised by the model | Got stuck |
|---|---:|---:|---:|
{groups}

## A note on the test

The closed weeks were calculated more than once. The first two runs gave 32.1 and 32.7, because the
database returned equal values in a changing order. That is fixed, and two runs now give identical
files. No choice was changed after the weeks were opened.

## Before real use

Use real due dates and payment terms instead of learned habits, test on another year, and let a
purchasing team record which warnings were useful.
"""


def draw(path: Path = PICTURE) -> None:
    from reports.charts import BLUE, GRID, INK, MUTED, _clean, _save, plt

    r = json.loads(RESULTS.read_text(encoding="utf-8"))
    rows = sorted(r["against_best_rule"].items(), key=lambda pair: pair[1]["right_of_50"])
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.2), layout="constrained")
    values = [row["right_of_50"] for _, row in rows]
    colors = [BLUE if name == PRODUCT else "#b8b8b8" for name, _ in rows]
    left.barh([name for name, _ in rows], values, color=colors, height=0.6)
    for y, value in enumerate(values):
        left.annotate(f"{value:.1f}", (value, y), (5, -4), textcoords="offset points")
    left.set_xticks([])
    left.set_title("Right warnings of 50 a week (blue: in use)", loc="left", weight="bold")
    _clean(left)
    left.tick_params(axis="y", colors=INK)

    groups = r["calibration"]
    right.plot([0, 100], [0, 100], color=MUTED, lw=1, ls="--")
    right.annotate("perfect", (52, 56), color=MUTED, ha="right")
    right.plot([100 * g["promised"] for g in groups], [100 * g["happened"] for g in groups],
               "o-", color=BLUE, lw=2, ms=8)  # fmt: skip
    right.set(xlim=(0, 100), ylim=(0, 100))
    right.set_xlabel("Model score, %", color=MUTED)
    right.set_ylabel("Really got stuck, %", color=MUTED)
    right.grid(color=GRID, lw=0.8)
    right.set_axisbelow(True)
    right.set_title("The model's score is not a probability", loc="left", weight="bold")
    _clean(right)
    _save(fig, path)


if __name__ == "__main__":
    CARD.write_text(render(), encoding="utf-8", newline="\n")
    draw()
