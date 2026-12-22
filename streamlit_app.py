"""The app. Start the service and the pages together with `uv run python serve.py`."""

import streamlit as st

page = st.navigation(
    [
        st.Page(
            "app_pages/ask.py", title="Ask", icon=":material/chat:", default=True,
            help="Ask why the purchasing process is slow and see the evidence behind each number.",
        ),
        st.Page(
            "app_pages/process_map.py", title="Process map", icon=":material/account_tree:",
            help="How order items move through the process, and how long each step takes.",
        ),
        st.Page(
            "app_pages/early_warning.py", title="Early warning", icon=":material/notifications:",
            help="Open invoices to check on a Monday, because they may get stuck.",
        ),
        st.Page(
            "app_pages/what_if.py", title="What if", icon=":material/science:",
            help="How many days a second payment run or a faster block release might save.",
        ),
        st.Page(
            "app_pages/proposals.py", title="Proposals", icon=":material/task_alt:",
            help="Approve, edit or reject the changes the agent suggests.",
        ),
        st.Page(
            "app_pages/quality.py", title="Quality", icon=":material/verified:",
            help="What was tested, how well it works and where it fails.",
        ),
    ],
    position="top",
)  # fmt: skip
st.title(page.title)
page.run()
st.caption(
    "Built by Dhakshitha Mohan Rao · "
    "[Code](https://github.com/dhakshithamohanrao/p2p-process-agent) · "
    "Data: [BPI Challenge 2019](https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853), "
    "CC BY 4.0, anonymized"
)
