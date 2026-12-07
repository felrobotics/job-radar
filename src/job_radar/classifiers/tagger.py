"""Tag a job with location, job family, level and technology keywords, plus monthly salary."""

from __future__ import annotations

from pathlib import Path

from job_radar.classifiers.keywords import (
    KeywordMatcher,
    load_tag_file,
    load_technology_file,
)
from job_radar.classifiers.salary import monthly_salary
from job_radar.config import CONFIG_DIR
from job_radar.models import Job, JobTags

# Ashby's workplace type -> location tag. These tags are added even when the
# location text does not mention them (e.g. location "Colombia", type Remote).
WORKPLACE_TAGS = {"remote": "Remote", "hybrid": "Hybrid", "onsite": "On-site"}


class Tagger:
    def __init__(
        self,
        locations: KeywordMatcher,
        families: KeywordMatcher,
        levels: KeywordMatcher,
        technologies: KeywordMatcher,
        tech_groups: dict[str, str],
    ) -> None:
        self.locations = locations
        self.families = families
        self.levels = levels
        self.technologies = technologies
        self.tech_groups = tech_groups

    @classmethod
    def from_config(cls, config_dir: Path = CONFIG_DIR) -> Tagger:
        tech_phrases, tech_groups = load_technology_file(config_dir / "technology_keywords.yaml")
        return cls(
            locations=KeywordMatcher(load_tag_file(config_dir / "location_keywords.yaml")),
            families=KeywordMatcher(load_tag_file(config_dir / "job_titles.yaml")),
            levels=KeywordMatcher(load_tag_file(config_dir / "seniority_keywords.yaml")),
            technologies=KeywordMatcher(tech_phrases),
            tech_groups=tech_groups,
        )

    def location_evidence(self, job: Job) -> dict[str, str]:
        text = " | ".join(t for t in [job.location_raw, *job.secondary_locations] if t)
        found = self.locations.match(text)
        workplace = (job.workplace_type_raw or "").strip()
        tag = WORKPLACE_TAGS.get(workplace.lower().replace("-", "").replace(" ", ""))
        if tag is None and not workplace and job.is_remote:
            tag, workplace = "Remote", "isRemote"
        if tag is not None and tag not in found:
            found[tag] = f"workplace type: {workplace}"
        return found

    def tag(self, job: Job) -> JobTags:
        locations = self.location_evidence(job)
        families = self.families.match(job.title)
        levels = self.levels.match(job.title)
        techs = self.technologies.match(f"{job.title}\n{job.description_plain or ''}")
        groups = list(dict.fromkeys(self.tech_groups[t] for t in techs))
        salary_min, salary_max, unparsed = monthly_salary(job)
        return JobTags(
            location_tags=list(locations),
            job_families=list(families),
            levels=list(levels),
            technologies=list(techs),
            tech_groups=groups,
            evidence={
                "location": locations,
                "job_family": families,
                "level": levels,
                "technology": techs,
            },
            salary_min_monthly=salary_min,
            salary_max_monthly=salary_max,
            salary_unparsed=unparsed,
        )
