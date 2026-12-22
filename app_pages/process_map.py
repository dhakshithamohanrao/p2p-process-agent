import json
from pathlib import Path

import pandas as pd
import streamlit as st

RESULTS = Path(__file__).resolve().parents[1] / "docs" / "results"
NAMES = {
    "3way_before": "Invoice after receipt",
    "3way_after": "Invoice before receipt allowed",
    "consignment": "Consignment",
    "2way": "No goods receipt",
}


@st.cache_data
def load() -> dict:
    return json.loads((RESULTS / "process_map.json").read_text(encoding="utf-8"))


maps = load()
with st.container(horizontal=True, vertical_alignment="bottom"):
    category = st.segmented_control(
        "Kind of order", list(maps), format_func=NAMES.get, default=next(iter(maps)),
        required=True, key="category", bind="query-params",
    )  # fmt: skip
    areas = maps[category]["areas"]
    area = st.selectbox("Spend area", ["All", *areas], key="area", width=220)
    least = st.slider("Hide steps below this share of items, %", 1, 50, 10, key="least", width=300)

chosen = maps[category]["all"] if area == "All" else areas[area]
steps = pd.DataFrame(chosen["steps"], columns=["source", "target", "n", "median_days"])
steps["share"] = steps["n"] / chosen["n_items"]
steps = steps[steps["share"] >= least / 100]
st.caption(
    f"{chosen['n_items']:,} order items. The percentage says how often the step happens per item, "
    f"and d is the median number of days. {maps[category]['n_left_out']:,} very long items of this kind are left out."
)
if steps.empty:
    st.info("No step is this common. Move the slider to the left.")
    st.stop()

ids = {name: f"n{i}" for i, name in enumerate(pd.unique(steps[["source", "target"]].stack()))}
lines = ["flowchart TD"]
lines += [f'{key}["{name}"]' for name, key in ids.items()]
lines += [
    f'{ids[s.source]} -->|"{s.share:.0%}, {s.median_days:.0f} d"| {ids[s.target]}'
    for s in steps.itertuples()
]
slowest = steps.loc[steps["median_days"].idxmax()]
st.mermaid_chart(
    "\n".join(lines),
    alt=f"Process map. The slowest step is from {slowest.source} to {slowest.target}, "
    f"{slowest.median_days:.0f} days",
)
with st.expander("Show as a table", icon=":material/table:"):
    st.dataframe(
        steps, hide_index=True, alt="Every step on the map with its share and median days",
        column_config={
            "source": "From", "target": "To",
            "n": st.column_config.NumberColumn("Times", format="localized"),
            "share": st.column_config.NumberColumn("Per item", format="percent"),
            "median_days": st.column_config.NumberColumn("Median days", format="%.1f"),
        },
    )  # fmt: skip
