"""Jobs: filter the stored jobs, click one to see its details and review it."""

import streamlit as st
from ui import job_detail, jobs, open_db, reload_button, review_statuses, selectable_table

from job_radar.explore import NO_LEVEL, REVIEW_LABELS, JobFilters, apply_filters, tag_options

reload_button()
df = jobs()
with open_db() as db:
    run = db.latest_run()

sb = st.sidebar
sb.header("Filters")
data_only = sb.toggle("Data jobs only", value=True, help="ML, AI, Data Science, Data Eng, BI")
pool = df[df["is_open"] & df["is_data_job"]] if data_only else df[df["is_open"]]
filters = JobFilters(
    data_jobs_only=data_only,
    text=sb.text_input("Title contains", placeholder="e.g. machine learning"),
    families=sb.multiselect("Job family", tag_options(pool, "job_families")),
    locations=sb.multiselect(
        "Location tags",
        tag_options(pool, "location_tags"),
        help="Jobs with any of the chosen tags. Check the original text before applying.",
    ),
    levels=sb.multiselect("Level", [*tag_options(pool, "levels"), NO_LEVEL]),
    tech_groups=sb.multiselect("Technology group", tag_options(pool, "tech_groups")),
    companies=sb.multiselect("Company", sorted(pool["company"].unique())),
)
min_salary = sb.number_input(
    "Minimum monthly salary (USD)",
    min_value=0,
    step=500,
    value=0,
    help="0 = off. When set, only USD salaries at or above it are shown; "
    "jobs without a salary are hidden.",
)
filters.min_monthly_usd = float(min_salary) if min_salary else None
days = sb.selectbox(
    "Published",
    [None, 7, 14, 30, 90],
    format_func=lambda d: "Any time" if d is None else f"Last {d} days",
)
filters.published_within_days = days
if sb.checkbox("New in last search only", disabled=run is None):
    filters.new_in_run = run["id"] if run else None
filters.unreviewed_only = sb.checkbox("Not reviewed yet only")
filters.hide_dismissed = sb.checkbox("Hide Rejected and Not relevant", value=True)
filters.show_closed = sb.checkbox("Include closed jobs")

result = apply_filters(df, review_statuses(), filters)
result = result.assign(review_label=result["review"].map(REVIEW_LABELS))

st.title("Jobs")
st.caption(f"{len(result):,} jobs match. Click a row to see the details and review it.")
selected = selectable_table(
    result,
    "jobs_table",
    columns=[
        "title",
        "company",
        "location_raw",
        "location_tags",
        "levels",
        "salary_raw",
        "salary_monthly",
        "published_at",
        "tech_groups",
        "review_label",
        "job_url",
    ],
    column_config={
        "title": st.column_config.TextColumn("Title", width="large"),
        "company": "Company",
        "location_raw": "Location",
        "location_tags": st.column_config.ListColumn("Location tags"),
        "levels": st.column_config.ListColumn("Level"),
        "salary_raw": "Salary",
        "salary_monthly": "Monthly",
        "published_at": st.column_config.DateColumn("Published", format="YYYY-MM-DD"),
        "tech_groups": st.column_config.ListColumn("Tech"),
        "review_label": "My review",
        "job_url": st.column_config.LinkColumn("Posting", display_text="Open"),
    },
)
if selected is not None:
    job_detail(selected)
