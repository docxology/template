"""Supervised credential-free HTTP and local-model workers with byte receipts."""

from __future__ import annotations

import argparse
from datetime import datetime
from email.message import Message
from email.utils import parsedate_to_datetime
import http.client
import ipaddress
import re
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from infrastructure.search.literature.live_contract import (
    LiteratureBlocked,
    LiteratureFailed,
    LiveSession,
    exact_json,
    sha256,
    verify_platform,
    write_json,
)

SOURCE_PATH = "infrastructure/search/literature/live_transport.py"

#: Statuses the keyless literature providers use to mean "slow down". They are
#: retried with bounded backoff inside the worker's own deadline, matching the
#: ``ArxivBackend._RETRY_STATUSES`` pattern this repository already ships. The
#: widening of a provider's anonymous budget is external and cannot be
#: requested, so a 429 is only ever retried within the declared request budget.
_RETRY_STATUSES = frozenset({429, 503})
_MAX_RETRY_ATTEMPTS = 3
_RETRY_BASE_DELAY_SECONDS = 2.0
#: Without explicit provider guidance, spread Crossref's two retries over
#: more than a minute. The original monotonic request deadline still applies.
_CROSSREF_THROTTLE_BASE_SECONDS = 25.0
#: A chunked body can end before its terminating chunk (``IncompleteRead``) or a
#: connection can reset mid-response. Both are transient upstream transport
#: faults, not producer verdicts: they reuse the same bounded attempt budget and
#: backoff as throttling so one truncated read cannot abort a shared origin.
_INCOMPLETE_RESPONSE_ERRORS = (http.client.HTTPException, ConnectionResetError, ConnectionAbortedError)


_ERROR_HEADER_NAMES = (
    "Retry-After",
    "X-RateLimit-Limit",
    "X-RateLimit-Remaining",
    "X-RateLimit-Credits-Used",
    "X-RateLimit-Reset",
)
_ERROR_HEADER_MAX_CHARS = 64


def _error_header_format(name: str, value: str) -> str | None:
    """Recognize bounded numeric/date DATA without deriving a quota or cooldown."""
    if re.fullmatch(r"[0-9]{1,20}(?:\.[0-9]{1,12})?", value):
        return "number"
    if name not in {"Retry-After", "X-RateLimit-Reset"}:
        return None
    if re.fullmatch(
        r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), [0-9]{2} "
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
        r"[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2} GMT",
        value,
    ):
        try:
            parsedate_to_datetime(value)
        except (ValueError, OverflowError):
            return None
        return "http-date"
    if name == "X-RateLimit-Reset" and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})",
        value,
    ):
        try:
            datetime.fromisoformat(value)
        except ValueError:
            return None
        return "iso-date-time"
    return None


def _error_header_observations(headers: Message | None) -> dict[str, dict[str, str]]:
    """Retain only validated allowlisted fields; rejected values never enter receipts."""
    observations = {}
    for name in _ERROR_HEADER_NAMES:
        if headers is None:
            row = {"status": "unavailable", "reason": "response-headers-unavailable"}
        else:
            offered = headers.get_all(name)
            if offered is None:
                row = {"status": "absent"}
            elif len(offered) != 1:
                row = {"status": "unavailable", "reason": "multiple-values"}
            elif not isinstance(offered[0], str) or len(offered[0]) > _ERROR_HEADER_MAX_CHARS:
                row = {"status": "unavailable", "reason": "invalid-or-oversized-value"}
            else:
                value = offered[0].strip()
                form = _error_header_format(name, value)
                row = (
                    {"status": "observed", "value": value, "format": form}
                    if form is not None
                    else {"status": "unavailable", "reason": "unsupported-value"}
                )
        observations[name] = row
    return observations


def _retry_delay(
    attempt: int, retry_after: dict[str, str] | None = None, *, status: int | None = None, hostname: str | None = None
) -> float:
    """Honor one validated provider delay or space out requests within the worker budget."""
    if retry_after is not None and retry_after["status"] == "observed":
        if retry_after["format"] == "http-date":
            return max(0.0, parsedate_to_datetime(retry_after["value"]).timestamp() - time.time())
        return float(retry_after["value"])
    base = (
        _CROSSREF_THROTTLE_BASE_SECONDS
        if status == 429 and hostname == "api.crossref.org"
        else _RETRY_BASE_DELAY_SECONDS
    )
    delay: float = base * (2**attempt)
    return delay


def validate_public_url(url: str, *, allow_loopback: bool = False) -> str:
    """Reject credentials, private addresses, and non-HTTP transports before any request."""
    if not isinstance(url, str) or len(url) > 8192:
        raise LiteratureFailed("HTTP URL must be a bounded string")
    parsed = urlsplit(url)
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or parsed.scheme not in {"http", "https"}
    ):
        raise LiteratureFailed("literature URL has an unsupported scheme, credentials, or fragment")
    try:
        addresses = {ipaddress.ip_address(row[4][0]) for row in socket.getaddrinfo(parsed.hostname, parsed.port or 443)}
    except (OSError, ValueError) as exc:
        raise LiteratureBlocked("literature host cannot be resolved") from exc
    loopback = allow_loopback and addresses and all(address.is_loopback for address in addresses)
    if not loopback and (parsed.scheme != "https" or any(not address.is_global for address in addresses)):
        raise LiteratureFailed("literature URLs must use public HTTPS; loopback HTTP is test-only")
    return url


class _ValidatedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_loopback: bool) -> None:
        self.allow_loopback = allow_loopback
        self.redirects: list[str] = []

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        if len(self.redirects) >= 3:
            raise LiteratureFailed("literature response exceeded three redirects")
        validate_public_url(newurl, allow_loopback=self.allow_loopback)
        self.redirects.append(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _http_worker(invocation: dict[str, Any], directory: Path) -> int:
    """Download only bounded public bytes under a caller-enforced process deadline."""
    url = validate_public_url(invocation["url"], allow_loopback=invocation["allow_loopback"])
    deadline = time.monotonic() + invocation["timeout_seconds"]
    handler = _ValidatedRedirect(invocation["allow_loopback"])
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), handler)
    headers = {
        "User-Agent": invocation.get("user_agent") or "template-literature-acceptance/4.0 (unpaid bounded research)"
    }
    metadata: dict[str, Any] = {"requested_url": url, "status": "incomplete", "attempts": []}
    write_json(directory / "http.json", metadata)
    for attempt in range(_MAX_RETRY_ATTEMPTS):
        request = urllib.request.Request(url, headers=headers)
        size = 0
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LiteratureBlocked("unpaid HTTP provider retry budget exhausted")
            with opener.open(request, timeout=remaining) as response:
                chunks: list[bytes] = []
                while True:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("HTTP response read deadline exceeded")
                    chunk = response.read1(65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > invocation["max_bytes"]:
                        raise LiteratureFailed("literature response exceeds byte ceiling")
                    chunks.append(chunk)
                raw = b"".join(chunks)
                if not raw:
                    raise LiteratureFailed("literature provider returned an empty response")
                (directory / "body.bin").write_bytes(raw)
                metadata.update(
                    status="passed",
                    status_code=response.status,
                    final_url=response.geturl(),
                    redirects=handler.redirects,
                    size_bytes=len(raw),
                    sha256=sha256(raw),
                    content_type=response.headers.get("Content-Type", ""),
                )
                media_type = metadata["content_type"].partition(";")[0].strip().lower()
                lowered = raw.lower()
                radware_captcha = b"<title>radware bot manager captcha</title>" in lowered and b"h-captcha" in lowered
                client_challenge = all(
                    marker in lowered
                    for marker in (
                        b"<title>client challenge</title>",
                        b"/_fs-ch-1t1wmsgaoggasxcx/script.js?reload=true",
                        b"<noscript>",
                        b"javascript is disabled in your browser.",
                        b"please enable javascript to proceed.",
                    )
                )
                if media_type in {"text/html", "application/xhtml+xml"} and (radware_captcha or client_challenge):
                    challenge = "a Radware browser CAPTCHA" if radware_captcha else "a JavaScript client challenge"
                    metadata.update(
                        status="blocked",
                        diagnostic="publisher requires " + challenge,
                        response_headers=list(response.headers.items()),
                    )
                    write_json(directory / "http.json", metadata)
                    raise LiteratureBlocked("unpaid HTTP provider requires " + challenge)
                write_json(directory / "http.json", metadata)
                return 0
        except urllib.error.HTTPError as exc:
            observations = _error_header_observations(exc.headers)
            exc.close()
            metadata["attempts"].append(
                {
                    "attempt": attempt + 1,
                    "status_code": exc.code,
                    "error_response_headers": observations,
                }
            )
            metadata.update(status="blocked", status_code=exc.code, redirects=handler.redirects)
            write_json(directory / "http.json", metadata)
            if exc.code not in _RETRY_STATUSES or attempt + 1 >= _MAX_RETRY_ATTEMPTS:
                raise LiteratureBlocked(f"unpaid HTTP provider returned status {exc.code}") from exc
            delay = _retry_delay(
                attempt, observations["Retry-After"], status=exc.code, hostname=urlsplit(exc.geturl()).hostname
            )
            if time.monotonic() + delay >= deadline:
                raise LiteratureBlocked(
                    f"unpaid HTTP provider returned status {exc.code}; retry budget exhausted"
                ) from exc
            time.sleep(delay)
        except _INCOMPLETE_RESPONSE_ERRORS as exc:
            metadata["attempts"].append(
                {
                    "attempt": attempt + 1,
                    "status": "incomplete",
                    "exception": type(exc).__name__,
                    "diagnostic": str(exc)[:256],
                    "bytes_read": size,
                }
            )
            metadata.update(status="incomplete", status_code=None, redirects=handler.redirects)
            write_json(directory / "http.json", metadata)
            if attempt + 1 >= _MAX_RETRY_ATTEMPTS:
                raise LiteratureBlocked(
                    "unpaid HTTP provider returned an incomplete response; retry budget exhausted"
                ) from exc
            delay = _retry_delay(attempt)
            if time.monotonic() + delay >= deadline:
                raise LiteratureBlocked(
                    "unpaid HTTP provider returned an incomplete response; retry budget exhausted"
                ) from exc
            time.sleep(delay)
    raise LiteratureBlocked("unpaid HTTP provider retry budget exhausted")


def _model_worker(invocation: dict[str, Any], directory: Path) -> int:
    from infrastructure.llm.core.local_ollama import (
        LocalModelResponseError,
        LocalModelUnavailable,
        generate_local_review,
    )

    try:
        identity, request, response = generate_local_review(
            invocation["prompt"],
            invocation["model"],
            invocation["budget"],
            endpoint=invocation["endpoint"],
            format_schema=invocation["format_schema"],
        )
    except LocalModelUnavailable as exc:
        raise LiteratureBlocked(str(exc)) from exc
    except LocalModelResponseError as exc:
        raise LiteratureFailed(str(exc)) from exc
    (directory / "request.json").write_text(request, encoding="utf-8")
    (directory / "response.json").write_text(response, encoding="utf-8")
    write_json(directory / "model.json", {"model": invocation["model"], "model_sha256": identity})
    return 0


def _pdf_worker(invocation: dict[str, Any], directory: Path) -> int:
    from infrastructure.search.literature.live_providers import _pdf_text

    path = Path(invocation["source"])
    if path.is_symlink() or not path.is_file():
        raise LiteratureFailed("PDF source must be a regular file")
    raw = path.read_bytes()
    if len(raw) > 16 * 1024 * 1024 or sha256(raw) != invocation["source_sha256"]:
        raise LiteratureFailed("PDF source changed before extraction")
    text = _pdf_text(raw, invocation["doi"])
    (directory / "text.txt").write_text(text, encoding="utf-8")
    write_json(
        directory / "extraction.json",
        {"source_sha256": sha256(raw), "doi": invocation["doi"], "text_sha256": sha256(text.encode("utf-8"))},
    )
    return 0


def _supervise(session: LiveSession, directory: Path, invocation: dict[str, Any], kind: str) -> None:
    from infrastructure.core.implementation_custody import bytecode_audit_bootstrap
    from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy

    verify_platform(session.platform_sources, session.environment, session.implementation)
    invocation.update(
        platform_sources=session.platform_sources,
        runtime_environment=session.environment,
        implementation_custody=session.implementation,
    )
    directory.mkdir()
    invocation_path = directory / "invocation.json"
    write_json(invocation_path, invocation)
    platform_root = Path(__file__).resolve().parents[3]
    bootstrap = (
        "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));"
        "runpy.run_module('infrastructure.search.literature.live_transport',run_name='__main__')"
    )
    with tempfile.TemporaryDirectory(prefix="template-literature-worker-cache-") as cache:
        prefix = Path(cache).resolve()
        audited_bootstrap = bytecode_audit_bootstrap(
            (platform_root / "infrastructure", platform_root / "scripts"), prefix
        )
        invocation["fresh_pycache_prefix"] = str(prefix)
        write_json(invocation_path, invocation)
        invocation_bytes = session.consume(invocation_path)
        result = run_with_policy(
            [
                sys.executable,
                "-I",
                "-X",
                f"pycache_prefix={prefix}",
                "-c",
                audited_bootstrap + bootstrap,
                str(platform_root),
                "--kind",
                kind,
                "--invocation",
                str(invocation_path),
                "--directory",
                str(directory),
            ],
            cwd=directory,
            env=None,
            policy=SubprocessPolicy(
                policy_id="literature-unpaid-worker",
                source_path=SOURCE_PATH,
                timeout_seconds=session.timeout(),
                capture_output=True,
                credential_free=True,
            ),
        )
    write_json(
        directory / "execution.json",
        {
            "returncode": result.returncode,
            "timed_out": result.timed_out,
            "bytecode_binding": "fresh-owned-prefix",
            "cache_prefix_created_empty_before_imports": True,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "deadline_seconds": invocation.get("timeout_seconds", invocation.get("budget", {}).get("timeout_seconds")),
        },
    )
    if invocation_path.read_bytes() != invocation_bytes:
        raise LiteratureFailed("worker invocation changed during execution")
    if result.timed_out or result.returncode == 75:
        raise LiteratureBlocked("unpaid worker unavailable or deadline exceeded; execution.json retains diagnostics")
    if result.returncode:
        raise LiteratureFailed("unpaid worker failed; execution.json retains diagnostics")
    verify_platform(session.platform_sources, session.environment, session.implementation)


def fetch_bytes(
    session: LiveSession,
    url: str,
    label: str,
    *,
    max_bytes: int = 8 * 1024 * 1024,
    allow_loopback: bool = False,
    user_agent: str | None = None,
) -> tuple[bytes, dict[str, Any]]:
    """Retain exact requested URL, redirects, media metadata, and consumed response bytes."""
    if type(max_bytes) is not int or not 1 <= max_bytes <= 16 * 1024 * 1024:
        raise LiteratureFailed("HTTP byte ceiling must be an exact integer between 1 and 16 MiB")
    if not label or not label.replace("_", "").isalnum():
        raise LiteratureFailed("HTTP artifact label must be a safe component")
    if user_agent is not None:
        # A caller-supplied identity identifies this run to the provider's polite
        # pool; it must never carry credentials or break a header.
        if not isinstance(user_agent, str) or not user_agent.strip() or len(user_agent) > 256:
            raise LiteratureFailed("HTTP user agent must be a bounded nonempty string")
        if any(character in user_agent for character in "\r\n"):
            raise LiteratureFailed("HTTP user agent cannot contain a line break")
    directory = session.directory / label
    invocation: dict[str, Any] = {
        "url": url,
        "timeout_seconds": session.timeout(),
        "max_bytes": max_bytes,
        "allow_loopback": allow_loopback,
    }
    if user_agent is not None:
        invocation["user_agent"] = user_agent
    _supervise(session, directory, invocation, "http")
    body = session.consume(directory / "body.bin")
    metadata = exact_json(session.consume(directory / "http.json"))
    if metadata.get("sha256") != sha256(body) or metadata.get("size_bytes") != len(body):
        raise LiteratureFailed("HTTP metadata does not identify consumed response bytes")
    return body, metadata


def extract_pdf_text(session: LiveSession, source: Path, doi: str, label: str) -> str:
    """Parse actual PDF bytes under the same whole-process deadline and retain its input binding."""
    raw = session.consume(source)
    directory = session.directory / label
    _supervise(
        session,
        directory,
        {"source": str(source), "source_sha256": sha256(raw), "doi": doi, "timeout_seconds": session.timeout()},
        "pdf",
    )
    metadata = exact_json(session.consume(directory / "extraction.json"))
    text_bytes = session.consume(directory / "text.txt")
    if metadata != {"source_sha256": sha256(raw), "doi": doi, "text_sha256": sha256(text_bytes)}:
        raise LiteratureFailed("PDF extraction receipt is not bound to consumed source bytes")
    return text_bytes.decode("utf-8")


class LocalGenerator:
    """A bounded sequence of actual local generations with one immutable installed model."""

    def __init__(self, session: LiveSession, *, max_calls: int = 10) -> None:
        if type(max_calls) is not int or not 1 <= max_calls <= 10:
            raise LiteratureFailed("local generation ceiling must be an exact integer in [1, 10]")
        self.session, self.max_calls = session, max_calls
        self.calls: list[dict[str, Any]] = []
        self.model_sha256: str | None = None
        session.receipt["local_generation_calls"] = self.calls
        session.receipt["max_local_generations"] = max_calls
        session.receipt["generation_token_ceiling"] = session.settings.num_predict

    def generate(self, prompt: str, schema: dict[str, Any]) -> Any:
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 32000:
            raise LiteratureFailed("model prompt must be nonempty and at most 32000 characters")
        if len(self.calls) >= self.max_calls:
            raise LiteratureFailed("local generation ceiling exhausted")
        settings = self.session.settings
        invocation: dict[str, Any] = {
            "prompt": prompt,
            "model": settings.model,
            "endpoint": settings.endpoint,
            "format_schema": schema,
            "budget": {
                "timeout_seconds": self.session.timeout(),
                "num_predict": settings.num_predict,
                "seed": 0,
                "temperature": 0,
            },
        }
        directory = self.session.directory / f"model_{len(self.calls) + 1}"
        self.calls.append({"status": "incomplete", "directory": directory.name})
        _supervise(self.session, directory, invocation, "model")
        request = exact_json(self.session.consume(directory / "request.json"))
        expected = {
            "model": invocation["model"],
            "prompt": prompt,
            "stream": False,
            "format": schema,
            "options": {key: invocation["budget"][key] for key in ("seed", "temperature", "num_predict")},
        }
        if request != expected:
            raise LiteratureFailed("actual model request differs from the bounded source input")
        response = exact_json(self.session.consume(directory / "response.json"))
        identity = exact_json(self.session.consume(directory / "model.json"))["model_sha256"]
        if self.model_sha256 is not None and self.model_sha256 != identity:
            raise LiteratureFailed("installed model changed between generations")
        self.model_sha256 = identity
        if type(response["eval_count"]) is not int or response["eval_count"] > settings.num_predict:
            raise LiteratureFailed("model exceeded its exact token ceiling")
        self.calls[-1].update(status="passed", model_sha256=identity, eval_count=response["eval_count"])
        return exact_json(response["response"])


def main(argv: list[str] | None = None) -> int:
    """Worker entry point; providers unavailable=75, malformed producers=1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("http", "model", "pdf"), required=True)
    parser.add_argument("--invocation", type=Path, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        invocation = exact_json(args.invocation.read_bytes())
        verify_platform(
            invocation["platform_sources"],
            invocation["runtime_environment"],
            invocation["implementation_custody"],
            fresh_prefix=Path(invocation["fresh_pycache_prefix"]),
        )
        worker = {"http": _http_worker, "model": _model_worker, "pdf": _pdf_worker}[args.kind]
        result = worker(invocation, args.directory)
        verify_platform(
            invocation["platform_sources"],
            invocation["runtime_environment"],
            invocation["implementation_custody"],
            fresh_prefix=Path(invocation["fresh_pycache_prefix"]),
        )
        return result
    except (LiteratureBlocked, OSError, TimeoutError) as exc:
        print(f"unpaid provider blocked: {type(exc).__name__}: {exc}")  # noqa: T201 - standalone worker diagnostics
        return 75
    except (LiteratureFailed, ValueError, KeyError, TypeError) as exc:
        print(f"unpaid producer rejected: {type(exc).__name__}: {exc}")  # noqa: T201 - standalone worker diagnostics
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
