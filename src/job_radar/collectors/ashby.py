"""Fetch and normalize jobs from the Ashby public job posting API."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from job_radar.collectors.base import BoardResult
from job_radar.config import HttpSettings
from job_radar.http_client import FetchError, get_json
from job_radar.models import AshbyCompensation, AshbyJob, Job

log = logging.getLogger(__name__)

SALARY_TYPE = "Salary"
INTERVAL_TO_PERIOD = {
    "1 HOUR": "hour",
    "1 DAY": "day",
    "1 WEEK": "week",
    "1 MONTH": "month",
    "1 YEAR": "year",
}


class AshbyCollector:
    source = "ashby"

    def __init__(self, client: httpx.Client, http: HttpSettings, board_url: str) -> None:
        self._client = client
        self._http = http
        self._board_url = board_url

    def board_url(self, slug: str) -> str:
        return self._board_url.format(slug=quote(slug, safe=""))

    def fetch_board(self, slug: str) -> BoardResult:
        try:
            payload = get_json(
                self._client,
                self.board_url(slug),
                max_retries=self._http.max_retries,
                backoff_seconds=self._http.backoff_seconds,
            )
        except FetchError as exc:
            return BoardResult(slug=slug, error=str(exc), status_code=exc.status_code)
        return parse_board(slug, payload)


def parse_board(slug: str, payload: Any) -> BoardResult:
    """Validate a board response job by job; one bad job does not drop the board."""
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        return BoardResult(slug=slug, error="Unexpected response shape (no 'jobs' list)")
    jobs: list[Job] = []
    invalid = 0
    for raw in payload["jobs"]:
        try:
            jobs.append(normalize_job(AshbyJob.model_validate(raw)))
        except ValidationError as exc:
            invalid += 1
            log.warning("%s: skipped invalid job: %s", slug, exc.errors()[:1])
    return BoardResult(slug=slug, jobs=jobs, invalid_jobs=invalid)


def _salary_fields(compensation: AshbyCompensation | None) -> dict[str, Any]:
    if compensation is None:
        return {}
    fields: dict[str, Any] = {
        "salary_raw": compensation.compensation_tier_summary or compensation.salary_summary
    }
    salary = next(
        (c for c in compensation.summary_components if c.compensation_type == SALARY_TYPE),
        None,
    )
    if salary is not None:
        interval = (salary.interval or "").upper()
        fields.update(
            salary_min=salary.min_value,
            salary_max=salary.max_value,
            salary_currency=salary.currency_code,
            salary_period=INTERVAL_TO_PERIOD.get(interval, interval.lower() or None),
        )
    return fields


def normalize_job(job: AshbyJob) -> Job:
    postal = job.address.postal_address if job.address else None
    return Job(
        ashby_job_id=job.id,
        title=job.title.strip(),
        job_url=job.job_url,
        apply_url=job.apply_url,
        department=job.department,
        team=job.team,
        employment_type=job.employment_type,
        location_raw=job.location,
        secondary_locations=[s.location for s in job.secondary_locations if s.location],
        address_country=postal.address_country if postal else None,
        workplace_type_raw=job.workplace_type,
        is_remote=job.is_remote,
        description_plain=job.description_plain,
        published_at=job.published_at,
        **_salary_fields(job.compensation),
    )
