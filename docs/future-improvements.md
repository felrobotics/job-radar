# Future improvements

Ideas deliberately left out of the MVP, to consider later. Each entry says what it
is, why it was postponed, and a starting point.

## Company type / hiring type

Classify companies as Product company, SaaS, Fintech, AI company, Startup,
Consulting, Staffing / recruiting or Unknown (spec section 6), and filter jobs by it,
mainly to hide consultancies and staffing firms.

- **Why later:** no source gives this today, so every company would be "Unknown".
  Using Ashby does not prove a company hires directly.
- **Starting point:** the `companies.company_type` column already exists (default
  `Unknown`). Add an editable field on the dashboard's Companies page to set it by
  hand, then a "Company type" filter on the Jobs page. Later, keyword signals
  (e.g. "staffing", "consulting", "nearshore" in company names or descriptions)
  could suggest a type for review.

## Search buttons in the dashboard

Run Update companies / Search / Retry failed / Re-tag from the dashboard, with a
progress bar and a Stop button (spec section 8).

- **Why later:** decided 2026-12-07 to run collection from the terminal
  (`just discover`, `just search`, `just retry`, `just retag`); the dashboard only
  explores stored data.
- **Starting point:** `pipeline.search_jobs` already accepts `on_progress` and
  `should_stop` callbacks, made for this.

## Family exclusion words

A short list of words per job family that exclude a title, to remove false
positives such as "Developer Product Marketing Manager, Agentic" or
"Project Manager, Applied AI" from the data jobs.

- **Starting point:** an optional `exclude:` list in `config/job_titles.yaml`,
  applied after matching; then `just retag`.

## Salary in other currencies

The minimum-salary filter only applies to USD salaries.

- **Starting point:** convert with an exchange rate whose value and date are
  recorded with the result (the spec forbids converting without them).

## Later versions (from the spec)

- Eligibility states and a relevance score (spec sections 5.1 and 7).
- Greenhouse and Lever collectors (spec section 3.3); the collector interface in
  `collectors/base.py` is ready for them.
