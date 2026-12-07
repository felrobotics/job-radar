"""Shared dashboard helpers: database access, cached job table, job detail panel."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

from job_radar.config import load_settings
from job_radar.explore import REVIEW_LABELS, format_monthly, jobs_frame
from job_radar.storage.database import REVIEW_STATUSES, Database

ELIGIBILITY = {
    None: "Not checked",
    "COLOMBIA_CONFIRMED": "Open to Colombia (confirmed)",
    "COLOMBIA_NOT_ELIGIBLE": "Not open to Colombia",
}


@contextmanager
def open_db() -> Iterator[Database]:
    with Database(load_settings().resolved_database_path()) as db:
        yield db


def data_version() -> str:
    """Changes after each `just search`, so the cached job table reloads by itself."""
    with open_db() as db:
        run = db.latest_run()
    path = load_settings().resolved_database_path()
    return f"{path}:{run['id']}-{run['finished_at']}" if run else f"{path}:empty"


@st.cache_data(show_spinner="Loading jobs...")
def load_jobs(version: str) -> pd.DataFrame:
    with open_db() as db:
        df = jobs_frame(db.list_jobs())
    df["salary_monthly"] = [format_monthly(r) for r in df.to_dict("records")]
    return df


def jobs() -> pd.DataFrame:
    return load_jobs(data_version())


def review_statuses() -> dict[int, str]:
    """job id -> review status (not cached: it changes as you review)."""
    with open_db() as db:
        return {int(r["job_id"]): str(r["status"]) for r in db.list_reviews()}


def reload_button() -> None:
    st.sidebar.button(
        "Reload data",
        icon=":material/refresh:",
        help="Reload after `just retag`. New searches are picked up automatically.",
        on_click=st.cache_data.clear,
    )


def selectable_table(
    df: pd.DataFrame, key: str, *, column_config: dict[str, Any], columns: list[str]
) -> int | None:
    """Show a table where clicking a row selects a job; return the selected job id.

    The selected id is kept in session state, so the detail panel stays open
    when the table is redrawn (e.g. after saving a review).
    """
    ids_key, selected_key = f"{key}_ids", f"{key}_selected"
    st.session_state[ids_key] = [int(i) for i in df["id"]]

    def on_select() -> None:
        rows = st.session_state[key].selection.rows
        ids = st.session_state[ids_key]
        st.session_state[selected_key] = ids[rows[0]] if rows and rows[0] < len(ids) else None

    st.dataframe(
        df,
        key=key,
        hide_index=True,
        column_order=columns,
        column_config=column_config,
        on_select=on_select,
        selection_mode="single-row",
        height=420,
    )
    selected = st.session_state.get(selected_key)
    return int(selected) if selected is not None else None


def _evidence_table(evidence: dict[str, dict[str, str]]) -> pd.DataFrame:
    rows = [
        {"Kind": kind.replace("_", " ").capitalize(), "Tag": tag, "Matched": matched}
        for kind, tags in evidence.items()
        for tag, matched in tags.items()
    ]
    return pd.DataFrame(rows, columns=["Kind", "Tag", "Matched"])


def job_detail(job_id: int, on_change: Callable[[], None] | None = None) -> None:
    """The panel under a table: links, tags with evidence, salary, review form, description."""
    with open_db() as db:
        job = db.get_job(job_id)
        review = db.get_review(job_id)
    if job is None:
        st.info("This job is no longer stored.")
        return

    st.divider()
    st.subheader(f"{job['title']} - {job['company']}")
    links = st.columns(3)
    links[0].link_button("Open posting", job["job_url"], icon=":material/open_in_new:")
    if job["apply_url"]:
        links[1].link_button("Apply page", job["apply_url"], icon=":material/send:")
    links[2].link_button("Company board", job["careers_url"], icon=":material/business:")

    left, right = st.columns([3, 2])
    with left:
        secondary = json.loads(job["secondary_locations_json"] or "[]")
        st.markdown(f"**Location (original text):** {job['location_raw'] or '-'}")
        if secondary:
            st.markdown(f"**Other locations:** {', '.join(secondary)}")
        st.markdown(f"**Workplace type:** {job['workplace_type_raw'] or '-'}")
        st.markdown(f"**Salary (as published):** {job['salary_raw'] or 'Not published'}")
        monthly = format_monthly(job)
        if monthly:
            st.markdown(f"**Monthly:** {monthly}")
        elif job["salary_unparsed"]:
            st.markdown("**Monthly:** cannot be computed (no currency or a one-time amount)")
        published = (job["published_at"] or "")[:10] or "-"
        status = "open" if job["is_open"] else "closed (no longer on the board)"
        st.caption(f"Published {published} - first seen {job['first_seen_at'][:10]} - {status}")
        st.markdown("**Why it has each tag**")
        st.dataframe(
            _evidence_table(json.loads(job["tag_evidence_json"] or "{}")),
            hide_index=True,
            width="stretch",
        )
    with right:
        _review_form(job_id, review, on_change)

    with st.expander("Description", expanded=True):
        st.text(job["description_plain"] or "No description.")


def _review_form(
    job_id: int, review: dict[str, Any] | None, on_change: Callable[[], None] | None
) -> None:
    review = review or {}
    k = f"review_{job_id}"

    def save() -> None:
        verified = st.session_state[f"{k}_verified_at"]
        with open_db() as db:
            db.save_review(
                job_id,
                status=st.session_state[f"{k}_status"],
                notes=st.session_state[f"{k}_notes"],
                manual_country_confirmation=st.session_state[f"{k}_eligibility"],
                manual_verification_source=st.session_state[f"{k}_source"],
                manual_verified_at=verified.isoformat() if verified else None,
            )
        st.toast("Review saved")
        if on_change:
            on_change()

    def clear() -> None:
        with open_db() as db:
            db.delete_review(job_id)
        for suffix in ("status", "notes", "eligibility", "source", "verified_at"):
            st.session_state.pop(f"{k}_{suffix}", None)
        st.toast("Review cleared")
        if on_change:
            on_change()

    st.markdown("**My review**")
    if review:
        st.caption(f"Last saved {review['updated_at'][:16].replace('T', ' ')} UTC")
    with st.form(k, border=True):
        st.segmented_control(
            "Status",
            options=list(REVIEW_STATUSES),
            format_func=lambda s: REVIEW_LABELS[s],
            default=review.get("status", "SAVED"),
            key=f"{k}_status",
            required=True,
        )
        st.text_area("Notes", value=review.get("notes") or "", key=f"{k}_notes")
        st.selectbox(
            "Colombia eligibility",
            options=list(ELIGIBILITY),
            format_func=lambda v: ELIGIBILITY[v],
            index=list(ELIGIBILITY).index(review.get("manual_country_confirmation")),
            key=f"{k}_eligibility",
        )
        st.text_input(
            "Verified where",
            value=review.get("manual_verification_source") or "",
            placeholder="e.g. posting text, recruiter email",
            key=f"{k}_source",
        )
        stored_date = review.get("manual_verified_at")
        st.date_input(
            "Verified on",
            value=date.fromisoformat(stored_date) if stored_date else None,
            key=f"{k}_verified_at",
        )
        st.form_submit_button("Save review", type="primary", on_click=save)
    if review:
        st.button("Clear review", key=f"{k}_clear", on_click=clear)
