"""Dashboard filters, without Streamlit."""

import json
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from job_radar.explore import NO_LEVEL, JobFilters, apply_filters, format_monthly, jobs_frame

NOW = datetime(2026, 12, 7, tzinfo=UTC)


def row(job_id: int, **values: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": job_id,
        "title": f"Job {job_id}",
        "company": "Acme",
        "is_open": 1,
        "is_data_job": 1,
        "location_tags_json": "[]",
        "job_families_json": '["AI"]',
        "levels_json": "[]",
        "technologies_json": "[]",
        "tech_groups_json": "[]",
        "salary_currency": None,
        "salary_min_monthly": None,
        "salary_max_monthly": None,
        "published_at": "2026-12-01T00:00:00+00:00",
        "first_seen_at": "2026-12-01T00:00:00+00:00",
        "first_seen_run_id": 1,
    }
    for key, value in values.items():
        base[key] = json.dumps(value) if key.endswith("_json") else value
    return base


def ids(df: pd.DataFrame) -> list[int]:
    return sorted(int(i) for i in df["id"])


def run(rows: list[dict[str, Any]], reviews: dict[int, str] | None = None, **f: Any) -> list[int]:
    return ids(apply_filters(jobs_frame(rows), reviews or {}, JobFilters(**f), now=NOW))


def test_defaults_show_open_data_jobs_and_hide_dismissed() -> None:
    rows = [row(1), row(2, is_data_job=0), row(3, is_open=0), row(4), row(5)]
    assert run(rows, {4: "NOT_RELEVANT", 5: "SAVED"}) == [1, 5]
    assert run(rows, data_jobs_only=False, show_closed=True, hide_dismissed=False) == [
        1,
        2,
        3,
        4,
        5,
    ]


def test_tag_filters_match_any_of_the_chosen_tags() -> None:
    rows = [
        row(1, location_tags_json=["Colombia", "Remote"]),
        row(2, location_tags_json=["LATAM"]),
        row(3, location_tags_json=["United States"]),
    ]
    assert run(rows, locations=["Colombia", "LATAM"]) == [1, 2]


def test_level_filter_with_no_level_option() -> None:
    rows = [row(1, levels_json=["Senior"]), row(2, levels_json=["Lead"]), row(3)]
    assert run(rows, levels=["Senior"]) == [1]
    assert run(rows, levels=["Lead", NO_LEVEL]) == [2, 3]


def test_min_salary_is_usd_only_and_hides_jobs_without_salary() -> None:
    rows = [
        row(1, salary_currency="USD", salary_min_monthly=8000),
        row(2, salary_currency="USD", salary_min_monthly=5000),
        row(3, salary_currency="EUR", salary_min_monthly=9000),
        row(4),
    ]
    assert run(rows) == [1, 2, 3, 4]
    assert run(rows, min_monthly_usd=6000) == [1]


def test_text_date_new_and_unreviewed_filters() -> None:
    rows = [
        row(1, title="Senior ML Engineer", first_seen_run_id=2),
        row(2, title="Data Scientist", published_at="2026-10-01T00:00:00+00:00"),
        row(3, title="ml engineer"),
    ]
    assert run(rows, text="ML Engineer") == [1, 3]
    assert run(rows, published_within_days=30) == [1, 3]
    assert run(rows, new_in_run=2) == [1]
    assert run(rows, {1: "SAVED"}, unreviewed_only=True) == [2, 3]


def test_results_are_newest_first_with_review_column() -> None:
    rows = [
        row(1, published_at="2026-11-01T00:00:00+00:00"),
        row(2, published_at=None),
        row(3, published_at="2026-12-05T00:00:00+00:00"),
    ]
    result = apply_filters(jobs_frame(rows), {3: "APPLIED"}, JobFilters(), now=NOW)
    assert result["id"].tolist() == [3, 1, 2]
    assert result["review"].tolist()[0] == "APPLIED"


def test_format_monthly() -> None:
    usd = {"salary_currency": "USD", "salary_min_monthly": 10000.0, "salary_max_monthly": 12500.0}
    assert format_monthly(usd) == "USD 10,000 - 12,500 /mo"
    same = {"salary_currency": "EUR", "salary_min_monthly": 5000.0, "salary_max_monthly": 5000.0}
    assert format_monthly(same) == "EUR 5,000 /mo"
    assert format_monthly({"salary_min_monthly": None}) == ""
