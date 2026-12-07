"""Monthly salary from Ashby's structured salary (amount per period, same currency)."""

from __future__ import annotations

from job_radar.models import Job

# Based on a 40-hour week, 52 weeks a year.
MONTHLY_FACTOR = {
    "hour": 2080 / 12,
    "day": 260 / 12,
    "week": 52 / 12,
    "month": 1.0,
    "year": 1 / 12,
}


def monthly_salary(job: Job) -> tuple[float | None, float | None, bool]:
    """Return (min per month, max per month, unparsed).

    No currency conversion: the result stays in `job.salary_currency`.
    `unparsed` is True when a salary was published but its amount, currency or
    period cannot be read (e.g. one-time amounts like "$75 once").
    A job without any salary is not "unparsed": it just has no salary.
    """
    has_salary = (
        job.salary_raw is not None or job.salary_min is not None or job.salary_max is not None
    )
    if not has_salary:
        return None, None, False
    factor = MONTHLY_FACTOR.get(job.salary_period or "")
    low = job.salary_min if job.salary_min is not None else job.salary_max
    high = job.salary_max if job.salary_max is not None else job.salary_min
    if factor is None or low is None or high is None or not job.salary_currency:
        return None, None, True
    return round(low * factor), round(high * factor), False
