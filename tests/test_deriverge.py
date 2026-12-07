from pathlib import Path

import pytest

from job_radar.discovery.deriverge import (
    DirectoryFormatError,
    import_csv,
    parse_directory,
    slug_from_careers_url,
)

PAYLOAD = {
    "ats": "ashby",
    "updated": "2026-11-25",
    "columns": ["company", "key", "country", "openJobs", "website"],
    "rows": [
        ["OpenAI", "openai", "US", 877, "https://openai.com/"],
        ["Ideal Dental", "ideal dental", None, 3, None],
        ["", "no-name", "US", 1, None],
        ["OpenAI again", "openai", "US", 1, None],
        "not a row",
    ],
}


def test_parse_directory_reads_columns_by_name_and_dedupes() -> None:
    companies = parse_directory(PAYLOAD, "deriverge")
    assert [c.ashby_slug for c in companies] == ["openai", "ideal dental"]
    openai = companies[0]
    assert openai.name == "OpenAI"
    assert openai.country == "US"
    assert openai.open_jobs_reported == 877
    assert openai.careers_url == "https://jobs.ashbyhq.com/openai"
    assert companies[1].careers_url == "https://jobs.ashbyhq.com/ideal%20dental"


def test_parse_directory_handles_reordered_columns() -> None:
    payload = {"columns": ["key", "company"], "rows": [["acme", "Acme"]]}
    [company] = parse_directory(payload, "deriverge")
    assert (company.name, company.ashby_slug, company.open_jobs_reported) == ("Acme", "acme", None)


def test_parse_directory_rejects_wrong_shape() -> None:
    with pytest.raises(DirectoryFormatError):
        parse_directory({"columns": ["name"], "rows": []}, "deriverge")
    with pytest.raises(DirectoryFormatError):
        parse_directory([], "deriverge")


def test_slug_from_careers_url() -> None:
    assert slug_from_careers_url("https://jobs.ashbyhq.com/ideal%20dental") == "ideal dental"
    assert slug_from_careers_url("jobs.ashbyhq.com/openai/") == "openai"
    assert slug_from_careers_url("https://boards.greenhouse.io/openai") is None


def test_import_csv_accepts_deriverge_export_and_simple_format(tmp_path: Path) -> None:
    export = tmp_path / "export.csv"
    export.write_text(
        "company,careers_page,website,main_country,open_jobs,ats\n"
        "OpenAI,https://jobs.ashbyhq.com/openai,https://openai.com,US,877,Ashby\n"
        "Bad,https://example.com/x,,,,Ashby\n"
    )
    simple = tmp_path / "simple.csv"
    simple.write_text("company_name,ashby_slug\nAcme,acme\n")

    [openai] = import_csv(export)
    assert (openai.ashby_slug, openai.country, openai.open_jobs_reported) == ("openai", "US", 877)
    [acme] = import_csv(simple)
    assert acme.ashby_slug == "acme"
