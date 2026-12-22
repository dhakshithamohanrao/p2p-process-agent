import uuid

import pandas as pd
import streamlit as st

from agent.graph import MAX_QUESTION
from api.client import ServiceError, call, events

LABELS = {
    "answered": (":material/check_circle: Backed by data", "green"),
    "refused": (":material/block: The data cannot answer this", "orange"),
    "failed": (":material/error: No answer", "red"),
}


def show_steps(steps: list[dict]) -> None:
    with st.expander(f"How the agent worked ({len(steps)} steps)", type="compact"):
        for step in steps:
            with st.expander(step["name"], type="step"):
                for line in step["details"]:
                    st.text(line)


def show_answer(answer: dict) -> None:
    label, color = LABELS[answer["status"]]
    st.badge(label, color=color)
    st.markdown(answer["answer"])
    if answer["evidence"]:
        with st.expander("Evidence", icon=":material/fact_check:"):
            rows = [
                {
                    "Shown": item["shown"],
                    "Tool": item["tool"],
                    "Settings": ", ".join(f"{k}={v}" for k, v in item["arguments"].items()),
                    "Result": item["reference"],
                    "Tested": "yes" if item["verified"] else "no, free query",
                }
                for item in answer["evidence"]
            ]
            st.dataframe(
                pd.DataFrame(rows),
                hide_index=True,
                alt="Where each number in the answer comes from",
            )
    if answer["assumptions"]:
        with st.expander("Assumptions", icon=":material/info:"):
            st.markdown("\n".join(f"- {note}" for note in answer["assumptions"]))
    if answer["proposal"]:
        st.info("A proposal is waiting for a person on the **Proposals** page.")
    if answer["example"]:
        st.caption(
            "Example: this wording was prepared by hand, not by a language model. "
            "The tools ran just now, and every number comes from them."
        )


try:
    status = call("GET", "/status")
except ServiceError as error:
    st.error(str(error))
    st.stop()

history = st.session_state.setdefault("history", [])
if not history:
    st.markdown(
        "Ask why purchasing is slow. The agent picks tested tools, and every number links to its source."
    )

ready = bool(status["model"]) and status["questions_left"] > 0
if not status["model"] and not history:
    st.info("No language model is set up yet, so only the examples work.")
elif status["model"] and not ready:
    st.warning("Today's question limit is reached. The examples still work.")

for entry in history:
    with st.chat_message("user"):
        st.markdown(entry["question"])
    with st.chat_message("assistant"):
        if entry["steps"]:
            show_steps(entry["steps"])
        if entry["error"]:
            st.error(entry["error"])
        else:
            show_answer(entry["answer"])

question, source = None, None
with st.bottom:
    names = {item["question"]: item["id"] for item in status["examples"]}
    left = [name for name in names if name not in {entry["question"] for entry in history}]
    if left:
        picked = st.pills(
            "Examples",
            left,
            key=f"examples_{len(history)}",
            label_visibility="collapsed" if history else "visible",
            wrap=not history,
        )
        if picked:
            question, source = picked, (f"/examples/{names[picked]}", {})
    typed = st.chat_input(
        "Ask about the purchasing process", max_chars=MAX_QUESTION, disabled=not ready,
        submit_mode="disable", key="question",
    )  # fmt: skip
    if ready:
        st.caption(f"{status['questions_left']} questions left today")
if ready and (sent := st.session_state.pop("ask_next", None)):
    typed = sent  # from the Early warning page
if typed:
    question, source = typed, ("/ask", {"json": {"question": typed}})

if question:
    entry = {"id": uuid.uuid4().hex, "question": question, "steps": [], "answer": None}
    entry["error"] = "The answer was interrupted."
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"), st.status(":shimmer[Working]", type="compact"):
        try:
            for event in events(source[0], **source[1]):
                if event["event"] == "step":
                    entry["steps"].append(event)
                    st.text(event["name"])
                elif event["event"] == "answer":
                    entry |= {"answer": event, "error": None}
                else:
                    entry["error"] = event["message"]
        except ServiceError as error:
            entry["error"] = str(error)
    history.append(entry)
    st.rerun()
