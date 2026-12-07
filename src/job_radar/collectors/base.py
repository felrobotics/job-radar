"""Collector interface, so Greenhouse or Lever can be added later."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from job_radar.models import Job


@dataclass(frozen=True)
class BoardResult:
    """Outcome of fetching one company's job board."""

    slug: str
    jobs: list[Job] = field(default_factory=list)
    error: str | None = None
    status_code: int | None = None
    invalid_jobs: int = 0

    @property
    def ok(self) -> bool:
        return self.error is None


class JobCollector(Protocol):
    source: str

    def fetch_board(self, slug: str) -> BoardResult: ...
