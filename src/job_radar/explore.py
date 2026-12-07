"""Turn stored jobs into a table and filter it (used by the dashboard; no Streamlit here)."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

LIST_COLUMNS = {
    "location_tags_json": "location_tags",
    "job_families_json": "job_families",
    "levels_json": "levels",
    "technologies_json": "technologies",
    "tech_groups_json": "tech_groups",
}
NO_LEVEL = "No level in title"
DISMISSED = frozenset({"REJECTED", "NOT_RELEVANT"})
REVIEW_LABELS = {
    "REVIEW": "Reviewing",
    "SAVED": "Saved",
    "APPLIED": "Applied",
    "REJECTED": "Rejected",
    "NOT_RELEVANT": "Not relevant",
}


def jobs_frame(rows: Iterable[Mapping[str, Any]]) -> pd.DataFrame:
    """Build the jobs DataFrame: JSON tag columns become lists, dates become datetimes."""
    df = pd.DataFrame(list(rows))
    if df.empty:
        df = pd.DataFrame(columns=["id", "title", "company", *LIST_COLUMNS])
    for source, target in LIST_COLUMNS.items():
        values = df[source] if source in df else pd.Series([], dtype=object)
        df[target] = [json.loads(v) if isinstance(v, str) else [] for v in values]
    df = df.drop(columns=[c for c in LIST_COLUMNS if c in df])
    for column in ("published_at", "first_seen_at"):
        if column in df:
            df[column] = pd.to_datetime(df[column], utc=True, errors="coerce", format="ISO8601")
    for column in ("is_data_job", "is_open", "salary_unparsed"):
        if column in df:
            df[column] = df[column].fillna(0).astype(bool)
    return df


def tag_options(df: pd.DataFrame, column: str) -> list[str]:
    """Distinct tags of a list column, most common first."""
    counts: Counter[str] = Counter()
    for tags in df[column]:
        counts.update(tags)
    return [tag for tag, _ in counts.most_common()]


def _has_any(df: pd.DataFrame, column: str, wanted: Iterable[str]) -> pd.Series[bool]:
    wanted_set = set(wanted)
    return df[column].map(lambda tags: not wanted_set.isdisjoint(tags)).astype(bool)


@dataclass
class JobFilters:
    """Dashboard filters. Empty lists and None mean "no filter"."""

    data_jobs_only: bool = True
    families: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    levels: list[str] = field(default_factory=list)  # may include NO_LEVEL
    tech_groups: list[str] = field(default_factory=list)
    companies: list[str] = field(default_factory=list)
    text: str = ""
    min_monthly_usd: float | None = None
    published_within_days: int | None = None
    new_in_run: int | None = None  # only jobs first seen in this run
    unreviewed_only: bool = False
    hide_dismissed: bool = True  # hide jobs marked Rejected / Not relevant
    show_closed: bool = False


def apply_filters(
    df: pd.DataFrame,
    reviews: Mapping[int, str],
    filters: JobFilters,
    *,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Return the matching jobs, newest first, with a `review` status column added."""
    out = df.copy()
    out["review"] = out["id"].map(lambda i: reviews.get(int(i)))
    keep = pd.Series(True, index=out.index)
    if not filters.show_closed:
        keep &= out["is_open"]
    if filters.data_jobs_only:
        keep &= out["is_data_job"]
    if filters.families:
        keep &= _has_any(out, "job_families", filters.families)
    if filters.locations:
        keep &= _has_any(out, "location_tags", filters.locations)
    if filters.levels:
        no_level = out["levels"].map(len) == 0
        level_match = _has_any(out, "levels", filters.levels)
        keep &= level_match | (no_level if NO_LEVEL in filters.levels else False)
    if filters.tech_groups:
        keep &= _has_any(out, "tech_groups", filters.tech_groups)
    if filters.companies:
        keep &= out["company"].isin(filters.companies)
    if filters.text.strip():
        keep &= out["title"].str.contains(filters.text.strip(), case=False, regex=False)
    if filters.min_monthly_usd is not None:
        keep &= (out["salary_currency"] == "USD") & (
            out["salary_min_monthly"] >= filters.min_monthly_usd
        )
    if filters.published_within_days is not None:
        since = (now or datetime.now(UTC)) - timedelta(days=filters.published_within_days)
        keep &= out["published_at"] >= pd.Timestamp(since)
    if filters.new_in_run is not None:
        keep &= out["first_seen_run_id"] == filters.new_in_run
    if filters.unreviewed_only:
        keep &= out["review"].isna()
    if filters.hide_dismissed:
        keep &= ~out["review"].isin(DISMISSED)
    result = out[keep.fillna(False).astype(bool)]
    return result.sort_values("published_at", ascending=False, na_position="last")


def format_monthly(row: Mapping[str, Any]) -> str:
    """'USD 10,000 - 12,000 /mo', or '' when there is no monthly salary."""
    low, high, currency = (
        row.get("salary_min_monthly"),
        row.get("salary_max_monthly"),
        row.get("salary_currency"),
    )
    if low is None or pd.isna(low):
        return ""
    same = high is None or pd.isna(high) or high == low
    amount = f"{low:,.0f}" if same else f"{low:,.0f} - {high:,.0f}"
    return f"{currency or ''} {amount} /mo".strip()
