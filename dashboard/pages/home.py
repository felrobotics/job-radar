"""Home: overall numbers and the latest search."""

import pandas as pd
import streamlit as st
from ui import jobs, open_db, reload_button

from job_radar.explore import tag_options

reload_button()
st.title("Job Radar")
st.caption(
    "Remote ML, AI and Data jobs from public Ashby boards. Collect data in the terminal "
    "(`just discover`, `just search`, `just retry`, `just retag`); explore it here."
)

df = jobs()
open_jobs = df[df["is_open"]]
data_jobs = open_jobs[open_jobs["is_data_job"]]
with open_db() as db:
    companies = db.count_companies()
    fetched_ok = db.count_companies_fetched_ok()
    run = db.latest_run()


def tagged(tag: str) -> int:
    return int(data_jobs["location_tags"].map(lambda tags: tag in tags).sum())


new_data = int((data_jobs["first_seen_run_id"] == run["id"]).sum()) if run else 0

row1 = st.columns(4)
row1[0].metric("Companies", f"{companies:,}", border=True)
row1[1].metric("Boards fetched OK", f"{fetched_ok:,}", border=True)
row1[2].metric("Open jobs", f"{len(open_jobs):,}", border=True)
row1[3].metric("Data jobs", f"{len(data_jobs):,}", border=True)
row2 = st.columns(4)
row2[0].metric("Data jobs tagged Colombia", f"{tagged('Colombia'):,}", border=True)
row2[1].metric("Data jobs tagged LATAM", f"{tagged('LATAM'):,}", border=True)
row2[2].metric("Data jobs tagged Americas", f"{tagged('Americas'):,}", border=True)
row2[3].metric(
    "New data jobs in last search",
    f"{new_data:,}",
    help="Data jobs first seen in the latest run.",
    border=True,
)

if run:
    st.caption(
        f"Latest search: run {run['id']} ({run['status']}), started "
        f"{run['started_at'][:16].replace('T', ' ')} UTC - "
        f"{run['companies_succeeded']:,} of {run['companies_attempted']:,} boards OK, "
        f"{run['new_jobs']:,} new jobs, {run['closed_jobs']:,} closed, "
        f"{run['errors_count']:,} errors."
    )
else:
    st.info("No search yet. Run `just discover` and `just search` in the terminal.")


def counts(column: str) -> pd.DataFrame:
    rows = [
        (tag, int(data_jobs[column].map(lambda tags, t=tag: t in tags).sum()))
        for tag in tag_options(data_jobs, column)
    ]
    return pd.DataFrame(rows, columns=["Tag", "Data jobs"])


st.subheader("Open data jobs by tag")
cols = st.columns(3)
for col, (title, column) in zip(
    cols,
    [
        ("Job family", "job_families"),
        ("Location", "location_tags"),
        ("Technology group", "tech_groups"),
    ],
    strict=True,
):
    col.markdown(f"**{title}**")
    col.dataframe(counts(column), hide_index=True, width="stretch")
