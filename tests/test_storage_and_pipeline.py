import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from job_radar.classifiers.tagger import Tagger
from job_radar.collectors.base import BoardResult
from job_radar.models import Company, Job
from job_radar.pipeline import run_search
from job_radar.storage.database import Database, utc_now


def company(slug: str, open_jobs: int | None = 5) -> Company:
    return Company(
        name=slug.title(),
        ashby_slug=slug,
        careers_url=f"https://jobs.ashbyhq.com/{slug}",
        source="test",
        open_jobs_reported=open_jobs,
    )


def job(job_id: str, title: str = "ML Engineer") -> Job:
    return Job(ashby_job_id=job_id, title=title, job_url=f"https://jobs.ashbyhq.com/x/{job_id}")


class FakeCollector:
    source = "fake"

    def __init__(self, boards: dict[str, BoardResult]) -> None:
        self.boards = boards

    def fetch_board(self, slug: str) -> BoardResult:
        return self.boards[slug]


@pytest.fixture
def db() -> Iterator[Database]:
    database = Database(":memory:")
    yield database
    database.close()


def test_upsert_companies_counts_new_and_updated(db: Database) -> None:
    assert db.upsert_companies([company("a"), company("b")]) == (2, 0)
    assert db.upsert_companies([company("a"), company("c")]) == (1, 1)
    assert db.count_companies() == 3


def test_companies_to_search_skips_empty_boards_and_orders_by_size(db: Database) -> None:
    db.upsert_companies([company("small", 1), company("big", 50), company("empty", 0)])
    assert [c.ashby_slug for c in db.companies_to_search()] == ["big", "small"]
    assert [c.ashby_slug for c in db.companies_to_search(limit=1)] == ["big"]
    assert len(db.companies_to_search(skip_without_jobs=False)) == 3


def test_search_dedupes_detects_new_and_closed_and_keeps_reviews(db: Database) -> None:
    db.upsert_companies([company("acme")])
    companies = db.companies_to_search()

    first = run_search(
        db,
        FakeCollector({"acme": BoardResult("acme", [job("1"), job("2"), job("2")])}),
        companies,
        concurrency=2,
    )
    assert (first.status, first.jobs_fetched, first.new_jobs) == ("completed", 2, 2)

    job_1 = db.conn.execute("SELECT id FROM jobs WHERE ashby_job_id = '1'").fetchone()[0]
    db.conn.execute(
        "INSERT INTO job_reviews (job_id, status, notes, updated_at) VALUES (?, 'SAVED', 'hi', ?)",
        (job_1, utc_now()),
    )

    second = run_search(
        db,
        FakeCollector({"acme": BoardResult("acme", [job("1", "Senior ML Engineer"), job("3")])}),
        companies,
        concurrency=2,
    )
    assert (second.new_jobs, second.closed_jobs) == (1, 1)
    assert db.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 3
    assert db.count_jobs() == 2

    row = db.conn.execute("SELECT title, is_open FROM jobs WHERE ashby_job_id = '1'").fetchone()
    assert tuple(row) == ("Senior ML Engineer", 1)
    review = db.conn.execute("SELECT status, notes FROM job_reviews").fetchone()
    assert tuple(review) == ("SAVED", "hi")


def test_failed_board_is_logged_and_keeps_existing_jobs_open(db: Database) -> None:
    db.upsert_companies([company("acme"), company("gone")])
    companies = db.companies_to_search()
    run_search(
        db,
        FakeCollector(
            {"acme": BoardResult("acme", [job("1")]), "gone": BoardResult("gone", [job("9")])}
        ),
        companies,
        concurrency=1,
    )
    progress = run_search(
        db,
        FakeCollector(
            {
                "acme": BoardResult("acme", error="Timeout"),
                "gone": BoardResult("gone", error="HTTP 404", status_code=404),
            }
        ),
        companies,
        concurrency=1,
    )
    assert (progress.succeeded, progress.failed) == (0, 2)
    assert db.count_jobs() == 2
    assert [c.ashby_slug for c in db.companies_to_search(only_failed=True)] == ["acme"]
    run = db.latest_runs(1)[0]
    assert (run["status"], run["errors_count"]) == ("completed", 2)


def test_stop_request_cancels_run_and_keeps_partial_results(db: Database) -> None:
    db.upsert_companies([company(f"c{i}", 10 - i) for i in range(5)])
    boards = {f"c{i}": BoardResult(f"c{i}", [job(f"c{i}-1")]) for i in range(5)}
    progress = run_search(
        db,
        FakeCollector(boards),
        db.companies_to_search(),
        concurrency=1,
        should_stop=lambda: True,
    )
    assert progress.status == "cancelled"
    assert progress.done == 1
    assert db.count_jobs() >= 1
    assert db.latest_runs(1)[0]["status"] == "cancelled"


def test_add_missing_companies_does_not_touch_existing(db: Database) -> None:
    db.upsert_companies([company("acme", 7)])
    added = db.add_missing_companies([company("acme", None), company("newco", None)])
    assert added == 1
    rows = db.conn.execute("SELECT ashby_slug, open_jobs_reported FROM companies ORDER BY 1")
    assert [tuple(r) for r in rows] == [("acme", 7), ("newco", None)]


def test_search_stores_tags_and_retag_recomputes_them(db: Database) -> None:
    db.upsert_companies([company("acme")])
    remote_ml = job("1", "Senior ML Engineer").model_copy(
        update={"location_raw": "Colombia", "workplace_type_raw": "Remote"}
    )
    tagger = Tagger.from_config()
    run_search(
        db,
        FakeCollector({"acme": BoardResult("acme", [remote_ml, job("2", "Recruiter")])}),
        db.companies_to_search(),
        concurrency=1,
        tag=tagger.tag,
    )
    row = db.conn.execute(
        "SELECT location_tags_json, levels_json, is_data_job FROM jobs WHERE ashby_job_id = '1'"
    ).fetchone()
    assert tuple(row) == ('["Colombia", "Remote"]', '["Senior"]', 1)
    assert db.count_data_jobs() == 1

    db.conn.execute("UPDATE jobs SET location_tags_json = '[]', is_data_job = 0")
    assert db.retag_jobs(tagger.tag) == 2
    assert db.count_data_jobs() == 1
    assert dict(db.tag_counts("location_tags_json")) == {"Colombia": 1, "Remote": 1}


def test_old_database_is_migrated(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE jobs (id INTEGER PRIMARY KEY, company_id INTEGER, title TEXT,
            is_open INTEGER NOT NULL DEFAULT 1, job_family TEXT,
            seniority TEXT, location_tags_json TEXT NOT NULL DEFAULT '[]');
        INSERT INTO jobs (title) VALUES ('Data Engineer');
        """
    )
    conn.close()
    with Database(path) as migrated:
        columns = {r[1] for r in migrated.conn.execute("PRAGMA table_info(jobs)")}
        assert {"job_families_json", "levels_json", "salary_min_monthly"} <= columns
        assert not {"job_family", "seniority"} & columns
        assert migrated.conn.execute("SELECT title FROM jobs").fetchone()[0] == "Data Engineer"


def test_reviews_save_update_list_and_delete(db: Database) -> None:
    db.upsert_companies([company("acme")])
    run_search(
        db,
        FakeCollector({"acme": BoardResult("acme", [job("1")])}),
        db.companies_to_search(),
        concurrency=1,
    )
    job_id = db.list_jobs()[0]["id"]

    db.save_review(job_id, status="SAVED", notes="looks good")
    db.save_review(
        job_id,
        status="APPLIED",
        notes="applied",
        manual_country_confirmation="COLOMBIA_CONFIRMED",
        manual_verification_source="posting",
        manual_verified_at="2026-12-07",
    )
    review = db.get_review(job_id)
    assert review is not None
    assert (review["status"], review["notes"], review["manual_verified_at"]) == (
        "APPLIED",
        "applied",
        "2026-12-07",
    )
    assert [r["title"] for r in db.list_reviews()] == ["ML Engineer"]

    with pytest.raises(ValueError, match="Unknown review status"):
        db.save_review(job_id, status="MAYBE")

    db.delete_review(job_id)
    assert db.get_review(job_id) is None
