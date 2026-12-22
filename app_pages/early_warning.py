import datetime as dt

import pandas as pd
import streamlit as st

from api.client import ServiceError, call

METHODS = {"rule": "Simple rule (in use)", "model": "LightGBM (experiment)"}
MONDAYS = [str(dt.date(2018, 9, 3) + dt.timedelta(weeks=w)) for w in range(20)]
FACTS = {
    "vendor_late_rate": "vendor's late rate", "vendor_recent_late_rate": "vendor's recent late rate",
    "vendor_known": "earlier results of the vendor", "vendor_usual_days": "vendor's usual days",
    "vendor_spread_days": "how much the vendor varies", "vendor_open": "vendor's open invoices",
    "all_late_rate": "late rate of all vendors", "days_since_booking": "days since booking",
    "days_to_deadline": "days to the deadline", "days_since_receipt": "days since the receipt",
    "no_receipt": "no receipt yet", "invoice_age": "age of the invoice",
    "booking_delay": "days until it was booked", "n_items": "number of items",
    "n_changes": "changes to the order", "block_released": "payment block released",
    "value_rank": "value compared with others", "category": "kind of order",
    "spend_area": "spend area",
}  # fmt: skip

st.markdown(
    "Up to 50 open invoices to check, as the list would have looked on that Monday. An invoice is "
    "**stuck** if it is not cleared 14 days after its vendor's usual date."
)
with st.container(horizontal=True, vertical_alignment="bottom"):
    monday = st.selectbox("Monday", MONDAYS, index=8, key="monday", width=180)
    method = st.segmented_control(
        "Method", list(METHODS), format_func=METHODS.get, default="rule", required=True,
        key="method",
    )  # fmt: skip


@st.cache_data(ttl="1h", max_entries=50)
def load(monday: str, method: str) -> dict:
    return call("GET", "/warnings", params={"monday": monday, "method": method})


try:
    result = load(monday, method)
    status = call("GET", "/status")
except ServiceError as error:
    st.error(str(error))
    st.stop()

if method == "model":
    st.warning(
        "The model did not clearly beat the simple rule in the final test, and its score is not a "
        "probability.",
        title="Experiment",
    )
rows = pd.DataFrame(result["values"]["warnings"])
rows["deadline"] = pd.to_datetime(rows["deadline"])
rows["booked"] = pd.to_datetime(rows["booked"])
if method == "model":
    rows["reasons"] = [
        [FACTS.get(reason["fact"], reason["fact"]) for reason in reasons]
        for reasons in rows["reasons"]
    ]
st.caption(f"{len(rows)} of {result['values']['n_open']:,} open invoices")
st.dataframe(
    rows, hide_index=True, height=460, alt="Open invoices to check, with their deadline",
    column_config={
        "order_id": "Order", "vendor": "Vendor",
        "n_items": "Items",
        "booked": st.column_config.DateColumn("Booked"),
        "deadline": st.column_config.DateColumn("Stuck after"),
        "days_left": st.column_config.NumberColumn("Days left", format="%.0f"),
        "vendor_late_rate": st.column_config.NumberColumn(
            "Vendor's late rate", format="percent", help="Share of its earlier invoices that got stuck"
        ),
        "score": st.column_config.NumberColumn("Score", format="%.2f", help="Not a probability"),
        "reasons": st.column_config.ListColumn(
            "What raised the score", help="Explains the score, not the cause"
        ),
    },
)  # fmt: skip
ready = bool(status["model"]) and status["questions_left"] > 0
if st.button(
    "Ask the agent about this list", icon=":material/chat:", disabled=not ready, key="ask_agent",
    help=None if ready else "This needs a language model, and none is set up or left for today.",
):  # fmt: skip
    st.session_state.ask_next = (
        f"Which invoices should I check on {monday}, and how sure is this warning list?"
    )
    st.switch_page("app_pages/ask.py")
with st.expander("What this list assumes", icon=":material/info:"):
    st.markdown("\n".join(f"- {note}" for note in result["assumptions"]))
