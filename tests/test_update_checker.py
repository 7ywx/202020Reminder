from __future__ import annotations

import io
import json
from urllib.error import HTTPError, URLError

from twenty_twenty_twenty_reminder.update_checker import (
    UpdateFailure,
    UpdateStatus,
    check_latest_release,
    parse_release_version,
)


class _FakeResponse(io.BytesIO):
    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


def _response(tag: object = "v0.6.0", url: object = "https://github.com/7ywx/202020Reminder/releases/v0.6.0"):
    payload = json.dumps({"tag_name": tag, "html_url": url}).encode("utf-8")
    return lambda *_args, **_kwargs: _FakeResponse(payload)


def test_version_parser_accepts_release_and_application_formats() -> None:
    assert parse_release_version("v1.2.3") == (1, 2, 3)
    assert parse_release_version("1.2.3") == (1, 2, 3)


def test_update_checker_distinguishes_new_current_and_development_versions() -> None:
    available = check_latest_release("0.5.0", opener=_response("v0.6.0"))
    current = check_latest_release("0.6.0", opener=_response("0.6.0"))
    development = check_latest_release("0.7.0", opener=_response("v0.6.0"))

    assert available.status is UpdateStatus.UPDATE_AVAILABLE
    assert available.latest_version == "0.6.0"
    assert available.release_url == "https://github.com/7ywx/202020Reminder/releases/v0.6.0"
    assert current.status is UpdateStatus.UP_TO_DATE
    assert development.status is UpdateStatus.DEVELOPMENT


def test_update_checker_maps_network_and_http_failures() -> None:
    def offline(*_args, **_kwargs):
        raise URLError("offline")

    def rate_limited(*_args, **_kwargs):
        raise HTTPError("https://api.github.com", 403, "rate limit", {}, None)

    def missing(*_args, **_kwargs):
        raise HTTPError("https://api.github.com", 404, "not found", {}, None)

    def timed_out(*_args, **_kwargs):
        raise TimeoutError("timed out")

    assert check_latest_release("0.5.0", opener=offline).failure is UpdateFailure.NETWORK
    assert check_latest_release("0.5.0", opener=rate_limited).failure is UpdateFailure.RATE_LIMIT
    assert check_latest_release("0.5.0", opener=missing).failure is UpdateFailure.NOT_FOUND
    assert check_latest_release("0.5.0", opener=timed_out).failure is UpdateFailure.NETWORK


def test_update_checker_rejects_malformed_json_and_versions() -> None:
    malformed = check_latest_release("0.5.0", opener=lambda *_args, **_kwargs: _FakeResponse(b"not-json"))
    invalid_tag = check_latest_release("0.5.0", opener=_response("latest"))
    invalid_url = check_latest_release("0.5.0", opener=_response("v0.6.0", "javascript:alert(1)"))

    assert malformed.failure is UpdateFailure.INVALID_RESPONSE
    assert invalid_tag.failure is UpdateFailure.INVALID_RESPONSE
    assert invalid_url.failure is UpdateFailure.INVALID_RESPONSE


def test_update_checker_sends_required_headers_and_timeout() -> None:
    captured: dict[str, object] = {}

    def opener(request, *, timeout):
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        return _FakeResponse(
            json.dumps(
                {
                    "tag_name": "v0.5.0",
                    "html_url": "https://github.com/7ywx/202020Reminder/releases/v0.5.0",
                }
            ).encode("utf-8")
        )

    result = check_latest_release("0.5.0", opener=opener)

    assert result.status is UpdateStatus.UP_TO_DATE
    assert captured["timeout"] == 10
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers["Accept"] == "application/vnd.github+json"
    assert headers["X-github-api-version"] == "2026-03-10"
    assert headers["User-agent"] == "202020Reminder/0.5.0"
