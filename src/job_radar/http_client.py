"""HTTP helpers: a shared client and GET-JSON with limited retries and backoff."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

import httpx

from job_radar.config import HttpSettings

log = logging.getLogger(__name__)

RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER_SECONDS = 60.0


class FetchError(Exception):
    """A request that failed after all retries."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def make_client(settings: HttpSettings) -> httpx.Client:
    return httpx.Client(
        timeout=settings.timeout_seconds,
        headers={"User-Agent": settings.user_agent, "Accept": "application/json"},
        follow_redirects=True,
        limits=httpx.Limits(max_connections=max(settings.concurrency, 1) * 2),
    )


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return min(float(value), MAX_RETRY_AFTER_SECONDS)
    except ValueError:
        return None


def get_json(
    client: httpx.Client,
    url: str,
    *,
    max_retries: int,
    backoff_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """GET a URL and decode JSON. Retries timeouts, network errors, 429 and 5xx."""
    attempt = 0
    while True:
        wait = backoff_seconds * (2**attempt)
        try:
            response = client.get(url)
        except httpx.TransportError as exc:
            if attempt >= max_retries:
                raise FetchError(f"{type(exc).__name__}: {exc}") from exc
            log.debug("Retrying %s after %s", url, type(exc).__name__)
        else:
            if response.status_code == httpx.codes.OK:
                try:
                    return response.json()
                except ValueError as exc:
                    raise FetchError("Invalid JSON response", response.status_code) from exc
            if response.status_code not in RETRY_STATUS_CODES or attempt >= max_retries:
                raise FetchError(f"HTTP {response.status_code}", response.status_code)
            wait = _retry_after(response) or wait
            log.debug("Retrying %s after HTTP %s", url, response.status_code)
        sleep(wait)
        attempt += 1
