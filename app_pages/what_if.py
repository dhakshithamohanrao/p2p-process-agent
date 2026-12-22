import json
from pathlib import Path

import pandas as pd
import streamlit as st

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results" / "what_if.json"
NAMES = {
    "two_runs": "Second payment run a week",
    "block_limit": "Release blocks within two days",
    "both": "Both changes",
}


@st.cache_data
def load() -> dict:
    return json.loads(RESULTS.read_text(encoding="utf-8"))


study = load()
now = study["real"]["median_days"]
st.markdown(
    f"A simulation of the {study['checked_on']['n_items']:,} items booked in May and June 2018. "
    f"In reality, half of them were cleared within **{now:.0f} days** after booking."
)
with st.container(horizontal=True):
    for name, label in NAMES.items():
        found = study["ranges"][name]
        st.metric(label, f"{found['from_days']:.1f} to {found['to_days']:.1f} days", border=True,
                  help="Average days saved per item, over three assumed payment terms")  # fmt: skip
st.markdown(
    "**None of these changes solves the problem.** Even both together save only a few days. The "
    "long wait comes mostly from when each vendor is usually paid."
)

rows = pd.DataFrame(
    [
        {"change": NAMES[name], "term": f"{row['term_days']} days", **row["changes"][name]}
        for name in NAMES
        for row in study["scenarios"]
    ]
)
wide = rows.pivot(index="change", columns="term", values="days_saved").loc[list(NAMES.values())]
with st.card("Average days saved, by assumed payment term", height="content"):
    st.echarts_chart(
        {
            "legend": {"top": 0},
            "tooltip": {"valueFormatter": "%.1f days"},
            "grid": {"left": 4, "right": 40, "top": 36, "bottom": 4, "containLabel": True},
            "dataset": {"source": wide.reset_index()},
            "xAxis": {"type": "value", "show": False},
            "yAxis": {"type": "category", "inverse": True, "axisTick": {"show": False}},
            "series": [
                {
                    "type": "bar", "name": term, "encode": {"x": term, "y": "change"},
                    "label": {"show": True, "position": "right", "formatter": "%.1f"},
                }
                for term in wide.columns
            ],
        },
        height=320, key="saved", alt="Both changes together save three to four days on average",
    )  # fmt: skip

worst = max(row["largest_error"] for row in study["scenarios"])
with st.expander("How far to trust this", icon=":material/info:"):
    st.markdown(
        f"- With unchanged rules, the simulated median and 90th percentile are at most "
        f"{worst:.0%} away from the real ones. The limit was 10%, set beforehand.\n"
        "- It was fitted on January to April and checked on May and June.\n"
        "- The log has no due dates, so three payment terms are assumed.\n"
        "- A second run halves the wait for the next run, so its result is nearly simple "
        "arithmetic.\n"
        "- The block result assumes that a block really holds an item back. The like-for-like "
        "comparison calls that effect uncertain, so read it as an upper guess.\n"
        "- Days saved are not money saved."
    )
