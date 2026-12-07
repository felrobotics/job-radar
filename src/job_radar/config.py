"""Load settings from config/settings.yaml."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"
# Overrides `database_path` (used by tests).
DATABASE_ENV_VAR = "JOB_RADAR_DATABASE"


class DirectorySettings(BaseModel):
    url: str = "https://deriverge.com/tools/data/ats/ashby.json"
    source_name: str = "deriverge"


class AshbySettings(BaseModel):
    board_url: str = "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"
    skip_companies_without_jobs: bool = True


class HttpSettings(BaseModel):
    timeout_seconds: float = 20.0
    max_retries: int = 3
    backoff_seconds: float = 1.0
    concurrency: int = 4
    user_agent: str = "job-radar/0.1 (personal job search tool)"


class Settings(BaseModel):
    database_path: Path = Path("data/job_radar.db")
    directory: DirectorySettings = DirectorySettings()
    ashby: AshbySettings = AshbySettings()
    http: HttpSettings = HttpSettings()

    def resolved_database_path(self) -> Path:
        override = os.environ.get(DATABASE_ENV_VAR)
        path = Path(override) if override else self.database_path
        return path if path.is_absolute() else PROJECT_ROOT / path


def load_settings(path: Path | None = None) -> Settings:
    """Read settings YAML; missing keys fall back to defaults."""
    path = path or CONFIG_DIR / "settings.yaml"
    if not path.exists():
        return Settings()
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return Settings.model_validate(data)
