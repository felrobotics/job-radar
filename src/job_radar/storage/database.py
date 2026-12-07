"""SQLite persistence with the standard-library sqlite3 module.

Jobs are keyed by (company_id, ashby_job_id) so a job is never stored
twice. Updating a job never touches job_reviews, so the user's notes and
statuses survive every new search.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from job_radar.collectors.base import BoardResult
from job_radar.models import Company, Job, JobTags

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
    location_tags_json TEXT NOT NULL DEFAULT '[]',
    job_families_json TEXT NOT NULL DEFAULT '[]',
    is_data_job INTEGER NOT NULL DEFAULT 0,
    levels_json TEXT NOT NULL DEFAULT '[]',
    technologies_json TEXT NOT NULL DEFAULT '[]',
    tech_groups_json TEXT NOT NULL DEFAULT '[]',
    tag_evidence_json TEXT NOT NULL DEFAULT '{}',
    salary_min_monthly REAL,
    salary_max_monthly REAL,
    salary_unparsed INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    first_seen_run_id INTEGER REFERENCES search_runs(id),
    last_seen_at TEXT NOT NULL,
    last_fetched_at TEXT NOT NULL,
    is_open INTEGER NOT NULL DEFAULT 1,
    UNIQUE (company_id, ashby_job_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_company ON jobs(company_id);
CREATE INDEX IF NOT EXISTS idx_jobs_open ON jobs(is_open);
CREATE INDEX IF NOT EXISTS idx_jobs_data ON jobs(is_data_job);

CREATE TABLE IF NOT EXISTS job_reviews (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id),
    status TEXT NOT NULL DEFAULT 'REVIEW'
        CHECK (status IN ('SAVED', 'APPLIED', 'REJECTED', 'NOT_RELEVANT', 'REVIEW')),
    notes TEXT,
    manual_country_confirmation TEXT,
    manual_verification_source TEXT,
    manual_verified_at TEXT,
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

TAG_COLUMNS = (
    "location_tags_json",
    "job_families_json",
    "is_data_job",
    "levels_json",
    "technologies_json",
    "tech_groups_json",
    "tag_evidence_json",
    "salary_min_monthly",
    "salary_max_monthly",
    "salary_unparsed",
)

# Columns added after the first release: (name, definition). Added to older
# databases on open; nothing else in them changes.
ADDED_JOB_COLUMNS = (
    ("job_families_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("is_data_job", "INTEGER NOT NULL DEFAULT 0"),
    ("levels_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("tech_groups_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("tag_evidence_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("salary_min_monthly", "REAL"),
    ("salary_max_monthly", "REAL"),
    ("salary_unparsed", "INTEGER NOT NULL DEFAULT 0"),
)
# Replaced by job_families_json and levels_json (a job can have several).
REMOVED_JOB_COLUMNS = ("job_family", "seniority")
ADDED_REVIEW_COLUMNS = (("manual_verified_at", "TEXT"),)

REVIEW_STATUSES = ("REVIEW", "SAVED", "APPLIED", "REJECTED", "NOT_RELEVANT")

NOT_FOUND = 404

TagFunction = Callable[[Job], JobTags]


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
        self._migrate()
        self.conn.executescript(SCHEMA)

    def _migrate(self) -> None:
        """Bring a database created by an older version up to the current schema."""
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(jobs)")}
        if not columns:
            return  # new database: SCHEMA creates everything
        with self.conn:
            for name, definition in ADDED_JOB_COLUMNS:
                if name not in columns:
                    self.conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {definition}")
            for name in REMOVED_JOB_COLUMNS:
                if name in columns:
                    self.conn.execute(f"ALTER TABLE jobs DROP COLUMN {name}")
            review_columns = {row[1] for row in self.conn.execute("PRAGMA table_info(job_reviews)")}
            for name, definition in ADDED_REVIEW_COLUMNS:
                if review_columns and name not in review_columns:
                    self.conn.execute(f"ALTER TABLE job_reviews ADD COLUMN {name} {definition}")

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
        self,
        run_id: int,
        company: CompanyRow,
        result: BoardResult,
        tag: TagFunction | None = None,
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
                self._upsert_job(company.id, job, tag(job) if tag else JobTags(), run_id, now)
                if job.ashby_job_id not in known:
                    new += 1

            closed = open_before - seen
            self.conn.executemany(
                "UPDATE jobs SET is_open = 0 WHERE company_id = ? AND ashby_job_id = ?",
                [(company.id, job_id) for job_id in closed],
            )
        return BoardSaveResult(jobs_saved=len(seen), new_jobs=new, closed_jobs=len(closed))

    def _upsert_job(self, company_id: int, job: Job, tags: JobTags, run_id: int, now: str) -> None:
        names = (*JOB_COLUMNS, *TAG_COLUMNS)
        values = (*_job_values(job), *_tag_values(tags))
        columns = ", ".join(names)
        placeholders = ", ".join("?" * len(names))
        updates = ", ".join(f"{c} = excluded.{c}" for c in names)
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

    def retag_jobs(self, tag: TagFunction) -> int:
        """Recompute the tags of every stored job (no network). Returns jobs updated."""
        rows = self.conn.execute(
            f"SELECT id, ashby_job_id, {', '.join(JOB_COLUMNS)} FROM jobs"
        ).fetchall()
        assignments = ", ".join(f"{c} = ?" for c in TAG_COLUMNS)
        with self.conn:
            self.conn.executemany(
                f"UPDATE jobs SET {assignments} WHERE id = ?",
                [(*_tag_values(tag(_row_to_job(row))), row["id"]) for row in rows],
            )
        return len(rows)

    def tag_counts(self, column: str, *, data_jobs_only: bool = True) -> list[tuple[str, int]]:
        """Open jobs per tag of a *_json list column, most common first."""
        if column not in TAG_COLUMNS or not column.endswith("_json"):
            raise ValueError(f"Not a tag list column: {column}")
        where = "j.is_open = 1" + (" AND j.is_data_job = 1" if data_jobs_only else "")
        rows = self.conn.execute(
            f"""
            SELECT t.value AS tag, COUNT(*) AS n FROM jobs j, json_each(j.{column}) t
            WHERE {where} GROUP BY t.value ORDER BY n DESC, t.value
            """
        )
        return [(str(r["tag"]), int(r["n"])) for r in rows]

    def count_data_jobs(self) -> int:
        sql = "SELECT COUNT(*) FROM jobs WHERE is_open = 1 AND is_data_job = 1"
        return int(self.conn.execute(sql).fetchone()[0])

    # --- dashboard reads ----------------------------------------------------

    def list_jobs(self) -> list[dict[str, Any]]:
        """Every job (open and closed) for the results table; no description."""
        rows = self.conn.execute(
            """
            SELECT j.id, j.title, c.name AS company, c.ashby_slug, j.location_raw,
                j.workplace_type_raw, j.location_tags_json, j.job_families_json,
                j.is_data_job, j.levels_json, j.technologies_json, j.tech_groups_json,
                j.salary_raw, j.salary_currency, j.salary_period, j.salary_min_monthly,
                j.salary_max_monthly, j.salary_unparsed, j.published_at, j.first_seen_at,
                j.first_seen_run_id, j.is_open, j.job_url, j.apply_url
            FROM jobs j JOIN companies c ON c.id = j.company_id
            """
        )
        return [dict(r) for r in rows]

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        """One job with every column, plus its company name and board URL."""
        row = self.conn.execute(
            """
            SELECT j.*, c.name AS company, c.careers_url
            FROM jobs j JOIN companies c ON c.id = j.company_id WHERE j.id = ?
            """,
            (job_id,),
        ).fetchone()
        return dict(row) if row else None

    def latest_run(self) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM search_runs ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def count_companies_fetched_ok(self) -> int:
        sql = "SELECT COUNT(*) FROM companies WHERE last_fetch_ok = 1"
        return int(self.conn.execute(sql).fetchone()[0])

    def list_companies(self) -> list[dict[str, Any]]:
        """Companies with their stored open / data job counts and last fetch result."""
        rows = self.conn.execute(
            """
            SELECT c.id, c.name, c.ashby_slug, c.careers_url, c.website, c.country,
                c.source, c.open_jobs_reported, c.active, c.last_checked_at,
                c.last_fetch_ok, c.last_fetch_error,
                COUNT(j.id) FILTER (WHERE j.is_open = 1) AS open_jobs,
                COUNT(j.id) FILTER (WHERE j.is_open = 1 AND j.is_data_job = 1) AS data_jobs
            FROM companies c LEFT JOIN jobs j ON j.company_id = c.id
            GROUP BY c.id
            """
        )
        return [dict(r) for r in rows]

    def list_runs(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM search_runs ORDER BY id DESC")
        return [dict(r) for r in rows]

    def run_errors(self, run_id: int) -> list[dict[str, Any]]:
        """Boards that failed in a run, with the error."""
        rows = self.conn.execute(
            """
            SELECT c.name AS company, c.ashby_slug, f.status_code, f.error, f.fetched_at
            FROM company_fetches f JOIN companies c ON c.id = f.company_id
            WHERE f.run_id = ? AND f.ok = 0 ORDER BY c.name
            """,
            (run_id,),
        )
        return [dict(r) for r in rows]

    # --- reviews ------------------------------------------------------------

    def list_reviews(self) -> list[dict[str, Any]]:
        """Every review with its job's title, company and links."""
        rows = self.conn.execute(
            """
            SELECT r.*, j.title, c.name AS company, j.location_raw, j.is_open,
                j.job_url, j.apply_url
            FROM job_reviews r JOIN jobs j ON j.id = r.job_id
            JOIN companies c ON c.id = j.company_id
            ORDER BY r.updated_at DESC
            """
        )
        return [dict(r) for r in rows]

    def get_review(self, job_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM job_reviews WHERE job_id = ?", (job_id,))
        found = row.fetchone()
        return dict(found) if found else None

    def save_review(
        self,
        job_id: int,
        *,
        status: str,
        notes: str | None = None,
        manual_country_confirmation: str | None = None,
        manual_verification_source: str | None = None,
        manual_verified_at: str | None = None,
    ) -> None:
        """Create or replace the user's review of a job."""
        if status not in REVIEW_STATUSES:
            raise ValueError(f"Unknown review status: {status}")
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO job_reviews (job_id, status, notes, manual_country_confirmation,
                    manual_verification_source, manual_verified_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (job_id) DO UPDATE SET
                    status = excluded.status,
                    notes = excluded.notes,
                    manual_country_confirmation = excluded.manual_country_confirmation,
                    manual_verification_source = excluded.manual_verification_source,
                    manual_verified_at = excluded.manual_verified_at,
                    updated_at = excluded.updated_at
                """,
                (
                    job_id,
                    status,
                    notes or None,
                    manual_country_confirmation or None,
                    manual_verification_source or None,
                    manual_verified_at or None,
                    utc_now(),
                ),
            )

    def delete_review(self, job_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM job_reviews WHERE job_id = ?", (job_id,))


def _job_values(job: Job) -> tuple[Any, ...]:
    data = job.model_dump()
    data["secondary_locations_json"] = json.dumps(job.secondary_locations)
    data["is_remote"] = None if job.is_remote is None else int(job.is_remote)
    data["published_at"] = job.published_at.isoformat() if job.published_at else None
    return tuple(data[c] for c in JOB_COLUMNS)


def _tag_values(tags: JobTags) -> tuple[Any, ...]:
    return (
        json.dumps(tags.location_tags),
        json.dumps(tags.job_families),
        int(tags.is_data_job),
        json.dumps(tags.levels),
        json.dumps(tags.technologies),
        json.dumps(tags.tech_groups),
        json.dumps(tags.evidence, ensure_ascii=False),
        tags.salary_min_monthly,
        tags.salary_max_monthly,
        int(tags.salary_unparsed),
    )


def _row_to_job(row: sqlite3.Row) -> Job:
    data = {c: row[c] for c in ("ashby_job_id", *JOB_COLUMNS)}
    data["secondary_locations"] = json.loads(data.pop("secondary_locations_json") or "[]")
    if data["is_remote"] is not None:
        data["is_remote"] = bool(data["is_remote"])
    return Job.model_validate(data)
