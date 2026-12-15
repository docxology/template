"""Bounded retry and polite-pool identity for keyless literature HTTP workers.

These controls drive the supervised worker directly, so they exercise the real
request loop and the real metadata receipts without needing a live session.
"""

from __future__ import annotations

import json
import socket
import threading
from pathlib import Path
from typing import Any

import pytest

from infrastructure.search.literature import live_transport
from infrastructure.search.literature.live_contract import LiteratureBlocked
from infrastructure.search.literature.live_providers import polite_pool_identity


def _worker(url: str, directory: Path, *, timeout_seconds: int = 60) -> int:
    return live_transport._http_worker(
        {"url": url, "allow_loopback": True, "timeout_seconds": timeout_seconds, "max_bytes": 4096},
        directory,
    )


def _metadata(directory: Path) -> dict[str, Any]:
    metadata: dict[str, Any] = json.loads((directory / "http.json").read_text())
    return metadata


class _ScriptedHTTP:
    """A real loopback transport that scripts exact HTTP response bytes per request."""

    def __init__(self, responses: list[bytes]) -> None:
        self._responses = list(responses)
        self._socket = socket.socket()
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen(len(self._responses))
        self._socket.settimeout(5)
        self.port = self._socket.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        for payload in self._responses:
            try:
                connection, _ = self._socket.accept()
            except OSError:
                return
            with connection:
                request = b""
                while b"\r\n\r\n" not in request:
                    chunk = connection.recv(65536)
                    if not chunk:
                        break
                    request += chunk
                connection.sendall(payload)
        self._socket.close()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self) -> None:
        self._socket.close()
        self._thread.join(timeout=5)


@pytest.fixture
def scripted_http():
    servers: list[_ScriptedHTTP] = []

    def start(responses: list[bytes]) -> _ScriptedHTTP:
        server = _ScriptedHTTP(responses)
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


def test_only_crossref_throttling_uses_the_longer_fallback() -> None:
    def delays(host: str, status: int) -> list[float]:
        return [live_transport._retry_delay(i, status=status, hostname=host) for i in range(2)]

    assert delays("api.crossref.org", 429) == [25.0, 50.0]
    assert delays("api.crossref.org.example", 429) == [2.0, 4.0]
    assert delays("api.crossref.org", 503) == [2.0, 4.0]
    assert [live_transport._retry_delay(i) for i in range(2)] == [2.0, 4.0]
    for value in ("0", "61"):
        instruction = {"status": "observed", "format": "number", "value": value}
        assert live_transport._retry_delay(0, instruction, status=429, hostname="api.crossref.org") == float(value)


@pytest.mark.parametrize("retry_after", ["61", "Thu, 01 Jan 2099 00:00:00 GMT"])
def test_provider_delay_outside_budget_blocks_before_another_request(tmp_path, httpserver, retry_after) -> None:
    httpserver.expect_request("/later").respond_with_data("slow down", status=429, headers={"Retry-After": retry_after})
    directory = tmp_path / "later"
    directory.mkdir()
    with pytest.raises(LiteratureBlocked, match="retry budget exhausted"):
        _worker(httpserver.url_for("/later"), directory, timeout_seconds=3)
    metadata = _metadata(directory)
    assert metadata["status"] == "blocked" and len(metadata["attempts"]) == 1
    assert metadata["attempts"][0]["error_response_headers"]["Retry-After"]["value"] == retry_after
    assert not (directory / "body.bin").exists()


def test_throttled_status_is_retried_within_the_request_budget(tmp_path, httpserver) -> None:
    """A transient 429 must not fail the gate; the retry is bounded and receipted."""
    responses = iter([429, 429, 200])

    def handler(_request):
        from werkzeug.wrappers import Response

        code = next(responses, 200)
        if code != 200:
            return Response(b"slow down", status=code, headers={"Retry-After": "0"})
        return Response(b'{"results": []}', status=200, content_type="application/json")

    httpserver.expect_request("/redirect-then-ok").respond_with_handler(handler)
    directory = tmp_path / "throttled"
    directory.mkdir()

    assert _worker(httpserver.url_for("/redirect-then-ok"), directory) == 0
    metadata = _metadata(directory)
    assert metadata["status"] == "passed" and metadata["status_code"] == 200
    assert [row["status_code"] for row in metadata["attempts"]] == [429, 429]


def test_persistent_throttling_still_blocks_after_a_bounded_number_of_attempts(tmp_path, httpserver) -> None:
    """Retrying is not a substitute for the provider: a real outage stays blocked."""
    httpserver.expect_request("/always-429").respond_with_data("slow down", status=429)
    directory = tmp_path / "persistent"
    directory.mkdir()

    with pytest.raises(LiteratureBlocked, match="returned status 429"):
        _worker(httpserver.url_for("/always-429"), directory)

    metadata = _metadata(directory)
    assert metadata["status"] == "blocked" and metadata["status_code"] == 429
    assert len(metadata["attempts"]) == live_transport._MAX_RETRY_ATTEMPTS


def test_unretryable_status_is_not_retried(tmp_path, httpserver) -> None:
    """Only the declared throttling statuses retry; a 404 fails on its first try."""
    httpserver.expect_request("/missing").respond_with_data("no such record", status=404)
    directory = tmp_path / "unretryable"
    directory.mkdir()

    with pytest.raises(LiteratureBlocked, match="returned status 404"):
        _worker(httpserver.url_for("/missing"), directory)
    assert [(row["attempt"], row["status_code"]) for row in _metadata(directory)["attempts"]] == [(1, 404)]


def test_a_retry_is_refused_when_it_would_exceed_a_one_second_budget(tmp_path, httpserver) -> None:
    """The retry cannot spend budget the caller did not grant."""
    httpserver.expect_request("/tight").respond_with_data("slow down", status=429)
    directory = tmp_path / "tight"
    directory.mkdir()

    with pytest.raises(LiteratureBlocked):
        _worker(httpserver.url_for("/tight"), directory, timeout_seconds=1)
    assert [(row["attempt"], row["status_code"]) for row in _metadata(directory)["attempts"]] == [(1, 429)]


@pytest.mark.parametrize("email", [None, "", "   ", "not-an-email", "has space@example.org"])
def test_absent_or_ineffective_contact_identity_stays_anonymous(email) -> None:
    """Never invent an address; an unusable one falls back to an honest UA only."""
    identity = polite_pool_identity(email)
    assert "mailto" not in identity
    assert identity["user_agent"].startswith("template-literature-acceptance/")


def test_declared_contact_identity_carries_mailto_and_user_agent() -> None:
    identity = polite_pool_identity("researcher@example.org")
    assert identity["mailto"] == "researcher@example.org"
    assert "mailto:researcher@example.org" in identity["user_agent"]


def test_actual_error_quota_headers_are_retained_without_private_headers_or_body(tmp_path, httpserver) -> None:
    """Three genuine throttles stay blocked and retain only the five public fields."""
    offered = {
        "Retry-After": "0",
        "X-RateLimit-Limit": "100000",
        "x-ratelimit-remaining": "0",
        "X-RateLimit-Credits-Used": "12.25",
        "X-RateLimit-Reset": "1793923200",
        "Authorization": "Bearer PRIVATE_AUTH",
        "Set-Cookie": "PRIVATE_COOKIE",
        "X-Unrelated": "PRIVATE_UNRELATED",
    }
    httpserver.expect_request("/quota").respond_with_data("PRIVATE_BODY", status=429, headers=offered)
    directory = tmp_path / "quota"
    directory.mkdir()
    with pytest.raises(LiteratureBlocked, match="returned status 429"):
        _worker(httpserver.url_for("/quota"), directory)
    metadata = _metadata(directory)
    assert metadata["status"] == "blocked" and metadata["status_code"] == 429
    assert len(metadata["attempts"]) == 3
    for attempt in metadata["attempts"]:
        fields = attempt["error_response_headers"]
        assert set(fields) == {
            "Retry-After",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "X-RateLimit-Credits-Used",
            "X-RateLimit-Reset",
        }
        assert fields["Retry-After"] == {"status": "observed", "value": "0", "format": "number"}
        assert fields["X-RateLimit-Remaining"]["value"] == "0"
        assert fields["X-RateLimit-Credits-Used"]["value"] == "12.25"
        assert fields["X-RateLimit-Reset"]["value"] == "1793923200"
    assert "PRIVATE_" not in json.dumps(metadata)
    assert not (directory / "body.bin").exists()


def test_actual_error_dates_and_absent_fields_are_observations_not_cooldown(tmp_path, httpserver) -> None:
    httpserver.expect_request("/dated").respond_with_data(
        "unavailable",
        status=404,
        headers={"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT", "X-RateLimit-Reset": "2026-11-06T00:00:00Z"},
    )
    directory = tmp_path / "dated"
    directory.mkdir()
    with pytest.raises(LiteratureBlocked, match="returned status 404"):
        _worker(httpserver.url_for("/dated"), directory)
    fields = _metadata(directory)["attempts"][0]["error_response_headers"]
    assert fields["Retry-After"] == {
        "status": "observed",
        "value": "Wed, 21 Oct 2015 07:28:00 GMT",
        "format": "http-date",
    }
    assert fields["X-RateLimit-Reset"] == {
        "status": "observed",
        "value": "2026-11-06T00:00:00Z",
        "format": "iso-date-time",
    }
    assert fields["X-RateLimit-Limit"] == {"status": "absent"}
    assert fields["X-RateLimit-Remaining"] == {"status": "absent"}
    assert fields["X-RateLimit-Credits-Used"] == {"status": "absent"}


def test_actual_error_duplicate_unsafe_oversized_and_invalid_fields_are_not_echoed(tmp_path, httpserver) -> None:
    from werkzeug.wrappers import Response

    def handler(_request):
        response = Response("PRIVATE_BODY", status=404)
        response.headers.add("X-RateLimit-Limit", "10")
        response.headers.add("X-RateLimit-Limit", "20")
        response.headers["Retry-After"] = "-1"
        response.headers["X-RateLimit-Remaining"] = "PRIVATE_UNSAFE"
        response.headers["X-RateLimit-Credits-Used"] = "9" * 65
        response.headers["X-RateLimit-Reset"] = "2026-99-06T00:00:00Z"
        return response

    httpserver.expect_request("/invalid").respond_with_handler(handler)
    directory = tmp_path / "invalid"
    directory.mkdir()
    with pytest.raises(LiteratureBlocked, match="returned status 404"):
        _worker(httpserver.url_for("/invalid"), directory)
    metadata = _metadata(directory)
    fields = metadata["attempts"][0]["error_response_headers"]
    assert fields["X-RateLimit-Limit"] == {"status": "unavailable", "reason": "multiple-values"}
    assert fields["X-RateLimit-Credits-Used"] == {
        "status": "unavailable",
        "reason": "invalid-or-oversized-value",
    }
    assert all(row["status"] == "unavailable" and "value" not in row for row in fields.values())
    assert "PRIVATE_" not in json.dumps(metadata)
    assert "9" * 65 not in json.dumps(metadata)


def test_unavailable_header_container_is_distinct_from_absent_error_fields(tmp_path, httpserver) -> None:
    """A genuine response with no quota fields differs from unavailable header metadata."""
    httpserver.expect_request("/no-fields").respond_with_data("unavailable", status=404)
    directory = tmp_path / "no-fields"
    directory.mkdir()
    with pytest.raises(LiteratureBlocked):
        _worker(httpserver.url_for("/no-fields"), directory)
    actual = _metadata(directory)["attempts"][0]["error_response_headers"]
    assert all(row == {"status": "absent"} for row in actual.values())
    unavailable = live_transport._error_header_observations(None)
    assert all(
        row == {"status": "unavailable", "reason": "response-headers-unavailable"} for row in unavailable.values()
    )


def _chunked_truncation() -> bytes:
    """A chunked body that ends before its terminating chunk, as Europe PMC did."""
    return (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/xml\r\n"
        b"Transfer-Encoding: chunked\r\n"
        b"Connection: close\r\n"
        b"\r\n"
        b"5\r\nhello\r\n"
    )


def _complete_xml() -> bytes:
    body = b"<article>complete CC BY 4.0 full text</article>"
    return (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/xml\r\n"
        b"Content-Length: " + str(len(body)).encode() + b"\r\n"
        b"Connection: close\r\n"
        b"\r\n" + body
    )


def test_truncated_chunked_response_is_recorded_and_retried(tmp_path, scripted_http) -> None:
    """Europe PMC ended mid-chunk; a bounded retry must recover the exact bytes."""
    transport = scripted_http([_chunked_truncation(), _complete_xml()])
    directory = tmp_path / "truncated-once"
    directory.mkdir()

    assert _worker(transport.url("/PMC12675832/fullTextXML"), directory) == 0

    metadata = _metadata(directory)
    assert metadata["status"] == "passed" and metadata["status_code"] == 200
    assert (directory / "body.bin").read_bytes() == b"<article>complete CC BY 4.0 full text</article>"
    assert [(row["attempt"], row["status"], row["exception"], row["bytes_read"]) for row in metadata["attempts"]] == [
        (1, "incomplete", "IncompleteRead", 5)
    ]


def test_persistent_truncation_stays_blocked_after_a_bounded_number_of_attempts(tmp_path, scripted_http) -> None:
    """A genuinely unavailable provider remains blocked instead of crashing the origin."""
    transport = scripted_http([_chunked_truncation(), _chunked_truncation(), _chunked_truncation()])
    directory = tmp_path / "truncated-always"
    directory.mkdir()

    with pytest.raises(LiteratureBlocked, match="incomplete response"):
        _worker(transport.url("/PMC12675832/fullTextXML"), directory)

    metadata = _metadata(directory)
    assert metadata["status"] == "incomplete" and metadata["status_code"] is None
    assert [row["status"] for row in metadata["attempts"]] == ["incomplete"] * live_transport._MAX_RETRY_ATTEMPTS
    assert all(row["exception"] == "IncompleteRead" for row in metadata["attempts"])
    assert not (directory / "body.bin").exists()


def test_transient_503_retains_error_headers_without_changing_the_success_outcome(tmp_path, httpserver) -> None:
    from werkzeug.wrappers import Response

    codes = iter((503, 200))

    def handler(_request):
        code = next(codes)
        return Response(
            b'{"results":[]}' if code == 200 else b"temporarily unavailable",
            status=code,
            headers={"Retry-After": "0"},
            content_type="application/json",
        )

    httpserver.expect_request("/temporary").respond_with_handler(handler)
    directory = tmp_path / "temporary"
    directory.mkdir()
    assert _worker(httpserver.url_for("/temporary"), directory) == 0
    metadata = _metadata(directory)
    assert metadata["status"] == "passed" and metadata["status_code"] == 200
    assert len(metadata["attempts"]) == 1 and metadata["attempts"][0]["status_code"] == 503
    assert metadata["attempts"][0]["error_response_headers"]["Retry-After"]["value"] == "0"
