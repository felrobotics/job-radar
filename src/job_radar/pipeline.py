"""Manual pipeline steps: discover companies, then search their job boards."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from job_radar.classifiers.tagger import Tagger
from job_radar.collectors.ashby import AshbyCollector
from job_radar.collectors.base import BoardResult, JobCollector
from job_radar.config import Settings
from job_radar.discovery.deriverge import careers_url, fetch_directory, import_csv
from job_radar.http_client import make_client
from job_radar.models import Company
from job_radar.storage.database import CompanyRow, Database, TagFunction

log = logging.getLogger(__name__)


@dataclass
class SearchProgress:
    run_id: int
    total: int
    done: int = 0
    succeeded: int = 0
    failed: int = 0
    jobs_fetched: int = 0
    new_jobs: int = 0
    closed_jobs: int = 0
    last_company: str = ""
    last_error: str | None = None
    status: str = "running"


ProgressCallback = Callable[[SearchProgress], None]
StopCheck = Callable[[], bool]


def discover_companies(
    db: Database, settings: Settings, csv_path: Path | None = None
) -> tuple[int, int]:
    """Update the company registry from Deriverge (or a CSV). Returns (new, updated)."""
    if csv_path is not None:
        companies = import_csv(csv_path)
    else:
        with make_client(settings.http) as client:
            companies = fetch_directory(
                client, settings.directory.url, settings.http, settings.directory.source_name
            )
    log.info("Directory returned %d companies", len(companies))
    return db.upsert_companies(companies)


def search_jobs(
    db: Database,
    settings: Settings,
    *,
    slugs: Sequence[str] | None = None,
    only_failed: bool = False,
    limit: int | None = None,
    on_progress: ProgressCallback | None = None,
    should_stop: StopCheck | None = None,
) -> SearchProgress:
    """Fetch the job boards of the selected companies and store the jobs.

    Slugs passed explicitly that are not in the registry (the directory is
    not complete) are added as manual companies first.
    """
    if slugs:
        added = db.add_missing_companies(
            Company(name=s, ashby_slug=s, careers_url=careers_url(s), source="manual")
            for s in slugs
        )
        if added:
            log.info("Added %d companies not found in the directory", added)
    companies = db.companies_to_search(
        slugs=slugs,
        only_failed=only_failed,
        skip_without_jobs=settings.ashby.skip_companies_without_jobs,
        limit=limit,
    )
    tagger = Tagger.from_config()
    with make_client(settings.http) as client:
        collector = AshbyCollector(client, settings.http, settings.ashby.board_url)
        return run_search(
            db,
            collector,
            companies,
            concurrency=settings.http.concurrency,
            tag=tagger.tag,
            on_progress=on_progress,
            should_stop=should_stop,
        )


def run_search(
    db: Database,
    collector: JobCollector,
    companies: Sequence[CompanyRow],
    *,
    concurrency: int,
    tag: TagFunction | None = None,
    on_progress: ProgressCallback | None = None,
    should_stop: StopCheck | None = None,
) -> SearchProgress:
    """Fetch boards in a small thread pool; write to SQLite from this thread only.

    Each board is committed as soon as it arrives, so stopping (button or
    Ctrl+C) keeps everything fetched so far.
    """
    progress = SearchProgress(run_id=db.start_run(), total=len(companies))
    pool = ThreadPoolExecutor(max_workers=max(concurrency, 1))
    futures: dict[Future[BoardResult], CompanyRow] = {
        pool.submit(collector.fetch_board, c.ashby_slug): c for c in companies
    }
    try:
        for future in as_completed(futures):
            company = futures[future]
            result = future.result()
            saved = db.save_board_result(progress.run_id, company, result, tag)
            _update(progress, company, result, saved.jobs_saved, saved.new_jobs, saved.closed_jobs)
            if on_progress:
                on_progress(progress)
            if should_stop and should_stop():
                progress.status = "cancelled"
                break
        else:
            progress.status = "completed"
    except KeyboardInterrupt:
        progress.status = "cancelled"
        log.warning("Search interrupted; partial results are saved")
    except Exception:
        progress.status = "failed"
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        db.finish_run(
            progress.run_id,
            status=progress.status,
            companies_attempted=progress.done,
            companies_succeeded=progress.succeeded,
            jobs_fetched=progress.jobs_fetched,
            new_jobs=progress.new_jobs,
            closed_jobs=progress.closed_jobs,
            errors_count=progress.failed,
        )
    return progress


def retag_jobs(db: Database) -> int:
    """Re-read the keyword files and re-tag every stored job, without fetching anything."""
    return db.retag_jobs(Tagger.from_config().tag)


def _update(
    progress: SearchProgress,
    company: CompanyRow,
    result: BoardResult,
    jobs_saved: int,
    new_jobs: int,
    closed_jobs: int,
) -> None:
    progress.done += 1
    progress.last_company = company.name
    if result.ok:
        progress.succeeded += 1
        progress.jobs_fetched += jobs_saved
        progress.new_jobs += new_jobs
        progress.closed_jobs += closed_jobs
        progress.last_error = None
    else:
        progress.failed += 1
        progress.last_error = f"{company.ashby_slug}: {result.error}"
        log.warning("Board failed: %s", progress.last_error)
