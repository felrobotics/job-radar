"""SQLite persistence with the standard-library sqlite3 module.

Jobs are keyed by (company_id, ashby_job_id) so a job is never stored
twice. Updating a job never touches job_reviews, so the user's notes and
statuses survive every new search.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from job_radar.collectors.base import BoardResult
from job_radar.models import Company, Job

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    ashby_slug TEXT NOT NULL UNIQUE,
    careers_url TEXT NOT NULL,
    source TEXT NOT NULL,
    country TEXT,
    website TEXT,
    open_jobs_reported INTEGER,
    company_type TEXT NOT NULL DEFAULT 'Unknown',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    last_checked_at TEXT,
    last_fetch_ok INTEGER,
    last_fetch_error TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS search_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    companies_attempted INTEGER NOT NULL DEFAULT 0,
    companies_succeeded INTEGER NOT NULL DEFAULT 0,
    jobs_fetched INTEGER NOT NULL DEFAULT 0,
    new_jobs INTEGER NOT NULL DEFAULT 0,
    closed_jobs INTEGER NOT NULL DEFAULT 0,
    errors_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    ashby_job_id TEXT NOT NULL,
    title TEXT NOT NULL,
    department TEXT,
    team TEXT,
    employment_type TEXT,
    location_raw TEXT,
    secondary_locations_json TEXT NOT NULL DEFAULT '[]',
    address_country TEXT,
    workplace_type_raw TEXT,
    is_remote INTEGER,
    description_plain TEXT,
    published_at TEXT,
    job_url TEXT NOT NULL,
    apply_url TEXT,
    salary_raw TEXT,
    salary_min REAL,
    salary_max REAL,
    salary_currency TEXT,
    salary_period TEXT,
    job_family TEXT,
    seniority TEXT,
    location_tags_json TEXT NOT NULL DEFAULT '[]',
    technologies_json TEXT NOT NULL DEFAULT '[]',
    first_seen_at TEXT NOT NULL,
    first_seen_run_id INTEGER REFERENCES search_runs(id),
    last_seen_at TEXT NOT NULL,
    last_fetched_at TEXT NOT NULL,
    is_open INTEGER NOT NULL DEFAULT 1,
    UNIQUE (company_id, ashby_job_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_company ON jobs(company_id);
CREATE INDEX IF NOT EXISTS idx_jobs_open ON jobs(is_open);

CREATE TABLE IF NOT EXISTS job_reviews (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    status TEXT NOT NULL DEFAULT 'REVIEW'
        CHECK (status IN ('SAVED', 'APPLIED', 'REJECTED', 'NOT_RELEVANT', 'REVIEW')),
    notes TEXT,
    manual_country_confirmation TEXT,
    manual_verification_source TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS company_fetches (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES search_runs(id),
    company_id INTEGER NOT NULL REFERENCES companies(id),
    fetched_at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    status_code INTEGER,
    error TEXT,
    jobs_count INTEGER NOT NULL DEFAULT 0,
    invalid_jobs INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_fetches_run ON company_fetches(run_id);
"""

JOB_COLUMNS = (
    "title",
    "department",
    "team",
    "employment_type",
    "location_raw",
    "secondary_locations_json",
    "address_country",
    "workplace_type_raw",
    "is_remote",
    "description_plain",
    "published_at",
    "job_url",
    "apply_url",
    "salary_raw",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_period",
)

NOT_FOUND = 404


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class CompanyRow:
    id: int
    name: str
    ashby_slug: str


@dataclass(frozen=True)
class BoardSaveResult:
    jobs_saved: int
    new_jobs: int
    closed_jobs: int


class Database:
    def __init__(self, path: Path | str) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- companies --------------------------------------------------------

    def add_missing_companies(self, companies: Iterable[Company]) -> int:
        """Insert companies whose slug is not stored yet; never changes existing ones."""
        now = utc_now()
        with self.conn:
            cur = self.conn.executemany(
                """
                INSERT OR IGNORE INTO companies (name, ashby_slug, careers_url, source,
                    first_seen_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [(c.name, c.ashby_slug, c.careers_url, c.source, now, now) for c in companies],
            )
        return cur.rowcount

    def upsert_companies(self, companies: Iterable[Company]) -> tuple[int, int]:
        """Insert or refresh companies. Returns (new, updated)."""
        now = utc_now()
        existing = {row[0] for row in self.conn.execute("SELECT ashby_slug FROM companies")}
        new = updated = 0
        with self.conn:
            for c in companies:
                self.conn.execute(
                    """
                    INSERT INTO companies (name, ashby_slug, careers_url, source, country,
                        website, open_jobs_reported, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (ashby_slug) DO UPDATE SET
                        name = excluded.name,
                        careers_url = excluded.careers_url,
                        source = excluded.source,
                        country = COALESCE(excluded.country, country),
                        website = COALESCE(excluded.website, website),
                        open_jobs_reported = excluded.open_jobs_reported,
                        last_seen_at = excluded.last_seen_at
                    """,
                    (
                        c.name,
                        c.ashby_slug,
                        c.careers_url,
                        c.source,
                        c.country,
                        c.website,
                        c.open_jobs_reported,
                        now,
                        now,
                    ),
                )
                if c.ashby_slug in existing:
                    updated += 1
                else:
                    new += 1
                    existing.add(c.ashby_slug)
        return new, updated

    def companies_to_search(
        self,
        *,
        slugs: Sequence[str] | None = None,
        only_failed: bool = False,
        skip_without_jobs: bool = True,
        limit: int | None = None,
    ) -> list[CompanyRow]:
        """Companies to fetch, biggest boards first (by the directory's job count)."""
        where = ["1 = 1"]
        params: list[Any] = []
        if slugs:
            where.append(f"ashby_slug IN ({','.join('?' * len(slugs))})")
            params.extend(slugs)
        else:
            where.append("active = 1")
            if skip_without_jobs:
                where.append("COALESCE(open_jobs_reported, 1) > 0")
        if only_failed:
            where.append("last_fetch_ok = 0")
        sql = (
            "SELECT id, name, ashby_slug FROM companies WHERE "
            + " AND ".join(where)
            + " ORDER BY COALESCE(open_jobs_reported, 0) DESC, name"
        )
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        return [
            CompanyRow(r["id"], r["name"], r["ashby_slug"]) for r in self.conn.execute(sql, params)
        ]

    def count_companies(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0])

    # --- search runs ------------------------------------------------------

    def start_run(self) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO search_runs (started_at, status) VALUES (?, 'running')",
                (utc_now(),),
            )
        assert cur.lastrowid is not None
        return cur.lastrowid

    def finish_run(
        self,
        run_id: int,
        *,
        status: str,
        companies_attempted: int,
        companies_succeeded: int,
        jobs_fetched: int,
        new_jobs: int,
        closed_jobs: int,
        errors_count: int,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                UPDATE search_runs SET finished_at = ?, status = ?, companies_attempted = ?,
                    companies_succeeded = ?, jobs_fetched = ?, new_jobs = ?,
                    closed_jobs = ?, errors_count = ?
                WHERE id = ?
                """,
                (
                    utc_now(),
                    status,
                    companies_attempted,
                    companies_succeeded,
                    jobs_fetched,
                    new_jobs,
                    closed_jobs,
                    errors_count,
                    run_id,
                ),
            )

    def latest_runs(self, limit: int = 20) -> list[sqlite3.Row]:
        return list(
            self.conn.execute("SELECT * FROM search_runs ORDER BY id DESC LIMIT ?", (limit,))
        )

    # --- jobs -------------------------------------------------------------

    def save_board_result(
        self, run_id: int, company: CompanyRow, result: BoardResult
    ) -> BoardSaveResult:
        """Store one board's outcome in a single transaction (keeps partial runs safe)."""
        now = utc_now()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO company_fetches (run_id, company_id, fetched_at, ok, status_code,
                    error, jobs_count, invalid_jobs)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    company.id,
                    now,
                    int(result.ok),
                    result.status_code,
                    result.error,
                    len(result.jobs),
                    result.invalid_jobs,
                ),
            )
            self.conn.execute(
                """
                UPDATE companies SET last_checked_at = ?, last_fetch_ok = ?,
                    last_fetch_error = ?, active = ?
                WHERE id = ?
                """,
                (
                    now,
                    int(result.ok),
                    result.error,
                    0 if result.status_code == NOT_FOUND else 1,
                    company.id,
                ),
            )
            if not result.ok:
                return BoardSaveResult(jobs_saved=0, new_jobs=0, closed_jobs=0)

            open_before = {
                row[0]
                for row in self.conn.execute(
                    "SELECT ashby_job_id FROM jobs WHERE company_id = ? AND is_open = 1",
                    (company.id,),
                )
            }
            known = {
                row[0]
                for row in self.conn.execute(
                    "SELECT ashby_job_id FROM jobs WHERE company_id = ?", (company.id,)
                )
            }
            seen: set[str] = set()
            new = 0
            for job in result.jobs:
                if job.ashby_job_id in seen:
                    continue
                seen.add(job.ashby_job_id)
                self._upsert_job(company.id, job, run_id, now)
                if job.ashby_job_id not in known:
                    new += 1

            closed = open_before - seen
            self.conn.executemany(
                "UPDATE jobs SET is_open = 0 WHERE company_id = ? AND ashby_job_id = ?",
                [(company.id, job_id) for job_id in closed],
            )
        return BoardSaveResult(jobs_saved=len(seen), new_jobs=new, closed_jobs=len(closed))

    def _upsert_job(self, company_id: int, job: Job, run_id: int, now: str) -> None:
        values = _job_values(job)
        columns = ", ".join(JOB_COLUMNS)
        placeholders = ", ".join("?" * len(JOB_COLUMNS))
        updates = ", ".join(f"{c} = excluded.{c}" for c in JOB_COLUMNS)
        self.conn.execute(
            f"""
            INSERT INTO jobs (company_id, ashby_job_id, {columns},
                first_seen_at, first_seen_run_id, last_seen_at, last_fetched_at, is_open)
            VALUES (?, ?, {placeholders}, ?, ?, ?, ?, 1)
            ON CONFLICT (company_id, ashby_job_id) DO UPDATE SET {updates},
                last_seen_at = excluded.last_seen_at,
                last_fetched_at = excluded.last_fetched_at,
                is_open = 1
            """,
            (company_id, job.ashby_job_id, *values, now, run_id, now, now),
        )

    def count_jobs(self, *, open_only: bool = True) -> int:
        sql = "SELECT COUNT(*) FROM jobs" + (" WHERE is_open = 1" if open_only else "")
        return int(self.conn.execute(sql).fetchone()[0])


def _job_values(job: Job) -> tuple[Any, ...]:
    data = job.model_dump()
    data["secondary_locations_json"] = json.dumps(job.secondary_locations)
    data["is_remote"] = None if job.is_remote is None else int(job.is_remote)
    data["published_at"] = job.published_at.isoformat() if job.published_at else None
    return tuple(data[c] for c in JOB_COLUMNS)
