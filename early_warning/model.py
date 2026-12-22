"""Four simple rules, logistic regression and LightGBM, compared on later weeks.

The order of time is never broken: each Monday uses a model trained on results known by then.
The method is chosen on the tuning weeks, and the closed weeks are opened once.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from early_warning.table import FEATURES, GROUPS, NUMBERS

LIST_SIZE = 50  # what a purchasing team can check in a week
PER_VENDOR = 5  # without this, one vendor can fill the whole list
TUNE_FROM, TUNE_TO = 196.0, 224.0  # Mondays from 16 July to 13 August 2018
TEST_FROM = 245.0  # 3 September 2018, closed until the choice is made
DRAWS = 5_000


def tuning(rows: pd.DataFrame) -> pd.DataFrame:
    """Mondays for choosing the method. Every result is known before the closed weeks begin."""
    monday = rows["monday"]
    inside = (monday >= TUNE_FROM) & (monday <= TUNE_TO) & (rows["deadline"] < TEST_FROM)
    return rows[inside]


def closed(rows: pd.DataFrame) -> pd.DataFrame:
    return rows[(rows["monday"] >= TEST_FROM) & rows["judged"]]


def known_by(rows: pd.DataFrame, monday: float) -> pd.DataFrame:
    """Rows whose deadline has passed. Using "already cleared" instead would favour fast ones."""
    return rows[(rows["monday"] < monday) & (rows["deadline"] < monday)]


def walk_forward(rows: pd.DataFrame, wanted: pd.DataFrame, fit) -> np.ndarray:
    """Predict each Monday with a model trained that morning on all results known by then."""
    score = pd.Series(np.nan, index=wanted.index)
    for monday, week in wanted.groupby("monday"):
        model = fit(known_by(rows, monday))
        score.loc[week.index] = model.predict_proba(week[FEATURES])[:, 1]
    return score.to_numpy()


def rule_random(rows: pd.DataFrame) -> np.ndarray:
    return np.random.default_rng(2019).random(len(rows))


def rule_value(rows: pd.DataFrame) -> np.ndarray:
    return rows["value_rank"].to_numpy(float)


def rule_vendor(rows: pd.DataFrame) -> np.ndarray:
    """The vendor's past late rate. Equal rates are ordered by the closest deadline."""
    return rows["vendor_late_rate"].to_numpy(float) - 1e-6 * rows["days_to_deadline"].to_numpy(
        float
    )


def rule_deadline(rows: pd.DataFrame) -> np.ndarray:
    """Closest to its deadline first, which is the invoice that waits longest for its vendor."""
    return -rows["days_to_deadline"].to_numpy(float)


RULES = {
    "random": rule_random,
    "highest value": rule_value,
    "vendor late rate": rule_vendor,
    "closest deadline": rule_deadline,
}


def logistic(train: pd.DataFrame, seed: int = 2019):
    from sklearn.compose import make_column_transformer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    model = make_pipeline(
        make_column_transformer(
            (StandardScaler(), NUMBERS),
            (OneHotEncoder(handle_unknown="ignore", min_frequency=50), GROUPS),
        ),
        LogisticRegression(max_iter=200, alpha=10.0, random_state=seed),
    )
    return model.fit(train[FEATURES], train["stuck"])


def boosted(train: pd.DataFrame, seed: int = 2019):
    from lightgbm import LGBMClassifier

    model = LGBMClassifier(
        n_estimators=200, learning_rate=0.04, num_leaves=15, min_child_samples=200,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0,
        random_state=seed, n_jobs=6, deterministic=True, force_row_wise=True, verbose=-1,
    )  # fmt: skip
    return model.fit(train[FEATURES], train["stuck"])


MODELS = {"logistic regression": logistic, "LightGBM": boosted}


def pick_list(rows: pd.DataFrame, score: np.ndarray, size: int = LIST_SIZE) -> pd.DataFrame:
    """Each Monday's warning list: highest score first, with few invoices per vendor."""
    ranked = rows.assign(score=score).sort_values("score", ascending=False, kind="stable")
    place = ranked.groupby(["monday", "vendor"], observed=True).cumcount()
    return ranked[place < PER_VENDOR].groupby("monday").head(size)


def weekly_hits(rows: pd.DataFrame, score: np.ndarray, size: int = LIST_SIZE) -> pd.Series:
    """How many invoices on each Monday's list really got stuck."""
    return pick_list(rows, score, size).groupby("monday")["stuck"].sum()


def top_tenth(rows: pd.DataFrame, score: np.ndarray) -> float:
    count = max(1, len(rows) // 10)
    return float(rows["stuck"].to_numpy()[np.argsort(-score, kind="stable")[:count]].mean())


def week_interval(values: np.ndarray, block: int = 3, seed: int = 2019) -> tuple[float, float]:
    """Resample blocks of three neighbouring weeks: an open invoice can be on several lists."""
    n = len(values)
    starts = np.random.default_rng(seed).integers(0, n, (DRAWS, -(-n // block)))
    picks = ((starts[:, :, None] + np.arange(block)) % n).reshape(DRAWS, -1)[:, :n]
    low, high = np.quantile(values[picks].mean(axis=1), [0.025, 0.975])
    return float(low), float(high)


def evaluate(rows: pd.DataFrame, scores: dict[str, np.ndarray], against: str = "vendor late rate"):
    base = weekly_hits(rows, scores[against])
    found = {}
    for name, score in scores.items():
        hits = weekly_hits(rows, score)
        gap = (hits - base).to_numpy(float)
        low, high = week_interval(gap)
        found[name] = {
            "right_of_50": float(hits.mean()),
            "top_tenth": top_tenth(rows, score),
            "gain": float(gap.mean()),
            "gain_low": low,
            "gain_high": high,
        }
    return found


def calibration(probability: np.ndarray, stuck: np.ndarray, bins: int = 10) -> list[dict]:
    """In groups of similar risk: the average promise against what happened."""
    edges = np.linspace(0, 1, bins + 1)
    group = np.clip(np.digitize(probability, edges) - 1, 0, bins - 1)
    return [
        {
            "promised": float(probability[group == b].mean()),
            "happened": float(stuck[group == b].mean()),
            "n": int((group == b).sum()),
        }
        for b in range(bins)
        if (group == b).any()
    ]
