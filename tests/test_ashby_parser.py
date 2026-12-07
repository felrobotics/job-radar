import json
from pathlib import Path

import httpx

from job_radar.collectors.ashby import AshbyCollector, parse_board
from job_radar.config import HttpSettings

FIXTURE = Path(__file__).parent / "fixtures" / "ashby_board.json"


def load_fixture() -> dict[str, object]:
    return json.loads(FIXTURE.read_text())


def test_parse_board_normalizes_jobs_and_skips_invalid() -> None:
    result = parse_board("example", load_fixture())

    assert result.ok
    assert result.invalid_jobs == 1
    assert [j.ashby_job_id for j in result.jobs] == ["job-1", "job-2"]

    job = result.jobs[0]
    assert job.title == "Applied AI Engineer"
    assert job.location_raw == "Remote, Americas"
    assert job.secondary_locations == ["Bogota"]
    assert job.address_country == "United States"
    assert job.is_remote is True
    assert job.workplace_type_raw == "Remote"
    assert job.apply_url == "https://jobs.ashbyhq.com/example/job-1/application"
    assert job.published_at is not None and job.published_at.year == 2026


def test_salary_comes_from_salary_component_only() -> None:
    job = parse_board("example", load_fixture()).jobs[0]
    assert job.salary_min == 200000
    assert job.salary_max == 260000
    assert job.salary_currency == "USD"
    assert job.salary_period == "year"
    assert job.salary_raw == "$200K – $260K • Offers Equity"  # noqa: RUF001 (real Ashby text)


def test_job_without_compensation_has_no_salary() -> None:
    job = parse_board("example", load_fixture()).jobs[1]
    assert job.salary_min is None
    assert job.salary_currency is None
    assert job.salary_raw is None


def test_unexpected_shape_is_an_error() -> None:
    result = parse_board("example", {"error": "nope"})
    assert not result.ok
    assert result.jobs == []


def _collector(handler: httpx.MockTransport) -> AshbyCollector:
    client = httpx.Client(transport=handler)
    http = HttpSettings(max_retries=0, backoff_seconds=0)
    return AshbyCollector(client, http, "https://api.example/board/{slug}?x=1")


def test_fetch_board_url_encodes_slug() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"jobs": []})

    result = _collector(httpx.MockTransport(handler)).fetch_board("ideal dental")
    assert result.ok
    assert seen == ["https://api.example/board/ideal%20dental?x=1"]


def test_fetch_board_404_is_reported() -> None:
    collector = _collector(httpx.MockTransport(lambda r: httpx.Response(404, text="Not Found")))
    result = collector.fetch_board("missing")
    assert not result.ok
    assert result.status_code == 404
