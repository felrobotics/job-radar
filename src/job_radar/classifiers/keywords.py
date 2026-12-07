"""A plain keyword matcher: tag -> phrases, case-insensitive, whole words only."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

# Spaces and hyphens inside a phrase match any mix of spaces/hyphens, or none
# ("time zones" ~ "time-zones" ~ "timezones").
_SEPARATOR = re.compile(r"[\s\-]+")
_FLEX_SEPARATOR = r"[\s\-]*"


class KeywordFileError(ValueError):
    """A keyword YAML file does not have the expected shape."""


def phrase_pattern(phrase: str) -> str:
    """Regex for a phrase: whole words, flexible separators, optional plural 's'."""
    parts = [re.escape(p) for p in _SEPARATOR.split(phrase.strip()) if p]
    return r"(?<![A-Za-z0-9])" + _FLEX_SEPARATOR.join(parts) + r"s?(?![A-Za-z0-9])"


class KeywordMatcher:
    """Finds every tag whose phrases appear in a text, with the text that matched."""

    def __init__(self, phrases_by_tag: Mapping[str, Sequence[str]]) -> None:
        # Per tag: the lowercase first word of each phrase (a cheap substring
        # pre-check) and one regex for all its phrases.
        self._patterns: list[tuple[str, frozenset[str], re.Pattern[str]]] = []
        for tag, phrases in phrases_by_tag.items():
            if not phrases:
                continue
            anchors = frozenset(_SEPARATOR.split(p.strip())[0].lower() for p in phrases)
            alternatives = "|".join(phrase_pattern(p) for p in phrases)
            self._patterns.append((tag, anchors, re.compile(alternatives, re.IGNORECASE)))

    @property
    def tags(self) -> list[str]:
        return [tag for tag, _, _ in self._patterns]

    def match(self, text: str | None) -> dict[str, str]:
        """Return {tag: matched text} for every tag found, in config order."""
        if not text:
            return {}
        lower = text.lower()
        found: dict[str, str] = {}
        for tag, anchors, pattern in self._patterns:
            if not any(a in lower for a in anchors):
                continue
            hit = pattern.search(text)
            if hit:
                found[tag] = hit.group(0)
        return found


def _phrase_list(value: Any, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(p, str) for p in value):
        raise KeywordFileError(f"{where}: expected a list of phrases")
    return value


def load_tag_file(path: Path) -> dict[str, list[str]]:
    """Read a YAML file of the form `tag: [phrase, ...]`."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise KeywordFileError(f"{path.name}: expected a mapping of tag -> phrases")
    return {str(tag): _phrase_list(phrases, f"{path.name}: {tag}") for tag, phrases in data.items()}


def load_technology_file(path: Path) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Read `group: [name | {name: [extra phrases]}]`.

    Returns (phrases by technology name, group by technology name).
    """
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise KeywordFileError(f"{path.name}: expected a mapping of group -> technologies")
    phrases: dict[str, list[str]] = {}
    groups: dict[str, str] = {}
    for group, items in data.items():
        if not isinstance(items, list):
            raise KeywordFileError(f"{path.name}: {group}: expected a list")
        for item in items:
            if isinstance(item, str):
                name, extra = item, []
            elif isinstance(item, dict) and len(item) == 1:
                name, value = next(iter(item.items()))
                extra = _phrase_list(value, f"{path.name}: {group}: {name}")
            else:
                raise KeywordFileError(f"{path.name}: {group}: bad item {item!r}")
            phrases[str(name)] = [str(name), *extra]
            groups[str(name)] = str(group)
    return phrases, groups
