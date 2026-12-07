"""Data models: raw Ashby API responses and the normalized records we store."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# --- Raw Ashby public job posting API -------------------------------------
# Every field is optional except the ones we cannot work without, so that a
# board with a slightly different schema still loads.


class _AshbyModel(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class AshbyPostalAddress(_AshbyModel):
    address_country: str | None = Field(None, alias="addressCountry")
    address_region: str | None = Field(None, alias="addressRegion")
    address_locality: str | None = Field(None, alias="addressLocality")


class AshbyAddress(_AshbyModel):
    postal_address: AshbyPostalAddress | None = Field(None, alias="postalAddress")


class AshbySecondaryLocation(_AshbyModel):
    location: str | None = None
    address: AshbyAddress | None = None


class AshbyCompensationComponent(_AshbyModel):
    compensation_type: str | None = Field(None, alias="compensationType")
    interval: str | None = None
    currency_code: str | None = Field(None, alias="currencyCode")
    min_value: float | None = Field(None, alias="minValue")
    max_value: float | None = Field(None, alias="maxValue")


class AshbyCompensation(_AshbyModel):
    compensation_tier_summary: str | None = Field(None, alias="compensationTierSummary")
    salary_summary: str | None = Field(None, alias="scrapeableCompensationSalarySummary")
    summary_components: list[AshbyCompensationComponent] = Field(
        default_factory=list, alias="summaryComponents"
    )


class AshbyJob(_AshbyModel):
    id: str
    title: str
    job_url: str = Field(alias="jobUrl")
    department: str | None = None
    team: str | None = None
    employment_type: str | None = Field(None, alias="employmentType")
    location: str | None = None
    secondary_locations: list[AshbySecondaryLocation] = Field(
        default_factory=list, alias="secondaryLocations"
    )
    published_at: datetime | None = Field(None, alias="publishedAt")
    is_listed: bool | None = Field(None, alias="isListed")
    is_remote: bool | None = Field(None, alias="isRemote")
    workplace_type: str | None = Field(None, alias="workplaceType")
    address: AshbyAddress | None = None
    apply_url: str | None = Field(None, alias="applyUrl")
    description_plain: str | None = Field(None, alias="descriptionPlain")
    compensation: AshbyCompensation | None = None


# --- Normalized records -----------------------------------------------------


class Company(BaseModel):
    name: str
    ashby_slug: str
    careers_url: str
    source: str
    country: str | None = None
    website: str | None = None
    open_jobs_reported: int | None = None


class Job(BaseModel):
    ashby_job_id: str
    title: str
    job_url: str
    apply_url: str | None = None
    department: str | None = None
    team: str | None = None
    employment_type: str | None = None
    location_raw: str | None = None
    secondary_locations: list[str] = Field(default_factory=list)
    address_country: str | None = None
    workplace_type_raw: str | None = None
    is_remote: bool | None = None
    description_plain: str | None = None
    published_at: datetime | None = None
    salary_raw: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None


class JobTags(BaseModel):
    """Keyword tags computed from a job (see config/*_keywords.yaml and job_titles.yaml)."""

    location_tags: list[str] = Field(default_factory=list)
    job_families: list[str] = Field(default_factory=list)
    levels: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    tech_groups: list[str] = Field(default_factory=list)
    # category -> tag -> what produced it (the matched text, or "workplace type: Remote")
    evidence: dict[str, dict[str, str]] = Field(default_factory=dict)
    salary_min_monthly: float | None = None
    salary_max_monthly: float | None = None
    salary_unparsed: bool = False

    @property
    def is_data_job(self) -> bool:
        return bool(self.job_families)
