"""Job Radar dashboard: `just dashboard` (or `streamlit run dashboard/app.py`).

Explores the jobs stored by `just search` and records your reviews. It makes no
network calls: collection runs from the terminal.
"""

import streamlit as st

st.set_page_config(page_title="Job Radar", page_icon=":material/radar:", layout="wide")

page = st.navigation(
    [
        st.Page("pages/home.py", title="Home", icon=":material/home:", default=True),
        st.Page("pages/jobs.py", title="Jobs", icon=":material/work:"),
        st.Page("pages/my_jobs.py", title="My jobs", icon=":material/bookmark:"),
        st.Page("pages/companies.py", title="Companies", icon=":material/business:"),
        st.Page("pages/runs.py", title="Runs", icon=":material/history:"),
    ]
)
page.run()
