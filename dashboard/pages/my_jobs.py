"""My jobs: everything you have reviewed, by status."""

import pandas as pd
import streamlit as st
from ui import job_detail, open_db, reload_button, selectable_table

from job_radar.explore import REVIEW_LABELS
from job_radar.storage.database import REVIEW_STATUSES

reload_button()
st.title("My jobs")

with open_db() as db:
    reviews = pd.DataFrame(db.list_reviews())
if reviews.empty:
    st.info("No reviews yet. Open a job on the Jobs page and save a review.")
    st.stop()

reviews = reviews.rename(columns={"job_id": "id"})
reviews["is_open"] = reviews["is_open"].astype(bool)
counts = reviews["status"].value_counts()
statuses = [s for s in REVIEW_STATUSES if s in counts]
status = st.segmented_control(
    "Status",
    options=statuses,
    format_func=lambda s: f"{REVIEW_LABELS[s]} ({counts[s]})",
    default="SAVED" if "SAVED" in statuses else statuses[0],
    required=True,
)
shown = reviews[reviews["status"] == status]
selected = selectable_table(
    shown,
    "my_jobs_table",
    columns=["title", "company", "location_raw", "notes", "updated_at", "is_open", "job_url"],
    column_config={
        "title": st.column_config.TextColumn("Title", width="large"),
        "company": "Company",
        "location_raw": "Location",
        "notes": st.column_config.TextColumn("Notes", width="large"),
        "updated_at": "Updated (UTC)",
        "is_open": st.column_config.CheckboxColumn("Still open"),
        "job_url": st.column_config.LinkColumn("Posting", display_text="Open"),
    },
)
if selected is not None:
    job_detail(selected)
