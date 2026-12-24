import json
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "results"
REPO = "https://github.com/dhakshithamohanrao/p2p-process-agent/blob/main"
KINDS = {
    "direct": "Direct questions",
    "assumption": "Need an assumption, such as a payment term",
    "trap": "Traps, where the obvious answer is wrong",
    "unanswerable": "Cannot be answered with this data",
}


@st.cache_data
def load():
    warning = json.loads((RESULTS / "early_warning.json").read_text(encoding="utf-8"))
    lines = (ROOT / "evals" / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    return warning, Counter(json.loads(line)["type"] for line in lines)


warning, kinds = load()
st.subheader("The agent's answers")
answers = RESULTS / "agent.json"
if answers.exists():
    found = json.loads(answers.read_text(encoding="utf-8"))
    n = next(iter(found["runs"].values()))["n_questions"]
    st.info(
        f"These are the {n} development questions, which were also used to improve the agent. The "
        f"score is therefore too friendly. The other {sum(kinds.values()) - n} questions are still "
        "closed and will give the fair score.",
        title="Not the final test",
    )
    st.table(
        pd.DataFrame(
            [
                {
                    "System": name,
                    "Right": f"{run['n_correct']} of {run['n_questions']}",
                    **{KINDS[k].split(",")[0]: f"{a} of {b}" for k, (a, b) in run["by_kind"].items()},
                    "Wrong but sounds right": run["n_confidently_wrong"],
                    "Seconds per answer": round(run["median_seconds"]),
                }
                for name, run in found["runs"].items()
            ]
        ),
        hide_index=True, alt="Right answers by system and kind of question",
    )  # fmt: skip
    st.caption(f"Model: {found['model']}.")
else:
    st.info(
        f"No language model has answered the {sum(kinds.values())} test questions yet, so there is "
        "no score. This page will not show one before the test has run.",
        title="Not measured yet",
    )

st.subheader("Early warning")
rows = warning["against_best_rule"]
model, rule = rows["LightGBM"], rows["closest deadline"]
st.markdown(
    f"On {warning['weeks']} weeks nobody had looked at before, the simple rule was right for "
    f"**{rule['right_of_50']:.1f} of 50** warnings and LightGBM for "
    f"**{model['right_of_50']:.1f}**. The difference could still be zero (95% interval "
    f"{model['gain_low']:.1f} to {model['gain_high']:.1f}), so the simple rule is used."
)
hits = pd.DataFrame(
    [{"method": name, "right": row["right_of_50"]} for name, row in rows.items()]
).sort_values("right")
left, right = st.columns(2)
with left.card("Right warnings of 50 a week"):
    st.echarts_chart(
        {
            "dataset": {"source": hits},
            "tooltip": {"valueFormatter": "%.1f"},
            "grid": {"left": 4, "right": 40, "top": 8, "bottom": 8, "containLabel": True},
            "xAxis": {"type": "value", "show": False},
            "yAxis": {"type": "category", "axisTick": {"show": False}},
            "series": [
                {
                    "type": "bar", "name": "Right of 50", "barMaxWidth": 22,
                    "encode": {"x": "right", "y": "method"},
                    "label": {"show": True, "position": "right", "formatter": "%.1f"},
                }
            ],
        },
        height=300, key="hits", alt="LightGBM and logistic regression lead the simple rules by a little",
    )  # fmt: skip
with right.card("The model's score is not a probability"):
    groups = pd.DataFrame(warning["calibration"])
    st.echarts_chart(
        {
            "dataset": {"source": groups},
            "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
            "grid": {"left": 4, "right": 16, "top": 40, "bottom": 28, "containLabel": True},
            "xAxis": {
                "type": "value", "min": 0, "max": 1, "name": "Score", "nameLocation": "middle",
                "nameGap": 26, "axisLabel": {"formatter": "percent"},
            },
            "yAxis": {
                "type": "value", "min": 0, "max": 1, "name": "Got stuck",
                "axisLabel": {"formatter": "percent"},
            },
            "series": [
                {
                    "type": "line", "name": "Got stuck", "symbolSize": 8,
                    "encode": {"x": "promised", "y": "happened"},
                    "markLine": {
                        "silent": True, "symbol": "none",
                        "label": {"formatter": "perfect", "position": "insideEndTop"},
                        "data": [[{"coord": [0, 0]}, {"coord": [1, 1]}]],
                    },
                }
            ],
        },
        height=300, key="calibration", alt="High scores promise more than what happened",
    )  # fmt: skip

st.subheader("Read more")
st.markdown(
    f"- [What the data can and cannot answer]({REPO}/docs/decisions/001-what-the-data-cannot-answer.md)\n"
    f"- [Checks of the data]({REPO}/docs/data_report.md)\n"
    f"- [Model card of the early warning]({REPO}/docs/model_card.md)"
)
