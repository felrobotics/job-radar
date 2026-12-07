# Remote Americas Job Radar

Local tool that finds remote ML, AI and Data Science jobs on public Ashby
job boards, with a focus on roles open to Latin America / Colombia.
Everything runs on demand from your machine; nothing runs in the background.

Spec: [docs/spec_remote_americas_job_radar.md](docs/spec_remote_americas_job_radar.md)

## Setup

Requires [uv](https://docs.astral.sh/uv/). Python 3.13 is pinned in `.python-version`.

```bash
uv sync            # creates .venv and installs everything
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
job-radar status                       # counts and the latest 10 runs
```

Press Ctrl+C to stop a search; everything fetched so far stays saved.
Boards not listed in the directory can be fetched with `--company <slug>`;
they are added as manual companies.

Data is stored in `data/job_radar.db` (SQLite, git-ignored). Settings are in
`config/settings.yaml`.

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
