"""Real loopback HTTP tests for the alphaXiv MCP publishing adapter."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from infrastructure.publishing.alphaxiv import (
    AlphaXivAdapter,
    AlphaXivConfig,
    AlphaXivError,
    parse_upload_instructions,
    validate_ai_disclosure,
)
from infrastructure.publishing.config_alphaxiv import (
    alphaxiv_new_version_of,
    build_alphaxiv_config,
    read_alphaxiv_config,
    update_alphaxiv_state,
)

DISCLOSURE: dict[str, Any] = {
    "stages": {
        "idea": "human",
        "literature": "mixed",
        "experiments": "ai",
        "analysis": "mixed",
        "writing": "mixed",
    },
    "tools": [{"model": "gpt-5", "harness": "codex", "contribution": "Analysis code"}],
}


def _pdf(tmp_path: Path, data: bytes = b"%PDF-1.4 alphaxiv test") -> Path:
    path = tmp_path / "paper.pdf"
    path.write_bytes(data)
    return path


def _json_response(payload: Mapping[str, Any], *, sse: bool = False) -> Response:
    body = json.dumps(payload)
    if sse:
        return Response(f"event: message\ndata: {body}\n\n", content_type="text/event-stream")
    return Response(body, content_type="application/json")


def test_parse_upload_instructions() -> None:
    text = (
        "Upload with:\n"
        "curl -X POST 'https://api.alphaxiv.org/upload/pdf' "
        "-H 'Authorization: Bearer $ALPHAXIV_API_KEY' "
        "-H 'X-Client: template' -F 'purpose=ai-track' -F 'file=@/tmp/paper.pdf'\n"
        'Response: {"pdfId": "..."}'
    )
    parsed = parse_upload_instructions(text)
    assert parsed.upload_url == "https://api.alphaxiv.org/upload/pdf"
    assert parsed.field_name == "file"
    assert parsed.fields == {"purpose": "ai-track"}
    assert parsed.headers == {"X-Client": "template"}


def test_parse_raw_pdf_upload_instructions() -> None:
    text = (
        "Upload the PDF (50MB max) from a shell:\n"
        "curl -X POST 'https://api.alphaxiv.org/papers/v3/submissions/pdf-uploads' "
        "-H 'Content-Type: application/pdf' --data-binary @paper.pdf\n"
        'The response is {"pdfId": "..."}.'
    )
    parsed = parse_upload_instructions(text)
    assert parsed.upload_url == "https://api.alphaxiv.org/papers/v3/submissions/pdf-uploads"
    assert parsed.raw_body is True
    assert parsed.content_type == "application/pdf"
    assert parsed.headers == {}


def test_parse_upload_instructions_requires_url() -> None:
    with pytest.raises(AlphaXivError, match="no upload URL"):
        parse_upload_instructions("Use the dashboard to upload your PDF")


def test_validate_ai_disclosure_accepts_valid_and_rejects_bad() -> None:
    normalized = validate_ai_disclosure(DISCLOSURE)
    assert normalized["stages"]["experiments"] == "ai"
    assert normalized["tools"][0]["model"] == "gpt-5"

    all_human = {"stages": dict.fromkeys(("idea", "literature", "experiments", "analysis", "writing"), "human")}
    assert validate_ai_disclosure(all_human)["tools"] == []

    with pytest.raises(ValueError, match="stages.idea"):
        validate_ai_disclosure({"stages": {**DISCLOSURE["stages"], "idea": "unknown"}, "tools": DISCLOSURE["tools"]})
    with pytest.raises(ValueError, match="at most 10"):
        validate_ai_disclosure(
            {"stages": DISCLOSURE["stages"], "tools": [{"model": "m", "harness": None, "contribution": "c"}] * 11}
        )
    with pytest.raises(ValueError, match="only when every stage is human"):
        validate_ai_disclosure({"stages": DISCLOSURE["stages"], "tools": []})


def test_dry_run_defaults_and_records_version_action(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path)
    adapter = AlphaXivAdapter(
        AlphaXivConfig(ai_disclosure=DISCLOSURE, new_version_of="https://alphaxiv.org/abs/1234.56789"),
        env={},
    )
    result = adapter.publish(pdf)
    assert result.status == "dry-run"
    assert result.action == "new_version"
    assert result.new_version_of == "https://alphaxiv.org/abs/1234.56789"
    assert result.raw["ai_disclosure_configured"] is True
    assert result.raw["credential_configured"] is False


def test_missing_token_and_disclosure_are_errors_not_exceptions(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path)
    no_token = AlphaXivAdapter(AlphaXivConfig(ai_disclosure=DISCLOSURE), env={})
    missing = no_token.publish(pdf, dry_run=False)
    assert missing.status == "error" and "ALPHAXIV_API_KEY" in str(missing.error)

    no_disclosure = AlphaXivAdapter(AlphaXivConfig(api_key="key"), env={})
    missing_disclosure = no_disclosure.publish(pdf, dry_run=False)
    assert missing_disclosure.status == "error" and "ai_disclosure" in str(missing_disclosure.error)

    oversized = AlphaXivAdapter(
        AlphaXivConfig(api_key="key", ai_disclosure=DISCLOSURE, max_pdf_bytes=4), env={}
    ).publish(pdf, dry_run=False)
    assert oversized.status == "error" and "limit" in str(oversized.error)


def test_end_to_end_mcp_publish_with_new_version(tmp_path: Path, httpserver: HTTPServer) -> None:
    base = httpserver.url_for("/").rstrip("/")
    pdf = _pdf(tmp_path, b"%PDF-1.4 full paper")
    calls: dict[str, Any] = {"tools": [], "upload_body": b""}

    def rpc(request: Any) -> Response:
        body = request.get_json()
        method = body.get("method")
        if method == "initialize":
            return _json_response(
                {"jsonrpc": "2.0", "id": body["id"], "result": {"serverInfo": {"name": "alphaXiv", "version": "1"}}},
                sse=True,
            )
        if method == "tools/call":
            name = body["params"]["name"]
            calls["tools"].append(name)
            if name == "get_upload_instructions":
                text = (
                    f"curl -X POST '{base}/upload/pdf' -H 'X-Test: 1' -F 'file=@/tmp/paper.pdf' -F 'purpose=ai-track'"
                )
                return _json_response(
                    {"jsonrpc": "2.0", "id": body["id"], "result": {"content": [{"type": "text", "text": text}]}},
                    sse=True,
                )
            if name == "publish_paper":
                calls["publish_args"] = body["params"]["arguments"]
                result = {"status": "published", "url": "https://www.alphaxiv.org/abs/2612.00001"}
                return _json_response(
                    {
                        "jsonrpc": "2.0",
                        "id": body["id"],
                        "result": {"content": [{"type": "text", "text": json.dumps(result)}]},
                    },
                    sse=True,
                )
        return _json_response({"jsonrpc": "2.0", "id": body.get("id"), "error": {"message": "unknown"}})

    def upload(request: Any) -> Response:
        calls["upload_body"] = request.get_data()
        calls["upload_auth"] = request.headers.get("Authorization")
        calls["upload_client"] = request.headers.get("X-Test")
        return _json_response({"pdfId": "pdf-0001"})

    httpserver.expect_request("/mcp/v1", method="POST").respond_with_handler(rpc)
    httpserver.expect_request("/upload/pdf", method="POST").respond_with_handler(upload)

    metadata = type(
        "Metadata",
        (),
        {"title": "Paper Title", "abstract": "Paper abstract.", "authors": ["Ada Lovelace"]},
    )()
    adapter = AlphaXivAdapter(
        AlphaXivConfig(
            api_key="ax-secret",
            endpoint=f"{base}/mcp/v1",
            ai_disclosure=DISCLOSURE,
            new_version_of="https://www.alphaxiv.org/abs/2611.00001",
            allow_loopback=True,
        ),
        env={},
    )
    result = adapter.publish(pdf, dry_run=False, metadata=metadata)

    assert result.status == "published", result.error
    assert result.url == "https://www.alphaxiv.org/abs/2612.00001"
    assert result.pdf_id == "pdf-0001"
    assert result.action == "new_version"
    assert calls["tools"] == ["get_upload_instructions", "publish_paper"]
    assert calls["upload_auth"] == "Bearer ax-secret"
    assert calls["upload_client"] == "1"
    body = calls["upload_body"]
    assert b'name="file"; filename="paper.pdf"' in body
    assert b"%PDF-1.4 full paper" in body and b'name="purpose"' in body and b"ai-track" in body
    args = calls["publish_args"]
    assert args["pdf_id"] == "pdf-0001"
    assert args["title"] == "Paper Title"
    assert args["authors"] == ["Ada Lovelace"]
    assert args["new_version_of"] == "https://www.alphaxiv.org/abs/2611.00001"
    assert args["ai_disclosure"]["stages"]["experiments"] == "ai"


def test_review_pending_and_rejected_statuses(tmp_path: Path, httpserver: HTTPServer) -> None:
    base = httpserver.url_for("/").rstrip("/")
    pdf = _pdf(tmp_path)

    def rpc(request: Any) -> Response:
        body = request.get_json()
        if body.get("method") == "initialize":
            return _json_response({"jsonrpc": "2.0", "id": body["id"], "result": {}})
        name = body["params"]["name"]
        if name == "get_upload_instructions":
            return _json_response(
                {
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {"content": [{"type": "text", "text": f"curl -F 'file=@x.pdf' '{base}/upload/pdf'"}]},
                }
            )
        if name == "publish_paper":
            reply = {"status": "rejected", "reason": "Duplicate of an existing alphaXiv paper"}
            return _json_response(
                {
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {"content": [{"type": "text", "text": json.dumps(reply)}]},
                }
            )
        return _json_response({"jsonrpc": "2.0", "id": body["id"], "error": {"message": "unknown"}})

    httpserver.expect_request("/mcp/v1", method="POST").respond_with_handler(rpc)
    httpserver.expect_request("/upload/pdf", method="POST").respond_with_json({"pdfId": "pdf-2"})
    adapter = AlphaXivAdapter(
        AlphaXivConfig(api_key="key", endpoint=f"{base}/mcp/v1", ai_disclosure=DISCLOSURE, allow_loopback=True),
        env={},
    )
    result = adapter.publish(
        pdf,
        dry_run=False,
        title="T",
        abstract="A",
        authors=["A. Author"],
    )
    assert result.status == "rejected"
    assert result.error is not None and "Duplicate" in result.error


def test_non_https_endpoint_and_upload_url_are_rejected() -> None:
    with pytest.raises(ValueError, match="HTTPS"):
        AlphaXivConfig(api_key="x", endpoint="http://insecure.example/mcp")
    with pytest.raises(AlphaXivError, match="HTTPS"):
        parse_upload_instructions("curl -X POST http://insecure.example/upload -F file=@/tmp/a.pdf")
    with pytest.raises(ValueError, match="HTTPS"):
        AlphaXivConfig(api_key="x", endpoint="http://insecure.example/mcp", allow_loopback=True)

    loopback = AlphaXivConfig(api_key="x", endpoint="http://127.0.0.1:8765/mcp", allow_loopback=True)
    assert loopback.endpoint == "http://127.0.0.1:8765/mcp"
    parsed = parse_upload_instructions(
        "curl -X POST http://127.0.0.1:8765/upload -F file=@/tmp/a.pdf", allow_loopback=True
    )
    assert parsed.upload_url == "http://127.0.0.1:8765/upload"


def test_cross_host_redirect_is_rejected_without_following(tmp_path: Path, httpserver: HTTPServer) -> None:
    base = httpserver.url_for("/").rstrip("/")
    pdf = _pdf(tmp_path)
    httpserver.expect_request("/mcp/v1", method="POST").respond_with_response(
        Response("", status=302, headers={"Location": "https://evil.example/steal"})
    )
    adapter = AlphaXivAdapter(
        AlphaXivConfig(
            api_key="ax-secret",
            endpoint=f"{base}/mcp/v1",
            ai_disclosure=DISCLOSURE,
            allow_loopback=True,
        ),
        env={},
    )
    result = adapter.publish(pdf, dry_run=False, title="T", abstract="A", authors=["A"])
    assert result.status == "error"
    assert result.error is not None and "redirect" in result.error.lower()


def test_response_and_error_bodies_are_bounded(tmp_path: Path, httpserver: HTTPServer) -> None:
    base = httpserver.url_for("/").rstrip("/")
    pdf = _pdf(tmp_path)
    httpserver.expect_request("/mcp/huge", method="POST").respond_with_data(
        b"x" * (4 * 1024 * 1024 + 1), content_type="application/json"
    )
    huge = AlphaXivAdapter(
        AlphaXivConfig(
            api_key="ax-secret",
            endpoint=f"{base}/mcp/huge",
            ai_disclosure=DISCLOSURE,
            allow_loopback=True,
        ),
        env={},
    ).publish(pdf, dry_run=False, title="T", abstract="A", authors=["A"])
    assert huge.status == "error"
    assert huge.error is not None and "exceeded" in huge.error

    httpserver.expect_request("/mcp/error", method="POST").respond_with_data(
        b"e" * (32 * 1024 * 4), status=500, content_type="text/plain"
    )
    failed = AlphaXivAdapter(
        AlphaXivConfig(
            api_key="ax-secret",
            endpoint=f"{base}/mcp/error",
            ai_disclosure=DISCLOSURE,
            allow_loopback=True,
        ),
        env={},
    ).publish(pdf, dry_run=False, title="T", abstract="A", authors=["A"])
    assert failed.status == "error"
    assert failed.error is not None and failed.error.startswith("alphaXiv HTTP 500: ")
    assert len(failed.error) <= 400


def test_config_state_roundtrip(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        '# header\npaper:\n  title: T\npublication:\n  doi: "10.5281/zenodo.1"  # keep\n'
        '  journal: "J"\nkeywords:\n  - k\n',
        encoding="utf-8",
    )
    assert read_alphaxiv_config(config) == {}
    assert alphaxiv_new_version_of(config) is None
    assert update_alphaxiv_state(
        config,
        paper_url="https://www.alphaxiv.org/abs/2612.00001",
        paper_id="2612.00001",
        version="v1.0.0",
    )
    assert read_alphaxiv_config(config)["paper_id"] == "2612.00001"
    assert alphaxiv_new_version_of(config) == "https://www.alphaxiv.org/abs/2612.00001"
    assert "# keep" in config.read_text(encoding="utf-8")

    assert update_alphaxiv_state(
        config,
        paper_url="https://www.alphaxiv.org/abs/2612.00002",
        paper_id="2612.00002",
        version="v1.1.0",
    )
    text = config.read_text(encoding="utf-8")
    assert text.count("alphaxiv:") == 1
    assert 'paper_url: "https://www.alphaxiv.org/abs/2612.00002"' in text
    assert 'latest_version: "v1.1.0"' in text
    built = build_alphaxiv_config(config)
    assert built.new_version_of == "https://www.alphaxiv.org/abs/2612.00002"
