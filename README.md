# Remote Americas Job Radar

Local tool that finds remote ML, AI and Data Science jobs on public Ashby
job boards, with a focus on roles open to Latin America / Colombia.
Everything runs on demand from your machine; nothing runs in the background.

Spec: [docs/spec_remote_americas_job_radar.md](docs/spec_remote_americas_job_radar.md)

The project was built in three phases, and you use it in the same order:

| Phase | What it does | Main command |
|---|---|---|
| 1. Collect | Download the list of companies that use Ashby, then fetch their public job boards into a local SQLite database | `job-radar discover`, `job-radar search` |
| 2. Tag | Tag every job with location, job family, level and technologies using plain keyword lists | runs during `search`; `job-radar retag` after editing keywords |
| 3. Explore | Streamlit dashboard to filter jobs and record your reviews | `streamlit run dashboard/app.py` |

## Quick start: from zero to dashboard

### Phase 0: install

You need `git` and [uv](https://docs.astral.sh/uv/). uv installs Python 3.13 by
itself (it is pinned in `.python-version`), so you do not need to install Python.

```bash
# Install uv (Linux / macOS) if you don't have it, then open a new terminal
curl -LsSf https://astral.sh/uv/install.sh | sh

git clone https://github.com/felrobotics/job-radar.git
cd job-radar
uv sync                      # creates .venv and installs everything (including `just`)
source .venv/bin/activate    # once per terminal; or prefix every command with `uv run`
```

No API keys, accounts or `.env` file are needed: every data source is public.

### Phase 1: collect companies and jobs

```bash
job-radar discover               # 1. download the list of companies using Ashby (Deriverge)
job-radar search --limit 30      # 2. test run: fetch only the 30 biggest boards
job-radar search                 # 3. fetch every board (takes a while; Ctrl+C keeps what was fetched)
job-radar search --retry-failed  # 4. retry only the boards that failed
job-radar status                 # 5. check counts and the latest runs
```

The database is created automatically at `data/job_radar.db` the first time.

### Phase 2: tags

Tagging happens automatically during `search`, so there is nothing extra to run
after Phase 1. If you edit a keyword file in `config/` (see [Tags](#tags)), re-tag
the stored jobs without downloading anything:

```bash
job-radar retag
```

### Phase 3: dashboard

```bash
streamlit run dashboard/app.py   # opens http://localhost:8501
```

Start on the **Jobs** page, click a row to read the job, and record a review
(status, notes, "open to Colombia" check). Your reviews show up in **My jobs**.

### Day to day

```bash
source .venv/bin/activate
just search        # refresh all boards (new jobs are marked "new in last search")
just retry         # if some boards failed
just dashboard     # review the new jobs
```

Run `just discover` now and then (e.g. weekly) to pick up new companies.

## Setup

Requires [uv](https://docs.astral.sh/uv/). Python 3.13 is pinned in `.python-version`.

```bash
uv sync            # creates .venv and installs everything
```

## What is not in Git

These stay on your machine only (see `.gitignore`):

| Path | What it is |
|---|---|
| `.venv/` | Virtual environment, recreated by `uv sync` |
| `data/job_radar.db` (+ `-wal`, `-shm`) | Your jobs, reviews and notes |
| `.env`, `.env.*` | Not used today; ignored in case you add one |
| `.streamlit/secrets.toml` | Not used today; ignored in case you add one |
| `.vscode/`, `.idea/`, caches, `__pycache__/` | Editor and tool files |

`.streamlit/config.toml` is committed: it only binds the dashboard to `localhost`
and turns off Streamlit usage statistics.

## Project layout

```text
config/       settings.yaml (database path, URLs, HTTP limits) and the keyword files
src/job_radar/
  cli.py          `job-radar` command (discover, search, retag, status)
  pipeline.py     discover / search / retag steps
  discovery/      company list from Deriverge or a CSV
  collectors/     Ashby job board client and parser
  classifiers/    keyword tagger and salary normalisation
  storage/        SQLite schema and queries
  explore.py      read-only queries used by the dashboard
dashboard/    Streamlit app (app.py + pages/)
tests/        pytest suite with a recorded Ashby board fixture
docs/         spec and future improvements
justfile      shortcuts (`just` lists them)
```

## Shortcuts with just

[`just`](https://just.systems) is installed as a dev dependency (`rust-just`), so it
comes with `uv sync`. Activate the virtual environment once per terminal, then run
`just` to list every command:

```bash
source .venv/bin/activate
just discover            # update the company list
just search --limit 30   # any `job-radar search` options work
just retry               # only boards that failed last time
just retag               # re-tag stored jobs after editing config/*.yaml
just dashboard           # open the dashboard in the browser
just status              # counts and the latest 10 runs
just check               # lint, format check, type check and tests
just reset-db            # delete the local database (asks first)
```

Without activating it, prefix commands with `uv run` (e.g. `uv run just status`).
After changing dependencies, run `just sync`.

## Usage (command line)

```bash
job-radar discover                     # update the company list (Deriverge)
job-radar discover --csv companies.csv # or import companies from a CSV
job-radar search --limit 30            # fetch the 30 biggest boards (test run)
job-radar search                       # fetch every board
job-radar search --company nousresearch revenuecat  # specific boards
job-radar search --retry-failed        # only boards that failed last time
job-radar retag                        # re-tag stored jobs (no network)
job-radar status                       # counts and the latest 10 runs
```

Add `-v` for debug logging, e.g. `job-radar -v search --limit 5`.

A CSV for `discover --csv` needs a header row with `company_name` and `ashby_slug`
(the slug in `jobs.ashbyhq.com/<slug>`); instead of the slug you can give a
`careers_url` like `https://jobs.ashbyhq.com/revenuecat`. Optional columns: `country`,
`website`, `open_jobs`. The CSV exported from the Deriverge page also works.

```csv
company_name,ashby_slug
RevenueCat,revenuecat
Nous Research,nousresearch
```

Press Ctrl+C to stop a search; everything fetched so far stays saved.
Boards not listed in the directory can be fetched with `--company <slug>`;
they are added as manual companies.

Data is stored in `data/job_radar.db` (SQLite, git-ignored). Settings are in
`config/settings.yaml`.

## Dashboard

```bash
just dashboard     # or: streamlit run dashboard/app.py
```

Opens at http://localhost:8501. The dashboard only **explores** what is stored and
records your reviews; it never downloads anything. Collect data in the terminal
(`just discover`, `just search`, `just retry`, `just retag`). A new search is picked
up automatically; after `just retag`, press **Reload data** in the sidebar.

| Page | What it shows |
|---|---|
| Home | Totals (companies, boards OK, open jobs, data jobs, Colombia / LATAM / Americas tags, new data jobs) and tag counts |
| Jobs | Filters in the sidebar and the results table, newest first. Click a row to open the job's details below: links, original location text, why it has each tag, salary, description and your review |
| My jobs | Jobs you reviewed, by status (Reviewing, Saved, Applied, Rejected, Not relevant), with your notes |
| Companies | Every board, its open and data job counts, and its last fetch result |
| Runs | Search history and the boards that failed in each run |

Filters on the Jobs page (defaults in brackets): data jobs only [on], title text, job
family, location tags (any of the chosen tags), level (including "No level in
title"), technology group, company, minimum monthly salary in USD [off; when set,
jobs without a USD salary are hidden], published date, new in last search, not
reviewed yet, hide Rejected and Not relevant [on], include closed jobs [off].

A review stores a status, notes, and whether you confirmed the job is open to
Colombia, with where and when you checked. New searches never change your reviews.

## Tags

Every job is tagged with plain keyword lists, so you can filter by them. Tags are
added during `search`. After editing a keyword file, run `just retag` to re-tag
every stored job in a few seconds, without downloading anything.

| Tags | Read from | Keyword file |
|---|---|---|
| Location (Americas, LATAM, Colombia, US time zones, Remote…) | location and secondary locations | `config/location_keywords.yaml` |
| Job family (ML / Applied Science, AI, Data Science, Data Engineering, Analytics / BI) | title | `config/job_titles.yaml` |
| Level (Intern/Junior, Senior, Staff/Principal, Lead, Manager/Director/Head) | title | `config/seniority_keywords.yaml` |
| Technologies and their groups (AI, MLOps, Data, Cloud…) | title and description | `config/technology_keywords.yaml` |

Matching rules:
- Case is ignored and only whole words match: `EST` does not match "West" or "Estonia".
- Spaces and hyphens are interchangeable ("time zone" = "time-zone" = "timezone"),
  and a phrase also matches its plural, so write phrases in singular.
- A job gets every tag that matches; tags never cancel each other. "Americas" does
  not mean "LATAM", and "US time zones" is a working-hours condition, not a country.
- Every tag records the text that produced it (column `tag_evidence_json`), and the
  original location text is always kept (`location_raw`), so each tag can be checked.

A job is a **data job** when its title matches at least one job family. All jobs are
stored; non-data jobs are only hidden by default.

A **level** is only tagged when the title says it. A title can have several
("Senior/Lead ML Engineer" is Senior and Lead), and a plain "Data Scientist" has none.

### The Remote tag (and Hybrid, On-site)

Ashby gives each job two separate pieces of information:

- the **location text**, written by the company: `"Colombia"`, `"Remote, Americas"`,
  `"San Francisco"`…
- the **workplace type**, picked from a fixed list: `Remote`, `Hybrid` or `OnSite`.

The location text often does not say "remote" even when the job is remote: a job
with location `"Colombia"` and workplace type `Remote` means "remote, from Colombia".
Reading only the text, it would be tagged Colombia but not Remote, and a Remote filter
would wrongly hide it. When this was checked, 3,808 jobs had workplace type Remote but
only 1,232 said "remote" in their location text.

So a job is tagged:

- **Remote** if the location text says remote (or "fully remote", "work from home"…)
  **or** the workplace type is `Remote`. If the workplace type is missing, Ashby's
  `isRemote` flag is used instead.
- **Hybrid** if the text says hybrid or the workplace type is `Hybrid`.
- **On-site** if the text says on-site/onsite/in office or the workplace type is `OnSite`.

The evidence says where each one came from: the matched text, or
`workplace type: Remote`. Remote only says where you work from; it says nothing about
which countries are eligible. Check the location tags and the original text for that.

### Salary

The original salary is kept as published (`salary_raw`, `salary_min`, `salary_max`,
`salary_currency`, `salary_period`). Two extra columns give it per month, in the
**same currency** (no currency conversion):

- `salary_min_monthly`, `salary_max_monthly`: yearly ÷ 12, monthly as is,
  weekly × 52/12, daily × 260/12, hourly × 2080/12 (40 hours a week).
- `salary_unparsed` = 1 when a salary was published but cannot be turned into a
  monthly amount (no currency, or a one-time amount like "$75 once").

Jobs without a salary have empty monthly columns. The dashboard's minimum salary
filter is off by default, so they show up until you set a minimum.

## Development

```bash
pytest        # tests
ruff check .  # lint
ruff format . # format
mypy          # strict type checking
just check    # all of the above
```

## Data sources

- Company list: [Deriverge — companies using Ashby](https://deriverge.com/tools/companies-using-ashby/)
  (`https://deriverge.com/tools/data/ats/ashby.json`, CC BY 4.0).
- Jobs: [Ashby public job posting API](https://developers.ashbyhq.com/docs/public-job-posting-api).

## License

[MIT](LICENSE).
