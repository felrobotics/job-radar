# Remote Americas Job Radar

## Functional and technical specification for building the MVP with Claude Code

**Goal:** build a local Python application that discovers Machine
Learning, AI and Data Science job openings published directly by
companies that accept remote work from Latin America, especially
Colombia.

**Execution mode:** manual, on demand. Do not implement cron, Airflow,
APScheduler, workers or any periodic execution.

------------------------------------------------------------------------

## 1. Context and problem

A traditional LinkedIn search tends to show many positions from
consultancies, staffing and outsourcing firms (for example, companies
that hire talent to place it with clients). The goal of this project is
to find direct-hire opportunities with product, SaaS, fintech, AI
companies and international startups.

An especially valuable geographic signal is a posting that says:

-   `Remote, Americas`
-   `Remote - Americas`
-   `Americas (US time zones)`
-   `Americas time zones`
-   `US time zone overlap`
-   `LATAM` / `Latin America`
-   `Worldwide` / `Global` / `Any country`
-   `Colombia`, or an explicit list of countries that includes Colombia

A mention of `Americas` signals that the company might accept candidates
outside the United States, but **it does not prove on its own that
Colombia is eligible**. The system must keep the original location text
and avoid unverified claims.

`US time zones` usually means the worker can be in another country but
must work in, or overlap with, US hours. Colombia (UTC-5) usually has a
practical overlap with US hours, but each posting must be judged on its
own requirements.

## 2. Expected result

A local web application, run from the user's computer, with Streamlit
as the interface.

Usage flow:

1.  The user starts the application from the terminal.
2.  Opens the dashboard in the browser.
3.  Presses **Search for jobs** to run a manual search.
4.  The system fetches/updates the list of companies and queries their
    public Ashby job boards.
5.  It tags the jobs by location, job family, seniority, technologies
    and salary.
6.  It saves the results in SQLite.
7.  The user explores, filters and opens the jobs from the dashboard.
8.  Another time, the user can run a new manual search and compare the
    results with the stored ones.

There must also be an **Explore saved jobs** mode that shows what is
already stored without querying the sources again.

## 3. Data sources

### 3.1 Deriverge directory of Ashby companies

Directory shared during the conversation:

https://deriverge.com/tools/companies-using-ashby/

The research noted that the directory listed about 3,505 companies with
public Ashby job boards. This number is a reference observed at the
time, not a fixed value: the application must fetch the current list
and must not hard-code the total.

Purpose:

-   Discover companies that use Ashby.
-   Get the identifier/slug of each public job board.
-   Build the local company registry.

**Important:** inspect the page's HTML, links, structure and possible
data sources before implementing the extractor. Do not assume its
structure or endpoints will stay stable. Implement pagination if it
exists and log errors. If automatic extraction is not reliable, allow
importing a CSV of companies as an alternative.

Minimum company fields:

-   `company_name`
-   `ashby_slug`
-   `careers_url`
-   `directory_source`
-   `discovered_at`
-   `last_checked_at`
-   `active` (if it can be determined)

#### 3.1.1 Directory data source (verified 2026-11-27)

No HTML scraping is needed. The directory page loads its table from a
static JSON file:

``` text
https://deriverge.com/tools/data/ats/ashby.json
```

Findings:

-   License: CC BY 4.0 (attribution to Deriverge). `robots.txt` allows
    all.
-   Updated daily by Deriverge (`"updated": "2026-11-25"` at
    inspection).
-   No pagination: one file of about 200 KB with every company.
-   Shape:

``` json
{
  "ats": "ashby", "name": "Ashby", "updated": "2026-11-25",
  "cap": null, "unit": "companies",
  "columns": ["company", "key", "country", "openJobs", "website"],
  "rows": [["OpenAI", "openai", "US", 877, "https://openai.com/"], ...]
}
```

-   `key` is the Ashby board slug. Careers URL:
    `https://jobs.ashbyhq.com/{key}`.
-   At inspection: 3,505 companies, about 63,300 open jobs, 164
    companies with 0 open jobs, no duplicate or empty slugs.
-   Some slugs contain spaces (e.g. `ideal dental`), so they must be
    URL-encoded when calling the Ashby API.
-   Read columns by name from `columns`, not by position.
-   Fallback: CSV import (the page's own CSV export has the columns
    `company, careers_page, website, main_country, open_jobs, ats`).

### 3.2 Ashby public job posting API

Official documentation:
https://developers.ashbyhq.com/docs/public-job-posting-api

Example endpoint:

``` text
https://api.ashbyhq.com/posting-api/job-board/{company_slug}?includeCompensation=true
```

Conceptual example with `curl`:

``` bash
curl "https://api.ashbyhq.com/posting-api/job-board/montecarlodata?includeCompensation=true"
```

The public API can return information such as:

-   title
-   location
-   secondary locations
-   workplace type
-   remote flag
-   plain-text description
-   publish date
-   job URL
-   apply URL
-   compensation, when available

Do not assume every board returns every field or that the schema never
changes. Validate and normalize responses with Pydantic. Handle empty
responses, HTTP errors, timeouts and schema changes.

Do not scrape the HTML of each posting if the public API provides the
needed data.

#### 3.2.1 Verified response schema (2026-11-27)

Tested with `montecarlodata`, `revenuecat` and `nousresearch`
(`apiVersion: 1`). The response is `{"apiVersion": ..., "jobs": [...]}`.
Every job had these fields:

`id`, `title`, `department`, `team`, `employmentType`, `location`,
`secondaryLocations` (list of `{location, address}`), `publishedAt`,
`isListed`, `isRemote`, `workplaceType`, `address.postalAddress`
(`addressCountry`, `addressRegion`, `addressLocality`), `jobUrl`,
`applyUrl`, `descriptionHtml`, `descriptionPlain`,
`shouldDisplayCompensationOnJobPostings`, `compensation`.

Compensation is already structured, so no free-text parsing is needed:

``` json
"compensation": {
  "compensationTierSummary": "$220K • Offers Equity",
  "scrapeableCompensationSalarySummary": "$220K",
  "summaryComponents": [
    {"compensationType": "Salary", "interval": "1 YEAR",
     "currencyCode": "USD", "minValue": 220000, "maxValue": 220000},
    {"compensationType": "EquityPercentage", "interval": "NONE",
     "currencyCode": null, "minValue": null, "maxValue": null}
  ]
}
```

Seen `compensationType` values: `Salary`, `EquityPercentage`,
`EquityCashValue`, `Commission`. Salary is taken from the `Salary`
component; the others are not added to it.

Observed location strings: `Remote, Americas`, `Americas`,
`Americas (US time zones)`, `Remote, US`, `London`, `New York City`.

An unknown slug returns HTTP 404 (`Not Found`). The job `id` is a stable
UUID and is used as the dedup key together with the company.

### 3.3 Future sources

The MVP must focus on Ashby. Design connector interfaces so Greenhouse
and Lever can be added later, but **do not implement those connectors
in the first version**.

## 4. Job profiles to detect

> **MVP decision (2026-12-07):** job families are keyword lists matched
> on the title (`config/job_titles.yaml`): ML / Applied Science, AI,
> Data Science, Data Engineering and a new **Analytics / BI** family
> (Data Analyst, BI Engineer, Analytics Engineer, Product Analyst…). A
> job matching any family is a **data job**. Every job is stored; the
> dashboard shows only data jobs by default, with a switch to show all.

Include synonyms and title variants. Matching must be flexible and
configurable through YAML.

### Machine Learning / Applied Science

-   Senior Machine Learning Engineer
-   Machine Learning Engineer
-   Applied Machine Learning Engineer
-   Applied Scientist
-   Machine Learning Scientist
-   Research Scientist
-   ML Platform Engineer
-   MLOps Engineer
-   ML Infrastructure Engineer
-   Recommender Systems Engineer
-   Search / Ranking Engineer

### Data Science

-   Senior Data Scientist
-   Data Scientist
-   Applied Data Scientist
-   Product Data Scientist
-   Decision Scientist
-   Research Data Scientist
-   Quantitative Data Scientist
-   Data Science Manager (optional; classify separately)

### AI / LLM / Agentic Systems

-   Senior AI Engineer
-   AI Engineer
-   Applied AI Engineer
-   LLM Engineer
-   Agentic AI Engineer
-   AI Platform Engineer
-   AI Research Engineer
-   Generative AI Engineer
-   AI Evaluation Engineer
-   Evals Engineer

### Data Engineering (secondary category)

-   Senior Data Engineer
-   Data Engineer
-   Analytics Engineer
-   Data Platform Engineer

The interface must let the user turn job families on and off. The main
priorities are Senior ML Engineer, Applied AI Engineer and Senior Data
Scientist.

## 5. Geographic classification

> **MVP decision (2026-11-27):** the keywords in this section are used
> as **simple filters**. Each job is tagged with every location keyword
> found in its location and secondary locations, and the user filters
> by those tags. No precedence rules or eligibility state machine in the
> MVP. The original location text is always shown. The states below are
> kept as reference for a later version.

Location is one of the most important attributes of the product. Build
a rule-based, auditable and configurable matcher. Do not use a paid LLM
as a dependency of the MVP.

### 5.1 Eligibility states (reference for a later version)

| State | Meaning |
|---|---|
| `CONFIRMED_COLOMBIA` | Colombia appears explicitly among the allowed countries or locations |
| `CONFIRMED_LATAM` | The posting explicitly says LATAM / Latin America is an eligible region |
| `AMERICAS_UNVERIFIED` | Says Americas, but does not confirm the allowed countries |
| `US_TIMEZONE_REQUIRED` | Requires overlap with US hours; eligible country not yet confirmed |
| `WORLDWIDE_UNVERIFIED` | Says Worldwide / Global / Any country, but there may be legal or payroll restrictions |
| `COUNTRY_LIST_REVIEW` | A country list was found; check whether it includes Colombia |
| `NORTH_AMERICA_ONLY` | The posting seems limited to the US/Canada or another restricted definition of North America |
| `US_ONLY` | United States only |
| `NOT_REMOTE_OR_UNCLEAR` | No remote condition found, or not enough information |

The states may be extended, but must stay separate: `Americas` does not
equal `LATAM`, and `US time zones` is a working-hours condition, not a
confirmation of country eligibility.

### 5.2 Words and expressions to detect

-   `Remote, Americas`
-   `Remote - Americas`
-   `Americas`
-   `Americas (US time zones)`
-   `Americas time zones`
-   `North American time zones`
-   `US time zones`
-   `US time zone overlap`
-   `EST overlap`
-   `Eastern Time`
-   `UTC-5`
-   `LATAM`
-   `Latin America`
-   `South America`
-   `Worldwide`
-   `Global`
-   `Any country`
-   `Colombia`
-   `Mexico`
-   `Brazil`
-   `Argentina`

Do not treat a posting as confirmed for Colombia just because it
mentions Americas, US time zones, North America, or is remote.

> **MVP decision (2026-12-07):** the Remote, Hybrid and On-site tags
> come from the location text **or** Ashby's workplace type (or
> `isRemote` when the workplace type is missing), because the location
> text often omits "remote" (e.g. location "Colombia", workplace type
> Remote). Explained in the README.

### 5.3 Keep the evidence

For each job store:

-   `location_raw`: original location text.
-   `workplace_type_raw`: original workplace type.
-   The location tags that matched.

Always show the original text next to the tags so the user can verify
them.

## 6. Extracting and normalizing other attributes

### Seniority

> **MVP decision (2026-12-07):** seniority is a set of optional **level
> tags** read from the title only: Intern/Junior, Senior,
> Staff/Principal, Lead, Manager/Director/Head. A title can have several
> or none; no "Mid-level" or "Unknown" is guessed. The dashboard filters
> by level (including "No level in title") and shows every level by
> default.

Classify as:

-   Intern / Junior
-   Mid-level
-   Senior
-   Staff / Principal
-   Manager / Director
-   Unknown

Do not infer seniority only from years of experience if the title does
not say it. The description can add extra evidence.

### Technologies and skills

> **MVP decision (2026-12-07):** technologies are listed under groups in
> `config/technology_keywords.yaml` (Programming, ML, MLOps, AI, Data,
> Cloud). The AI group includes LLM/RAG tools and agent technologies
> (agentic, AI agents, multi-agent, LangGraph, CrewAI, MCP, Amazon
> Bedrock). Each job stores its technologies and their groups; filtering
> by group is enough for the MVP.

Extract mentions from a configurable list, including:

**Languages and ML:** Python, SQL, PyTorch, TensorFlow, scikit-learn,
XGBoost.

**ML systems / MLOps:** MLflow, Airflow, Kubeflow, Feast, model
monitoring, model serving, feature stores.

**Data:** Spark, Databricks, Snowflake, dbt, Kafka, BigQuery, Redshift.

**AI / LLM:** LLM, RAG, embeddings, vector databases, agents, agentic
AI, evaluation, LLM-as-a-judge, fine-tuning, LangChain, LlamaIndex.

**Cloud:** AWS, GCP, Azure, SageMaker, Bedrock.

Store the matches as a normalized list and keep the original
description.

### Salary

> **MVP decision (2026-12-07):** the published salary is kept as is, and
> `salary_min_monthly` / `salary_max_monthly` give it per month in the
> same currency (yearly ÷ 12, hourly × 2080/12…). The dashboard's minimum
> salary filter uses the monthly minimum, is off by default, and when
> set hides jobs without a salary. One-time amounts and salaries without
> a currency are marked `salary_unparsed`. No currency conversion.

When compensation is present:

-   Extract minimum, maximum and currency.
-   Keep the original text.
-   Identify the period (hour, month, year) if given.
-   Do not convert to COP/USD without recording the exchange rate and
    date used.
-   Do not treat base salary, bonus and equity as equivalent.
-   If the currency or period is ambiguous, mark it as
    `salary_unparsed`.

The user's salary target is roughly USD 6,000–8,000 per month or more.
It is a preference filter, not a reason to automatically drop jobs that
do not publish a salary.

### Company / hiring type

> **MVP decision (2026-12-07):** postponed; see
> `docs/future-improvements.md`.

Allow manual or signal-based classification:

-   Product company
-   SaaS
-   Fintech
-   AI company
-   Startup
-   Consulting
-   Staffing / recruiting
-   Unknown

Do not infer that a company hires directly just because it uses Ashby.
The ATS is a hiring tool, not a guarantee of the contract type.

## 7. Relevance score

> **MVP decision (2026-11-27):** no relevance score in the MVP. Results
> are filtered by tags and sorted by publish date. This section is kept
> as reference for a later version.

Compute a 0–100 score as a sorting aid, not as absolute truth.

| Criterion | Points |
|---|---:|
| Colombia explicitly allowed | 30 |
| Compatible seniority | 15 |
| ML / AI / Data Science role | 20 |
| Compensation within target | 15 |
| Direct hire / product company | 10 |
| Technologies relevant to the profile | 10 |
| **Total** | **100** |

Rules:

-   Do not give confirmed-eligibility points to `Americas` without
    explicit countries.
-   An `AMERICAS_UNVERIFIED` job can get relevance points, but must be
    clearly shown as pending confirmation.
-   Do not penalize heavily a job that does not publish a salary.
-   Show the score breakdown and reasons.
-   Make the weights configurable in `config/settings.yaml`.

## 8. Streamlit dashboard

> **MVP decision (2026-12-07):** the dashboard **only explores** stored
> data and records reviews; it makes no network calls. Collection runs
> from the terminal (`just discover`, `just search`, `just retry`,
> `just retag`), and the dashboard has a "Reload data" button. The
> minimum-salary filter applies to USD salaries only. Job details open
> in a panel below the results table. No company-type filter yet.

A clear, fast interface focused on exploring opportunities.

### Main page

Show metrics:

-   Total companies discovered.
-   Boards fetched successfully.
-   Jobs fetched.
-   Relevant jobs.
-   Jobs tagged Colombia.
-   Jobs tagged Americas.
-   New jobs since the previous search.

Buttons:

-   **Discover / Update companies**: update the company directory.
-   **Search for jobs**: query the boards and process the jobs.
-   **Explore saved jobs**: browse stored results without external
    calls.

Show progress during the search, the number processed and errors. The
search can take a while; allow safe cancellation if feasible and keep
partial results.

### Filters

-   Location tags.
-   Title / job family.
-   Seniority.
-   Company.
-   Company type.
-   Technologies.
-   Minimum/maximum salary.
-   Publish date.
-   New jobs only.
-   Unreviewed jobs only.

### Results table

Suggested columns:

-   Job title
-   Company
-   Location raw
-   Location tags
-   Seniority
-   Salary
-   Published date
-   Technologies
-   Job URL / Apply URL

Each result must allow:

-   Opening the description or the original URL.
-   Marking as Saved.
-   Marking as Applied.
-   Marking as Not relevant.
-   Adding personal notes.
-   Marking eligibility as manually verified and recording the
    verification source/date.

Do not hide jobs with uncertain eligibility: they must be filterable
and reviewable.

### Views

1.  Dashboard
2.  Search results
3.  Saved jobs
4.  Companies
5.  Search history / run details

## 9. Persistence and deduplication

Use SQLite for the MVP.

Suggested tables:

### `companies`

-   `id`
-   `name`
-   `ashby_slug` (unique)
-   `careers_url`
-   `source`
-   `first_seen_at`
-   `last_seen_at`
-   `last_checked_at`
-   `active`

### `jobs`

-   `id`
-   `company_id`
-   `ashby_job_id` (if available)
-   `title`
-   `location_raw`
-   `secondary_locations_json`
-   `workplace_type_raw`
-   `is_remote`
-   `description_plain`
-   `published_at`
-   `job_url`
-   `apply_url`
-   `salary_raw`
-   `salary_min`
-   `salary_max`
-   `salary_currency`
-   `salary_period`
-   `job_family`
-   `seniority`
-   `technologies_json`
-   `location_tags_json`
-   `first_seen_at`
-   `last_seen_at`
-   `last_fetched_at`
-   `is_open`

Create a stable unique key to avoid duplicates. Prefer the Ashby job ID;
if it does not exist, use a stable combination of company slug + job
URL/title. Do not duplicate a job on each run.

### `job_reviews`

-   `job_id`
-   `status` (`SAVED`, `APPLIED`, `REJECTED`, `NOT_RELEVANT`, `REVIEW`)
-   `notes`
-   `manual_country_confirmation`
-   `manual_verification_source`
-   `updated_at`

### `search_runs`

-   `id`
-   `started_at`
-   `finished_at`
-   `companies_attempted`
-   `companies_succeeded`
-   `jobs_fetched`
-   `new_jobs`
-   `errors_count`
-   `status`

Keep a history of manual runs.

## 10. Suggested repository structure

``` text
job-radar/
├── README.md
├── pyproject.toml
├── uv.lock
├── .python-version
├── .gitignore
├── config/
│   ├── settings.yaml
│   ├── job_titles.yaml
│   ├── location_keywords.yaml
│   └── technology_keywords.yaml
├── data/
│   └── .gitkeep
├── src/
│   └── job_radar/
│       ├── __init__.py
│       ├── config.py
│       ├── models.py
│       ├── discovery/
│       │   ├── __init__.py
│       │   └── deriverge.py
│       ├── collectors/
│       │   ├── __init__.py
│       │   └── ashby.py
│       ├── classifiers/
│       │   ├── __init__.py
│       │   ├── location.py
│       │   ├── job_title.py
│       │   ├── seniority.py
│       │   └── technologies.py
│       ├── storage/
│       │   ├── __init__.py
│       │   └── database.py
│       └── pipeline.py
├── dashboard/
│   ├── app.py
│   └── pages/
└── tests/
```

The structure can be adjusted if Claude Code finds a simpler solution,
but keep discovery, collection, classification, storage and UI
separate.

## 11. Technology stack

Keep the MVP local and free of unnecessary infrastructure:

| Component | Technology |
|---|---|
| Language | Python |
| HTTP client | `httpx` |
| Validation / schemas | Pydantic |
| Processing | Pandas (only where it adds value) |
| Configuration | YAML |
| Database | SQLite |
| Dashboard | Streamlit |
| Testing | Pytest |
| Logging | Python standard `logging` |

Do not include at first:

-   Airflow
-   Cron
-   APScheduler
-   Celery / workers
-   AWS / cloud deployment
-   PostgreSQL
-   MLflow
-   Paid LLM APIs
-   Scraping each posting's HTML if the Ashby API is enough

### 11.1 Implementation rules (decided 2026-11-27)

| Topic | Decision |
|---|---|
| Python | 3.13 (pinned in `.python-version`) |
| Package / env manager | `uv`; local virtual env in `.venv/`; deps in `pyproject.toml` + `uv.lock` (no `requirements.txt`) |
| Install | `uv sync` |
| Run app | `uv run streamlit run dashboard/app.py` |
| Lint + format | `ruff` (`uv run ruff check`, `uv run ruff format`), line length 100 |
| Type checking | `mypy --strict` on `src/` (`uv run mypy`); full type hints everywhere |
| Tests | `pytest` (`uv run pytest`); unit tests for the keyword filters |
| Database | Standard-library `sqlite3`, hand-written SQL in a single storage module; no ORM |
| Models | Pydantic for API responses and rows |
| HTTP | `httpx`, bounded concurrency (default 4), timeouts and limited retries with backoff |
| Language | English for code, comments, UI, README and docs |
| Version control | git, `main` branch; `data/` and SQLite files are git-ignored |
| Classification | Simple keyword filters from YAML (location, job family, seniority, technologies); no LLM, no precedence engine, no score in the MVP |
| Company list | `https://deriverge.com/tools/data/ats/ashby.json` (CC BY 4.0), with CSV import as fallback |

## 12. Non-functional requirements

-   Manual execution only.
-   No background tasks or periodic calls.
-   Respect rate limits and avoid aggressive requests.
-   Configure timeouts and limited retries with backoff.
-   Process companies in batches and show progress.
-   Do not stop the whole run because of one invalid board.
-   Log errors per company and allow retrying.
-   Save partial results if the search is interrupted.
-   Do not overwrite a job's notes or manual status when updating data.
-   Do not submit applications automatically.
-   Do not send messages to recruiters automatically.
-   Do not store credentials or unnecessary personal data.
-   Keep original URLs and sources so every result can be audited.

## 13. Testing: required geographic cases

Create unit tests that make sure, at a minimum, that these location
texts get the expected tags:

| Location text | Expected tags (at least) |
|---|---|
| `Remote, Americas` | Americas, Remote |
| `Americas (US time zones)` | Americas, US time zones |
| `Remote - LATAM` | LATAM, Remote |
| `Remote - Colombia` | Colombia, Remote |
| `Remote - Worldwide` | Worldwide, Remote |
| `Remote - United States` | United States, Remote |
| `Remote - US and Canada` | United States, Canada, Remote |
| `Remote - Americas: Brazil, Mexico, Colombia` | Americas, Brazil, Mexico, Colombia, Remote |
| `Remote (must overlap 4 hours with EST)` | US time zones, Remote |
| `Remote` with no further detail | Remote |

If the posting includes both a region and a time zone, store both. Do
not force all the information into a single label.

## 14. Phased implementation strategy

### Phase 1 — Extraction MVP

1.  Create the Python project and virtual environment.
2.  Implement the HTTP client for Ashby.
3.  Test with 5–10 known companies.
4.  Validate the real response schema.
5.  Implement import/discovery of the Deriverge directory.
6.  Query companies in batches.
7.  Persist companies and jobs in SQLite.

**Acceptance criterion:** fetch and save real jobs from a set of
companies, with original links and without duplicates.

### Phase 2 — Filters / tagging

1.  Implement location tags.
2.  Implement title, job family and seniority.
3.  Extract technologies.
4.  Store salary fields when available.
5.  Add unit tests.

**Acceptance criterion:** tag the geographic cases in section 13
correctly and show which keyword produced each tag.

### Phase 3 — Dashboard

1.  Build the Streamlit interface.
2.  Implement the manual buttons.
3.  Show progress and errors.
4.  Add filters and the table.
5.  Implement Saved / Applied / Not relevant and notes.
6.  Build the companies and runs views.

**Acceptance criterion:** the user can run a search, explore results,
filter and open postings from the browser.

### Phase 4 — Scale and quality

1.  Expand to all available boards.
2.  Measure success rate per company.
3.  Improve error handling and retries.
4.  Detect new and closed jobs.
5.  Improve compensation extraction.
6.  Optimize queries and performance.

**Acceptance criterion:** a full run does not crash on isolated errors
and produces a coverage and quality summary.

## 15. Example companies and jobs for testing

Use these as test seeds, not as a guarantee that the jobs are still
open:

-   Monte Carlo — Applied AI Engineer, Remote Americas:
    https://jobs.ashbyhq.com/montecarlodata/bee6315c-3bc5-49b8-a6c0-1c36b3b59de6
-   RevenueCat — Senior Data Scientist, Product:
    https://jobs.ashbyhq.com/revenuecat/22cccdd0-817d-460f-9f9d-a3d0ab3e6e2b
-   Nous Research — Machine Learning Engineer, Evals:
    https://jobs.ashbyhq.com/nousresearch/1e647dc1-e69c-4764-8a02-7244b8faee0b
-   Nous Research — Data Engineer:
    https://jobs.ashbyhq.com/nousresearch/170e061a-5df1-420c-84df-c2d20ef93dbd

Other companies mentioned during the research that are useful for
testing boards:

-   Shopify
-   RevenueCat
-   Monte Carlo
-   Nous Research
-   Alpaca
-   Mimica
-   Tilt Finance

Always check current availability and geographic conditions on the
official page before applying.

## 16. Instructions for Claude Code

Build the project incrementally. Before writing a lot of code:

1.  Inspect the sources and confirm how the Deriverge directory is
    obtained.
2.  Check the current Ashby Public Job Posting API documentation.
3.  Run a real test with 2–3 known boards.
4.  Show examples of the JSON received and define the Pydantic models.
5.  Propose a short implementation plan and start with Phase 1.

Implementation principles:

-   Modular, typed and testable code.
-   Small functions with clear responsibilities.
-   Configuration outside the code.
-   Tests for the tagging logic.
-   Useful logging to diagnose failures.
-   Do not invent API fields: inspect real responses.
-   Do not assume Deriverge offers a stable API: inspect the page and
    respect its terms of use.
-   Do not run searches over thousands of companies without first
    testing a small sample.
-   Do not add dependencies or services that are not needed for the
    MVP.

### Expected commands when finished

Install:

``` bash
uv sync
```

Run the application:

``` bash
uv run streamlit run dashboard/app.py
```

The application must open locally in the browser. All collection must
happen only when the user presses the corresponding button.

------------------------------------------------------------------------

## 17. Definition of success

The MVP will be useful if it makes it possible to:

-   Discover a broad set of companies that use Ashby.
-   Fetch jobs directly from their public boards.
-   Find `Americas`, `LATAM`, `Worldwide` and `US time zones` jobs.
-   Tell jobs that name Colombia apart from those that need
    verification.
-   Identify Senior ML, AI and Data Science roles.
-   Extract technologies and compensation when published.
-   Save and compare results across manual runs.
-   Apply directly on each company's official site.

**Guiding principle:** find companies and direct-hire opportunities
open to professionals based in Colombia, without limiting the search to
LinkedIn and without confusing "remote" with "remote from anywhere".
