"""Smoke test: every dashboard page renders against a small database."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from job_radar.classifiers.tagger import Tagger
from job_radar.collectors.base import BoardResult
from job_radar.config import DATABASE_ENV_VAR
from job_radar.models import Company, Job
from job_radar.pipeline import run_search
from job_radar.storage.database import Database

APP = str(Path(__file__).parents[1] / "dashboard" / "app.py")
PAGES = [
    "pages/home.py",
    "pages/jobs.py",
    "pages/my_jobs.py",
    "pages/companies.py",
    "pages/runs.py",
]


class OneBoard:
    source = "fake"

    def fetch_board(self, slug: str) -> BoardResult:
        jobs = [
            Job(
                ashby_job_id="1",
                title="Senior Machine Learning Engineer",
                job_url="https://jobs.ashbyhq.com/acme/1",
                location_raw="Remote, Americas",
                workplace_type_raw="Remote",
                salary_raw="$180K",
                salary_min=180_000,
                salary_max=180_000,
                salary_currency="USD",
                salary_period="year",
            ),
            Job(ashby_job_id="2", title="Recruiter", job_url="https://jobs.ashbyhq.com/acme/2"),
        ]
        return BoardResult(slug, jobs)


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "test.db"
    monkeypatch.setenv(DATABASE_ENV_VAR, str(path))
    with Database(path) as db:
        db.upsert_companies(
            [Company(name="Acme", ashby_slug="acme", careers_url="https://x", source="t")]
        )
        run_search(
            db, OneBoard(), db.companies_to_search(), concurrency=1, tag=Tagger.from_config().tag
        )
        db.save_review(db.list_jobs()[0]["id"], status="SAVED", notes="nice")
    yield path


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(database: Path, page: str) -> None:
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.switch_page(page).run()
    assert not app.exception, app.exception


def test_jobs_page_counts_data_jobs(database: Path) -> None:
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.switch_page("pages/jobs.py").run()
    assert "1 jobs match" in app.caption[0].value
    app.sidebar.toggle[0].set_value(False).run()
    assert "2 jobs match" in app.caption[0].value
