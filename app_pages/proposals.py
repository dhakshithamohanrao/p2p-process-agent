import streamlit as st

from api.client import ServiceError, call

try:
    status, found = call("GET", "/status"), call("GET", "/proposals")
except ServiceError as error:
    st.error(str(error))
    st.stop()

st.markdown("The agent only suggests. Nothing is saved until a person approves exactly this text.")
if message := st.session_state.pop("decided", None):
    st.success(message)

st.subheader("Waiting for a decision")
if not found["waiting"]:
    st.info("Nothing is waiting. Ask for a suggestion on the **Ask** page.")
for draft in found["waiting"]:
    key = draft["thread_id"]
    with st.form(f"form_{key}"):
        st.caption(f"Question: {draft['question']}")
        title = st.text_input("Title", draft["title"], max_chars=200, key=f"title_{key}")
        body = st.text_area("Text", draft["body"], height=320, max_chars=10_000, key=f"body_{key}")
        person = st.text_input("Your name", max_chars=100, key=f"person_{key}")
        comment = st.text_input("Comment (optional)", max_chars=1_000, key=f"comment_{key}")
        off = not status["can_approve"]
        with st.container(horizontal=True):
            yes = st.form_submit_button(
                "Approve and save", type="primary", disabled=off, key=f"yes_{key}"
            )
            no = st.form_submit_button("Reject", disabled=off, key=f"no_{key}")
        if off:
            st.caption("Approving is switched off on the public page.")
    if yes or no:
        try:
            decision = call(
                "POST", f"/proposals/{key}",
                json={"approved": yes, "person": person, "title": title, "body": body,
                      "comment": comment},
            )  # fmt: skip
        except ServiceError as error:
            st.error(str(error))
        else:
            words = {"saved": "The proposal is saved.", "rejected": "The proposal is rejected."}
            st.session_state.decided = words.get(decision["status"], "It could not be saved.")
            st.rerun()

st.subheader("Approved")
if not found["saved"]:
    st.caption("No proposal has been approved yet.")
for saved in found["saved"]:
    with st.expander(saved["title"]):
        st.markdown(saved["body"])
        st.caption(f"Approved by {saved['person']} on {saved['approved_at'][:10]}")
        if saved["comment"]:
            st.caption(f"Comment: {saved['comment']}")
