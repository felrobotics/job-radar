"""Runs: history of searches and the boards that failed in each."""

import pandas as pd
import streamlit as st
from ui import open_db, reload_button

reload_button()
st.title("Runs")

with open_db() as db:
    runs = pd.DataFrame(db.list_runs())
if runs.empty:
    st.info("No searches yet. Run `just search` in the terminal.")
    st.stop()

st.dataframe(
    runs,
    hide_index=True,
    column_order=[
        "id",
        "started_at",
        "finished_at",
        "status",
        "companies_attempted",
        "companies_succeeded",
        "jobs_fetched",
        "new_jobs",
        "closed_jobs",
        "errors_count",
    ],
    column_config={
        "id": "Run",
        "started_at": "Started (UTC)",
        "finished_at": "Finished (UTC)",
        "status": "Status",
        "companies_attempted": "Boards tried",
        "companies_succeeded": "Boards OK",
        "jobs_fetched": "Jobs",
        "new_jobs": "New",
        "closed_jobs": "Closed",
        "errors_count": "Errors",
    },
)

run_id = st.selectbox("Show failed boards of run", runs["id"].tolist())
with open_db() as db:
    errors = pd.DataFrame(db.run_errors(int(run_id)))
if errors.empty:
    st.success("No failed boards in this run.")
else:
    st.dataframe(
        errors,
        hide_index=True,
        column_config={
            "company": "Company",
            "ashby_slug": "Board slug",
            "status_code": "HTTP status",
            "error": "Error",
            "fetched_at": "When (UTC)",
        },
    )
    st.caption("404 means the board no longer exists. Retry the others with `just retry`.")
