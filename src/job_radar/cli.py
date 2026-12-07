"""Command line: `uv run job-radar discover | search | status`."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from job_radar.config import load_settings
from job_radar.pipeline import SearchProgress, discover_companies, retag_jobs, search_jobs
from job_radar.storage.database import Database


def _print_progress(p: SearchProgress) -> None:
    error = f"  last error: {p.last_error}" if p.last_error else ""
    print(
        f"\r[{p.done}/{p.total}] ok={p.succeeded} failed={p.failed} "
        f"jobs={p.jobs_fetched} new={p.new_jobs}{error}"[:160].ljust(160),
        end="",
        flush=True,
    )


def _print_tag_summary(db: Database) -> None:
    print(f"Open data jobs: {db.count_data_jobs()} of {db.count_jobs()}")
    for title, column in [
        ("Job families", "job_families_json"),
        ("Location tags", "location_tags_json"),
        ("Levels", "levels_json"),
        ("Technology groups", "tech_groups_json"),
    ]:
        counts = ", ".join(f"{tag} {n}" for tag, n in db.tag_counts(column))
        print(f"  {title} (data jobs): {counts or '-'}")


def _print_table(headers: list[str], rows: list[list[str]], right: set[int]) -> None:
    """Print a box-drawn table; columns whose index is in `right` are right-aligned."""
    widths = [max(len(str(c)) for c in col) for col in zip(headers, *rows, strict=True)]

    def line(left: str, mid: str, end: str) -> str:
        return left + mid.join("─" * (w + 2) for w in widths) + end

    def cells(values: list[str]) -> str:
        parts = [
            f" {v:>{w}} " if i in right else f" {v:<{w}} "
            for i, (v, w) in enumerate(zip(values, widths, strict=True))
        ]
        return "│" + "│".join(parts) + "│"

    print(line("┌", "┬", "┐"))
    print(cells(headers))
    print(line("├", "┼", "┤"))
    for row in rows:
        print(cells(row))
    print(line("└", "┴", "┘"))


def _print_status(db: Database) -> None:
    total = db.count_jobs(open_only=False)
    open_jobs = db.count_jobs()
    print(
        f"Jobs: {total:,} ({open_jobs:,} open, {total - open_jobs:,} closed)  "
        f"Data jobs: {db.count_data_jobs():,}  Companies: {db.count_companies():,}"
    )
    print("Latest 10 runs (newest last):")
    rows = [
        [
            str(run["id"]),
            run["started_at"][:16].replace("T", " "),
            run["status"],
            f"{run['companies_succeeded']:,} / {run['companies_attempted']:,}",
            f"{run['jobs_fetched']:,}",
            f"{run['new_jobs']:,}",
            f"{run['closed_jobs']:,}",
            f"{run['errors_count']:,}",
        ]
        for run in reversed(db.latest_runs(10))
    ]
    headers = ["Run", "Started (UTC)", "Status", "Boards ok / tried", "Jobs", "New", "Closed"]
    _print_table([*headers, "Errors"], rows, right={0, 3, 4, 5, 6, 7})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="job-radar", description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = parser.add_subparsers(dest="command", required=True)

    discover = sub.add_parser("discover", help="update the company list")
    discover.add_argument("--csv", type=Path, help="import companies from a CSV instead")

    search = sub.add_parser("search", help="fetch job boards and store the jobs")
    search.add_argument("--limit", type=int, help="only the N biggest boards (for testing)")
    search.add_argument("--company", nargs="+", metavar="SLUG", help="only these board slugs")
    search.add_argument("--retry-failed", action="store_true", help="only boards that failed")

    sub.add_parser("retag", help="re-tag stored jobs after editing config/*.yaml (no network)")
    sub.add_parser("status", help="show counts and the latest 10 runs")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = load_settings()
    with Database(settings.resolved_database_path()) as db:
        if args.command == "discover":
            new, updated = discover_companies(db, settings, args.csv)
            print(f"Companies: {new} new, {updated} updated, {db.count_companies()} total")
        elif args.command == "search":
            if db.count_companies() == 0 and not args.company:
                print("No companies yet. Run `job-radar discover` first.")
                return 1
            p = search_jobs(
                db,
                settings,
                slugs=args.company,
                only_failed=args.retry_failed,
                limit=args.limit,
                on_progress=_print_progress,
            )
            print(
                f"\nRun {p.run_id} {p.status}: {p.succeeded}/{p.total} boards ok, "
                f"{p.failed} failed, {p.jobs_fetched} jobs, {p.new_jobs} new, "
                f"{p.closed_jobs} closed"
            )
        elif args.command == "retag":
            print(f"Re-tagged {retag_jobs(db)} jobs.")
            _print_tag_summary(db)
        else:
            _print_status(db)
    return 0
