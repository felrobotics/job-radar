"""Keyword tagging, using the real files in config/."""

import pytest

from job_radar.classifiers.keywords import KeywordMatcher, phrase_pattern
from job_radar.classifiers.salary import monthly_salary
from job_radar.classifiers.tagger import Tagger
from job_radar.models import Job

TAGGER = Tagger.from_config()


def make_job(
    title: str = "Engineer",
    location: str | None = None,
    workplace: str | None = None,
    description: str | None = None,
    **salary: object,
) -> Job:
    return Job.model_validate(
        {
            "ashby_job_id": "1",
            "title": title,
            "job_url": "https://jobs.ashbyhq.com/x/1",
            "location_raw": location,
            "workplace_type_raw": workplace,
            "description_plain": description,
            **salary,
        }
    )


# --- Spec section 13: required geographic cases -----------------------------

SECTION_13 = [
    ("Remote, Americas", {"Americas", "Remote"}),
    ("Americas (US time zones)", {"Americas", "US time zones"}),
    ("Remote - LATAM", {"LATAM", "Remote"}),
    ("Remote - Colombia", {"Colombia", "Remote"}),
    ("Remote - Worldwide", {"Worldwide", "Remote"}),
    ("Remote - United States", {"United States", "Remote"}),
    ("Remote - US and Canada", {"United States", "Canada", "Remote"}),
    (
        "Remote - Americas: Brazil, Mexico, Colombia",
        {"Americas", "Brazil", "Mexico", "Colombia", "Remote"},
    ),
    ("Remote (must overlap 4 hours with EST)", {"US time zones", "Remote"}),
    ("Remote", {"Remote"}),
]


@pytest.mark.parametrize(("location", "expected"), SECTION_13)
def test_section_13_location_cases(location: str, expected: set[str]) -> None:
    tags = TAGGER.tag(make_job(location=location))
    assert expected <= set(tags.location_tags)
    # every tag says which text produced it
    assert set(tags.evidence["location"]) == set(tags.location_tags)


def test_plain_remote_gets_only_remote() -> None:
    assert TAGGER.tag(make_job(location="Remote")).location_tags == ["Remote"]


def test_evidence_shows_the_matched_text() -> None:
    tags = TAGGER.tag(make_job(location="Remote (must overlap 4 hours with EST)"))
    assert tags.evidence["location"]["US time zones"] == "EST"


def test_workplace_type_adds_remote_when_text_does_not_say_it() -> None:
    tags = TAGGER.tag(make_job(location="Colombia", workplace="Remote"))
    assert set(tags.location_tags) == {"Colombia", "Remote"}
    assert tags.evidence["location"]["Remote"] == "workplace type: Remote"


@pytest.mark.parametrize(("workplace", "tag"), [("Hybrid", "Hybrid"), ("OnSite", "On-site")])
def test_workplace_type_hybrid_and_onsite(workplace: str, tag: str) -> None:
    assert TAGGER.tag(make_job(location="Bogota", workplace=workplace)).location_tags == [
        "Colombia",
        tag,
    ]


def test_is_remote_flag_used_only_without_workplace_type() -> None:
    job = make_job(location="Mexico City").model_copy(update={"is_remote": True})
    assert "Remote" in TAGGER.tag(job).location_tags
    hybrid = job.model_copy(update={"workplace_type_raw": "Hybrid"})
    assert "Remote" not in TAGGER.tag(hybrid).location_tags


def test_secondary_locations_are_tagged() -> None:
    job = make_job(location="New York").model_copy(update={"secondary_locations": ["Medellín"]})
    assert "Colombia" in TAGGER.tag(job).location_tags


@pytest.mark.parametrize("location", ["West Coast", "Estonia", "Australia", "Houston, TX"])
def test_whole_words_only(location: str) -> None:
    tags = set(TAGGER.tag(make_job(location=location)).location_tags)
    assert not tags & {"US time zones", "United States"}


# --- Job families -------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "families"),
    [
        ("Senior Machine Learning Engineer", ["ML / Applied Science"]),
        ("Applied AI Engineer", ["AI"]),
        ("Senior Data Scientist, Product", ["Data Science"]),
        ("Data Engineer", ["Data Engineering"]),
        ("Analytics Engineer", ["Analytics / BI"]),
        ("BI Developer", ["Analytics / BI"]),
        ("Senior Data Analyst", ["Analytics / BI"]),
        ("MLOps Engineer", ["ML / Applied Science"]),
        ("Machine Learning Engineer, Evals", ["ML / Applied Science", "AI"]),
        ("Account Executive", []),
        ("Datacenter Networking Technician, AI Compute Deployment", []),
        ("HTML Email Developer", []),
    ],
)
def test_job_families(title: str, families: list[str]) -> None:
    tags = TAGGER.tag(make_job(title=title))
    assert tags.job_families == families
    assert tags.is_data_job == bool(families)


# --- Levels -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "levels"),
    [
        ("Senior/Lead Machine Learning Engineer", ["Senior", "Lead"]),
        ("Sr. Data Scientist", ["Senior"]),
        ("Staff ML Engineer", ["Staff/Principal"]),
        ("Data Science Manager", ["Manager/Director/Head"]),
        ("Head of Data", ["Manager/Director/Head"]),
        ("Junior Data Analyst", ["Intern/Junior"]),
        ("Data Scientist", []),
        ("Leadership Coach", []),
    ],
)
def test_levels(title: str, levels: list[str]) -> None:
    assert TAGGER.tag(make_job(title=title)).levels == levels


# --- Technologies ---------------------------------------------------------------


def test_technologies_and_groups() -> None:
    description = (
        "You will build agentic systems with LangGraph and Amazon Bedrock, ship RAG "
        "pipelines, track experiments in MLflow and write Python on AWS."
    )
    tags = TAGGER.tag(make_job(description=description))
    assert set(tags.technologies) == {
        "Agentic",
        "LangGraph",
        "Amazon Bedrock",
        "RAG",
        "MLflow",
        "Python",
        "AWS",
    }
    assert set(tags.tech_groups) == {"AI", "MLOps", "Programming", "Cloud"}


def test_technology_aliases_and_plurals() -> None:
    tags = TAGGER.tag(make_job(description="Experience with sklearn and large language models."))
    assert {"scikit-learn", "LLM"} <= set(tags.technologies)


# --- Salary -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("period", "amount", "monthly"),
    [("year", 120_000, 10_000), ("month", 7_000, 7_000), ("hour", 60, 10_400)],
)
def test_monthly_salary(period: str, amount: float, monthly: float) -> None:
    job = make_job(
        salary_raw="x",
        salary_min=amount,
        salary_max=amount,
        salary_currency="USD",
        salary_period=period,
    )
    assert monthly_salary(job) == (monthly, monthly, False)


def test_one_time_amount_is_unparsed() -> None:
    job = make_job(
        salary_raw="$75 once",
        salary_min=75,
        salary_max=75,
        salary_currency="USD",
        salary_period="1 time",
    )
    assert monthly_salary(job) == (None, None, True)


def test_missing_currency_is_unparsed_and_no_salary_is_not() -> None:
    job = make_job(salary_raw="$100K", salary_min=100_000, salary_period="year")
    assert monthly_salary(job) == (None, None, True)
    assert monthly_salary(make_job()) == (None, None, False)


# --- Matcher details ----------------------------------------------------------


def test_phrase_pattern_flexible_separators() -> None:
    matcher = KeywordMatcher({"US time zones": ["US time zone"]})
    for text in ["US time zones", "US time-zones", "US timezones", "us TIME ZONE"]:
        assert matcher.match(text) == {"US time zones": text}
    assert phrase_pattern("EST").startswith("(?<![A-Za-z0-9])")
