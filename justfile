# Job Radar commands. Run `just` (with .venv activated) to list them.

# Show the available commands
default:
    @just --list

# Install or update dependencies
sync:
    uv sync

# Update the company list (pass --csv FILE to import a CSV instead)
discover *args:
    job-radar discover {{args}}

# Fetch job boards, e.g. `just search --limit 30` or `just search --company revenuecat`
search *args:
    job-radar search {{args}}

# Fetch only the boards that failed last time
retry:
    job-radar search --retry-failed

# Open the dashboard in the browser (explores stored data; no network calls)
dashboard:
    streamlit run dashboard/app.py

# Re-tag stored jobs after editing the keyword files in config/ (no network)
retag:
    job-radar retag

# Show counts and the latest 10 runs
status:
    job-radar status

# Run the tests (pass pytest options, e.g. `just test -k deriverge`)
test *args:
    pytest {{args}}

# Lint the code
lint:
    ruff check .

# Format the code
fmt:
    ruff format .

# Strict type checking
typecheck:
    mypy

# Lint, format check, type check and tests
check: lint typecheck test
    ruff format --check .

# Delete the local database (it is recreated on the next command)
[confirm("Delete data/job_radar.db and every stored job and note?")]
reset-db:
    rm -f data/job_radar.db data/job_radar.db-wal data/job_radar.db-shm
