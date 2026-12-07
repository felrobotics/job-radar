import httpx
import pytest

from job_radar.http_client import FetchError, get_json


def _client(responses: list[httpx.Response | Exception]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_retries_5xx_and_timeouts_then_succeeds() -> None:
    sleeps: list[float] = []
    client = _client(
        [
            httpx.Response(503),
            httpx.ReadTimeout("slow"),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    data = get_json(client, "https://x", max_retries=3, backoff_seconds=1, sleep=sleeps.append)
    assert data == {"ok": True}
    assert sleeps == [1, 2]


def test_respects_retry_after_on_429() -> None:
    sleeps: list[float] = []
    client = _client(
        [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=[])]
    )
    get_json(client, "https://x", max_retries=1, backoff_seconds=1, sleep=sleeps.append)
    assert sleeps == [7]


def test_404_is_not_retried() -> None:
    client = _client([httpx.Response(404)])
    with pytest.raises(FetchError) as info:
        get_json(client, "https://x", max_retries=3, backoff_seconds=0, sleep=lambda s: None)
    assert info.value.status_code == 404


def test_gives_up_after_max_retries() -> None:
    client = _client([httpx.Response(500), httpx.Response(500)])
    with pytest.raises(FetchError, match="HTTP 500"):
        get_json(client, "https://x", max_retries=1, backoff_seconds=0, sleep=lambda s: None)


def test_invalid_json_is_an_error() -> None:
    client = _client([httpx.Response(200, text="<html>")])
    with pytest.raises(FetchError, match="Invalid JSON"):
        get_json(client, "https://x", max_retries=0, backoff_seconds=0)
