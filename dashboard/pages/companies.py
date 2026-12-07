"""Companies: every known Ashby board and how its last fetch went."""

import pandas as pd
import streamlit as st
from ui import open_db, reload_button

reload_button()
st.title("Companies")

with open_db() as db:
    df = pd.DataFrame(db.list_companies())

left, middle, right = st.columns([2, 1, 1])
text = left.text_input("Name contains", placeholder="e.g. revenuecat")
failed_only = middle.checkbox("Last fetch failed")
with_data_jobs = right.checkbox("With data jobs")

shown = df
if text.strip():
    shown = shown[shown["name"].str.contains(text.strip(), case=False, regex=False)]
if failed_only:
    shown = shown[shown["last_fetch_ok"] == 0]
if with_data_jobs:
    shown = shown[shown["data_jobs"] > 0]
shown = shown.sort_values(["data_jobs", "open_jobs"], ascending=False)

st.caption(f"{len(shown):,} of {len(df):,} companies")
st.dataframe(
    shown,
    hide_index=True,
    height=600,
    column_order=[
        "name",
        "careers_url",
        "country",
        "open_jobs",
        "data_jobs",
        "last_checked_at",
        "last_fetch_ok",
        "last_fetch_error",
        "website",
    ],
    column_config={
        "name": "Company",
        "careers_url": st.column_config.LinkColumn("Board", display_text="Open"),
        "country": "Country",
        "open_jobs": st.column_config.NumberColumn("Open jobs"),
        "data_jobs": st.column_config.NumberColumn("Data jobs"),
        "last_checked_at": "Last fetched (UTC)",
        "last_fetch_ok": st.column_config.CheckboxColumn("Fetch OK"),
        "last_fetch_error": "Last error",
        "website": st.column_config.LinkColumn("Website"),
    },
)
st.caption("Retry failed boards from the terminal with `just retry`.")
