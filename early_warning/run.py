"""Build the table, measure the closed weeks and store the warning lists.

uv run python -m early_warning.run
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from early_warning import model as m
from early_warning.table import FEATURES, GROUPS, build, load
from pipeline.build import DATABASE, LIMITS, WORK

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results" / "early_warning.json"
LISTS = WORK / "warnings.json"
START = pd.Timestamp("2018-01-01")
REASONS = 3


def date(day: float) -> str:
    return str((START + pd.Timedelta(days=float(day))).date())


def explain(model, rows: pd.DataFrame) -> np.ndarray:
    """SHAP values, one row per invoice and one column per feature."""
    import shap

    values = shap.TreeExplainer(model).shap_values(rows[FEATURES])
    values = values[1] if isinstance(values, list) else values
    return values[..., 1] if values.ndim == 3 else values


def top_reasons(row: pd.Series, shap_values: np.ndarray) -> list[dict]:
    """The facts that raised this score most. Reasons for the prediction, not proven causes."""
    order = np.argsort(-shap_values)[:REASONS]
    return [
        {
            "fact": FEATURES[i],
            "value": str(row[FEATURES[i]])
            if FEATURES[i] in GROUPS
            else round(float(row[FEATURES[i]]), 3),
            "effect": round(float(shap_values[i]), 4),
        }
        for i in order
        if shap_values[i] > 0
    ]


def warning_lists(rows: pd.DataFrame, invoices: pd.DataFrame) -> list[dict]:
    """The list of every closed Monday as it would have looked that morning, results unknown."""
    lists = []
    for monday, week in rows[rows["monday"] >= m.TEST_FROM].groupby("monday"):
        model = m.boosted(m.known_by(rows, monday))
        week = week.reset_index(drop=True)
        chosen = m.pick_list(week, model.predict_proba(week[FEATURES])[:, 1])
        effects = explain(model, chosen)
        entries = []
        for (_, row), effect in zip(chosen.iterrows(), effects, strict=True):
            invoice = invoices.loc[row["row"]]
            entries.append(
                {
                    "order_id": invoice["order_id"],
                    "vendor": invoice["vendor"],
                    "n_items": int(invoice["n_items"]),
                    "booked": date(invoice["booked"]),
                    "deadline": date(invoice["deadline"]),
                    "risk": round(float(row["score"]), 4),
                    "reasons": top_reasons(row, effect),
                }
            )
        lists.append({"monday": date(monday), "n_open": len(week), "warnings": entries})
    return lists


def measure(rows: pd.DataFrame) -> dict:
    test = m.closed(rows)
    scores = {name: rule(test) for name, rule in m.RULES.items()}
    for name, fit in m.MODELS.items():
        scores[name] = m.walk_forward(rows, test, fit)
    chosen = scores["LightGBM"]
    stuck = test["stuck"].to_numpy()
    hits = {name: m.weekly_hits(test, score) for name, score in scores.items()}
    december = test["monday"] >= 336  # 3 December
    known = test["vendor_known"].to_numpy()
    groups = {"never seen": known == 0, "1 to 9 results": (known > 0) & (known < 10),
              "10 or more": known >= 10}  # fmt: skip
    return {
        "weeks": int(test["monday"].nunique()),
        "rows": len(test),
        "invoices": int(test["row"].nunique()),
        "stuck_share": float(stuck.mean()),
        "against_vendor_rule": m.evaluate(test, scores),
        "against_best_rule": m.evaluate(test, scores, "closest deadline"),
        "by_week": [
            {"monday": date(monday), "open": int((test["monday"] == monday).sum()),
             "stuck_share": float(stuck[test["monday"] == monday].mean())}
            | {name: int(h.loc[monday]) for name, h in hits.items()}
            for monday in sorted(test["monday"].unique())
        ],
        "december": {
            label: {
                "stuck_share": float(stuck[mask].mean()),
                "right_of_50": float(hits["LightGBM"][hits["LightGBM"].index.isin(
                    test.loc[mask, "monday"])].mean()),
            }
            for label, mask in (("before", ~december), ("december", december))
        },
        "vendors": {
            label: {"n": int(mask.sum()), "promised": float(chosen[mask].mean()),
                    "happened": float(stuck[mask].mean())}
            for label, mask in groups.items() if mask.any()
        },
        "calibration": m.calibration(chosen, stuck),
    }  # fmt: skip


def main() -> None:
    with duckdb.connect(str(DATABASE), read_only=True, config=LIMITS) as db:
        invoices, steps = load(db)
        last = db.execute(
            "SELECT max(time_local)::DATE FROM events WHERE activity = 'Clear Invoice'"
        ).fetchone()[0]
    end = float((pd.Timestamp(last) - START).days)
    table, rows = build(invoices, steps, end)
    result = measure(rows)
    RESULTS.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    LISTS.write_text(json.dumps(warning_lists(rows, table)), encoding="utf-8")
    for name, row in result["against_best_rule"].items():
        print(
            f"{name:22} {row['right_of_50']:.1f} of 50, "
            f"{row['gain']:+.1f} ({row['gain_low']:+.1f} to {row['gain_high']:+.1f})"
        )


if __name__ == "__main__":
    main()
