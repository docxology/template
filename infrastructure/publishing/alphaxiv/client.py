"""Minimal alphaXiv MCP client (Streamable HTTP, session-free).

The alphaXiv MCP endpoint accepts JSON-RPC 2.0 over HTTP POST and replies with
JSON or a Server-Sent Events stream. Authentication is a Bearer API key from
Settings > MCP/API on alphaxiv.org. Token values are never logged.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from .models import (
    ALPHAXIV_MCP_PROTOCOL_VERSION,
    AlphaXivConfig,
    AlphaXivUploadInstructions,
    validate_alphaxiv_url,
)


class AlphaXivError(RuntimeError):
    """Raised for alphaXiv protocol, transport, or validation failures."""


_URL_RE = re.compile(r"https?://[^\s'\"<>`]+")
_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
_MAX_ERROR_BYTES = 32 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        raise AlphaXivError(f"alphaXiv redirect HTTP {code} is not allowed")


_FORM_RE = re.compile(r"-F\s+(?:\"([^\"]+)\"|'([^']+)'|([^\s]+))")
_HEADER_RE = re.compile(r"-H\s+(?:\"([^\"]+)\"|'([^']+)'|([^\s]+))")


def _decode_jsonrpc_body(raw: bytes, content_type: str) -> dict[str, Any]:
    text = raw.decode("utf-8", "replace").strip()
    if not text:
        raise AlphaXivError("alphaXiv returned an empty response")
    if "text/event-stream" in content_type.lower():
        selected: dict[str, Any] | None = None
        for block in text.split("\n\n"):
            data_lines = [line[5:].lstrip() for line in block.splitlines() if line.startswith("data:")]
            if not data_lines:
                continue
            payload = "\n".join(data_lines).strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                decoded = json.loads(payload)
            except json.JSONDecodeError:
                continue
            if isinstance(decoded, dict) and ("result" in decoded or "error" in decoded):
                selected = decoded
        if selected is None:
            raise AlphaXivError("alphaXiv SSE response contained no JSON-RPC result")
        return selected
    try:
        decoded = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AlphaXivError(f"alphaXiv returned non-JSON response: {text[:160]}") from exc
    if not isinstance(decoded, dict):
        raise AlphaXivError("alphaXiv returned a non-object JSON-RPC response")
    return decoded


def _extract_text(payload: dict[str, Any]) -> str:
    content = payload.get("content")
    if isinstance(content, list):
        parts = [str(item.get("text", "")) for item in content if isinstance(item, dict) and item.get("type") == "text"]
        joined = "\n".join(part for part in parts if part).strip()
        if joined:
            return joined
    for key in ("text", "message", "error"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def parse_upload_instructions(text: str, *, allow_loopback: bool = False) -> AlphaXivUploadInstructions:
    """Parse the curl command returned by alphaXiv's get_upload_instructions."""
    if not text.strip():
        raise AlphaXivError("alphaXiv get_upload_instructions returned no text")
    urls = [match.rstrip(".,;)]") for match in _URL_RE.findall(text)]
    if not urls:
        raise AlphaXivError("alphaXiv get_upload_instructions contained no upload URL")

    def _score(url: str) -> int:
        lowered = urlsplit(url).path.lower()
        return sum(1 for token in ("upload", "pdf", "file", "asset") if token in lowered)

    upload_url = max(urls, key=_score)
    try:
        validate_alphaxiv_url(upload_url, allow_loopback=allow_loopback, label="alphaXiv upload URL")
    except ValueError as exc:
        raise AlphaXivError(str(exc)) from exc
    field_name = "file"
    fields: dict[str, str] = {}
    raw_body = "--data-binary" in text or re.search(r"(?:^|\s)-T\s", text) is not None
    content_type = "application/pdf"
    for match in _FORM_RE.finditer(text):
        value = next(group for group in match.groups() if group is not None)
        if "=@" in value:
            name, _path = value.split("=@", 1)
            field_name = name or "file"
            raw_body = False
        elif "=" in value:
            name, field_value = value.split("=", 1)
            if name:
                fields[name] = field_value
    headers: dict[str, str] = {}
    for match in _HEADER_RE.finditer(text):
        value = next(group for group in match.groups() if group is not None)
        if ":" not in value:
            continue
        name, header_value = value.split(":", 1)
        lowered = name.strip().lower()
        if lowered == "content-type":
            if header_value.strip():
                content_type = header_value.strip()
            continue
        if lowered in {"authorization", "accept"} or not lowered:
            continue
        headers[name.strip()] = header_value.strip()
    return AlphaXivUploadInstructions(
        upload_url=upload_url,
        field_name=field_name,
        fields=fields,
        headers=headers,
        raw_body=raw_body,
        content_type=content_type,
    )


class AlphaXivClient:
    """Small JSON-RPC client for alphaXiv's MCP server."""

    def __init__(self, config: AlphaXivConfig, *, token: str | None = None) -> None:
        self.config = config
        self._token = token
        self._initialized = False
        self._next_id = 1
        self._opener = urllib.request.build_opener(_NoRedirect())

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "docxology-template-alphaxiv/1.0",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _post_json(self, url: str, body: bytes, headers: dict[str, str], timeout: float) -> tuple[int, str, bytes]:
        try:
            validate_alphaxiv_url(url, allow_loopback=self.config.allow_loopback)
        except ValueError as exc:
            raise AlphaXivError(str(exc)) from exc
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with self._opener.open(request, timeout=timeout) as response:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_RESPONSE_BYTES:
                    raise AlphaXivError(f"alphaXiv response exceeded {_MAX_RESPONSE_BYTES // (1024 * 1024)} MiB limit")
                return response.status, response.headers.get("Content-Type", ""), raw
        except urllib.error.HTTPError as exc:
            detail = exc.read(_MAX_ERROR_BYTES + 1).decode("utf-8", "replace")[:300]
            raise AlphaXivError(f"alphaXiv HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise AlphaXivError(f"alphaXiv transport error: {exc}") from exc

    def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request_id = self._next_id
        self._next_id += 1
        body = json.dumps(
            {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params},
            separators=(",", ":"),
        ).encode("utf-8")
        status, content_type, raw = self._post_json(
            self.config.endpoint,
            body,
            self._headers(),
            self.config.timeout,
        )
        if status < 200 or status >= 300:
            raise AlphaXivError(f"alphaXiv returned HTTP {status}")
        response = _decode_jsonrpc_body(raw, content_type)
        error = response.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("code") or error
            raise AlphaXivError(f"alphaXiv JSON-RPC error: {message}")
        result = response.get("result")
        if not isinstance(result, dict):
            raise AlphaXivError("alphaXiv JSON-RPC response has no result object")
        return result

    def initialize(self) -> dict[str, Any]:
        """Perform the MCP initialize handshake once per client instance."""
        if self._initialized:
            return {}
        result = self._rpc(
            "initialize",
            {
                "protocolVersion": ALPHAXIV_MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "docxology-template", "version": "1.0"},
            },
        )
        self._initialized = True
        return result

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Invoke one MCP tool and return a normalized payload dictionary."""
        self.initialize()
        result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if result.get("isError") is True:
            text = _extract_text(result)
            raise AlphaXivError(f"alphaXiv tool {name} failed: {text[:300]}")
        structured = result.get("structuredContent")
        text = _extract_text(result)
        if isinstance(structured, dict):
            payload = dict(structured)
            if text and "text" not in payload:
                payload["text"] = text
            return payload
        if text:
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError:
                decoded = None
            if isinstance(decoded, dict):
                if "text" not in decoded and len(text) <= 2000:
                    decoded["text"] = text
                return decoded
            if isinstance(decoded, list):
                return {"items": decoded, "text": text}
            return {"text": text}
        return {}

    def get_upload_instructions(self) -> AlphaXivUploadInstructions:
        """Fetch and parse alphaXiv's PDF upload command."""
        payload = self.call_tool("get_upload_instructions", {})
        text = _extract_text(payload)
        if not text:
            items = payload.get("content")
            if isinstance(items, list):
                text = "\n".join(str(item.get("text", "")) for item in items if isinstance(item, dict))
        return parse_upload_instructions(text, allow_loopback=self.config.allow_loopback)

    def upload_pdf(self, pdf_path: Any, instructions: AlphaXivUploadInstructions | None = None) -> str:
        """Upload a PDF to alphaXiv and return its ``pdfId``."""
        parsed = instructions or self.get_upload_instructions()
        if not pdf_path.is_file():
            raise AlphaXivError(f"PDF not found: {pdf_path}")
        data = pdf_path.read_bytes()
        if len(data) > self.config.max_pdf_bytes:
            raise AlphaXivError(f"PDF exceeds alphaXiv's {self.config.max_pdf_bytes // (1024 * 1024)} MB upload limit")
        if parsed.raw_body:
            body = data
            headers = {
                "Content-Type": parsed.content_type,
                "Accept": "application/json",
                "User-Agent": "docxology-template-alphaxiv/1.0",
            }
            headers.update(parsed.headers)
        else:
            boundary = "----templatealphaxivboundary"
            chunks: list[bytes] = []
            for name, value in parsed.fields.items():
                chunks.append(
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
                )
            chunks.append(
                (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{parsed.field_name}"; '
                    f'filename="{pdf_path.name}"\r\nContent-Type: application/pdf\r\n\r\n'
                ).encode()
                + data
                + b"\r\n"
            )
            chunks.append(f"--{boundary}--\r\n".encode())
            body = b"".join(chunks)
            headers = {
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
                "User-Agent": "docxology-template-alphaxiv/1.0",
            }
            headers.update(parsed.headers)
            if self._token:
                headers["Authorization"] = f"Bearer {self._token}"
        status, _content_type, raw = self._post_json(
            parsed.upload_url,
            body,
            headers,
            self.config.upload_timeout,
        )
        if status < 200 or status >= 300:
            raise AlphaXivError(f"alphaXiv upload returned HTTP {status}")
        try:
            payload = json.loads(raw.decode("utf-8", "replace"))
        except json.JSONDecodeError as exc:
            raise AlphaXivError("alphaXiv upload returned non-JSON response") from exc
        pdf_id = payload.get("pdfId") or payload.get("pdf_id") if isinstance(payload, dict) else None
        if not pdf_id and isinstance(payload, dict) and isinstance(payload.get("data"), dict):
            pdf_id = payload["data"].get("pdfId") or payload["data"].get("pdf_id")
        if not pdf_id:
            raise AlphaXivError("alphaXiv upload response did not include pdfId")
        return str(pdf_id)
