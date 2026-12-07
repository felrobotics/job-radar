"""Load the list of companies using Ashby from Deriverge, or from a CSV file."""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

import httpx

from job_radar.config import HttpSettings
from job_radar.http_client import get_json
from job_radar.models import Company

log = logging.getLogger(__name__)

ASHBY_BOARD_HOST = "jobs.ashbyhq.com"


class DirectoryFormatError(Exception):
    """The directory file does not have the expected shape."""


def careers_url(slug: str) -> str:
    return f"https://{ASHBY_BOARD_HOST}/{quote(slug, safe='')}"


def slug_from_careers_url(url: str) -> str | None:
    """Return the board slug from a URL like https://jobs.ashbyhq.com/<slug>."""
    parsed = urlparse(url if "://" in url else f"https://{url}")
    if parsed.hostname != ASHBY_BOARD_HOST:
        return None
    first = parsed.path.strip("/").split("/")[0]
    return unquote(first) or None


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _dedupe(companies: list[Company]) -> list[Company]:
    seen: dict[str, Company] = {}
    for company in companies:
        seen.setdefault(company.ashby_slug, company)
    return list(seen.values())


def parse_directory(payload: Any, source: str) -> list[Company]:
    """Parse the Deriverge JSON: {"columns": [...], "rows": [[...], ...]}."""
    if not isinstance(payload, dict):
        raise DirectoryFormatError("Directory is not a JSON object")
    columns, rows = payload.get("columns"), payload.get("rows")
    if not isinstance(columns, list) or not isinstance(rows, list):
        raise DirectoryFormatError("Directory has no 'columns'/'rows' lists")
    index = {str(name): i for i, name in enumerate(columns)}
    if "company" not in index or "key" not in index:
        raise DirectoryFormatError(f"Missing 'company'/'key' columns: {columns}")

    def cell(row: list[Any], column: str) -> Any:
        i = index.get(column)
        return row[i] if i is not None and i < len(row) else None

    companies: list[Company] = []
    skipped = 0
    for row in rows:
        if not isinstance(row, list):
            skipped += 1
            continue
        name, slug = _clean(cell(row, "company")), _clean(cell(row, "key"))
        if not name or not slug:
            skipped += 1
            continue
        companies.append(
            Company(
                name=name,
                ashby_slug=slug,
                careers_url=careers_url(slug),
                source=source,
                country=_clean(cell(row, "country")),
                website=_clean(cell(row, "website")),
                open_jobs_reported=_to_int(cell(row, "openJobs")),
            )
        )
    if skipped:
        log.warning("Skipped %d malformed directory rows", skipped)
    return _dedupe(companies)


def fetch_directory(
    client: httpx.Client, url: str, settings: HttpSettings, source: str
) -> list[Company]:
    payload = get_json(
        client, url, max_retries=settings.max_retries, backoff_seconds=settings.backoff_seconds
    )
    return parse_directory(payload, source)


def import_csv(path: Path, source: str = "csv") -> list[Company]:
    """Read companies from CSV.

    Accepted columns (case-insensitive):
      - name: ``company_name`` or ``company`` or ``name``
      - slug: ``ashby_slug`` or ``key``, or derived from
        ``careers_url`` / ``careers_page``
      - optional: ``country`` / ``main_country``, ``website``, ``open_jobs``
    This also accepts the CSV exported from the Deriverge page.
    """
    companies: list[Company] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for line_no, raw in enumerate(csv.DictReader(fh), start=2):
            row = {k.strip().lower(): v for k, v in raw.items() if k}
            name = _clean(row.get("company_name") or row.get("company") or row.get("name"))
            url = _clean(row.get("careers_url") or row.get("careers_page"))
            slug = _clean(row.get("ashby_slug") or row.get("key"))
            if not slug and url:
                slug = slug_from_careers_url(url)
            if not name or not slug:
                log.warning("CSV line %d skipped: missing company name or Ashby slug", line_no)
                continue
            companies.append(
                Company(
                    name=name,
                    ashby_slug=slug,
                    careers_url=careers_url(slug),
                    source=source,
                    country=_clean(row.get("country") or row.get("main_country")),
                    website=_clean(row.get("website")),
                    open_jobs_reported=_to_int(row.get("open_jobs")),
                )
            )
    return _dedupe(companies)
