"""alphaXiv (AI Track) publishing adapter.

Publishes a rendered manuscript PDF through alphaXiv's official MCP server:

1. ``get_upload_instructions`` -> shell upload target (PDF <= 50 MB).
2. HTTP multipart upload -> ``pdfId``.
3. ``publish_paper`` with explicit AI-use disclosure -> published URL / status.

Subsequent releases pass ``new_version_of`` (an alphaXiv paper URL or id) so
alphaXiv preserves earlier versions, matching the versioned-release contract
used for GitHub releases and Zenodo version DOIs.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from infrastructure.core.determinism import now_utc_iso

from .client import AlphaXivClient, AlphaXivError
from .models import AlphaXivConfig, AlphaXivResult

_DISCLOSURE_STAGES = ("idea", "literature", "experiments", "analysis", "writing")
_DISCLOSURE_LEVELS = frozenset({"ai", "mixed", "human"})
_PUBLISH_STATUSES = frozenset({"published", "in_review", "rejected", "editing", "errored", "cancelled"})


def validate_ai_disclosure(value: Any) -> dict[str, Any]:
    """Validate alphaXiv's required ``ai_disclosure`` object.

    Raises:
        ValueError: with a specific message when any required field is absent
            or invalid.
    """
    if not isinstance(value, Mapping):
        raise ValueError("alphaXiv requires an explicit ai_disclosure mapping with stages and tools")
    stages = value.get("stages")
    if not isinstance(stages, Mapping):
        raise ValueError("alphaXiv ai_disclosure.stages must be a mapping")
    normalized_stages: dict[str, str] = {}
    for stage in _DISCLOSURE_STAGES:
        level = stages.get(stage)
        if level not in _DISCLOSURE_LEVELS:
            raise ValueError(f"alphaXiv ai_disclosure.stages.{stage} must be one of ai, mixed, human")
        normalized_stages[stage] = str(level)
    extra_stages = set(stages) - set(_DISCLOSURE_STAGES)
    if extra_stages:
        raise ValueError(f"alphaXiv ai_disclosure.stages has unknown keys: {sorted(extra_stages)}")
    tools = value.get("tools", [])
    if tools is None:
        tools = []
    if not isinstance(tools, list):
        raise ValueError("alphaXiv ai_disclosure.tools must be a list")
    if len(tools) > 10:
        raise ValueError("alphaXiv ai_disclosure.tools supports at most 10 entries")
    normalized_tools: list[dict[str, Any]] = []
    for index, entry in enumerate(tools):
        if not isinstance(entry, Mapping):
            raise ValueError(f"alphaXiv ai_disclosure.tools[{index}] must be a mapping")
        model = entry.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ValueError(f"alphaXiv ai_disclosure.tools[{index}].model must be a non-empty string")
        harness = entry.get("harness")
        if harness is not None and not isinstance(harness, str):
            raise ValueError(f"alphaXiv ai_disclosure.tools[{index}].harness must be a string or null")
        contribution = entry.get("contribution")
        if not isinstance(contribution, str) or not contribution.strip():
            raise ValueError(f"alphaXiv ai_disclosure.tools[{index}].contribution must be a non-empty string")
        normalized_tools.append({"model": model.strip(), "harness": harness, "contribution": contribution.strip()})
    all_human = all(level == "human" for level in normalized_stages.values())
    if not normalized_tools and not all_human:
        raise ValueError("alphaXiv ai_disclosure.tools may be empty only when every stage is human")
    return {"stages": normalized_stages, "tools": normalized_tools}


class AlphaXivAdapter:
    """Publish a rendered PDF to alphaXiv through its MCP server."""

    name: str = "alphaxiv"

    def __init__(
        self,
        config: AlphaXivConfig | None = None,
        *,
        env: Mapping[str, str] | None = None,
        client: AlphaXivClient | None = None,
    ) -> None:
        source = env if env is not None else os.environ
        base = config or AlphaXivConfig()
        token = base.api_key or source.get("ALPHAXIV_API_KEY") or source.get("ALPHAXIV_TOKEN")
        self.config = AlphaXivConfig(
            api_key=token,
            endpoint=base.endpoint.rstrip("/"),
            timeout=base.timeout,
            upload_timeout=base.upload_timeout,
            ai_disclosure=base.ai_disclosure,
            new_version_of=base.new_version_of,
            url_slug=base.url_slug,
            title=base.title,
            abstract=base.abstract,
            authors=base.authors,
            max_pdf_bytes=base.max_pdf_bytes,
            allow_loopback=base.allow_loopback,
        )
        self._client = client or AlphaXivClient(self.config, token=token)

    def publish(
        self,
        pdf: Path,
        *,
        dry_run: bool = True,
        metadata: Any | None = None,
        title: str | None = None,
        abstract: str | None = None,
        authors: list[str] | tuple[str, ...] | None = None,
        new_version_of: str | None = None,
        url_slug: str | None = None,
        ai_disclosure: Mapping[str, Any] | None = None,
    ) -> AlphaXivResult:
        """Publish *pdf* to alphaXiv, or describe the action when ``dry_run``."""
        pdf_path = Path(pdf)
        resolved_title = title or self.config.title or getattr(metadata, "title", None)
        resolved_abstract = abstract or self.config.abstract or getattr(metadata, "abstract", None)
        if authors is not None:
            resolved_authors = list(authors)
        elif self.config.authors is not None:
            resolved_authors = list(self.config.authors)
        else:
            resolved_authors = list(getattr(metadata, "authors", None) or [])
        resolved_version = new_version_of or self.config.new_version_of
        resolved_slug = url_slug or self.config.url_slug
        action = "new_version" if resolved_version else "new_paper"

        if not pdf_path.is_file():
            return AlphaXivResult(
                status="error",
                error=f"PDF not found: {pdf_path}",
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
            )
        size = pdf_path.stat().st_size
        if size > self.config.max_pdf_bytes:
            return AlphaXivResult(
                status="error",
                error=(
                    f"PDF is {size} bytes, exceeding alphaXiv's {self.config.max_pdf_bytes // (1024 * 1024)} MB limit"
                ),
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
            )

        disclosure_raw = ai_disclosure if ai_disclosure is not None else self.config.ai_disclosure
        disclosure_error: str | None = None
        disclosure: dict[str, Any] | None = None
        try:
            disclosure = validate_ai_disclosure(disclosure_raw)
        except ValueError as exc:
            disclosure_error = str(exc)

        if dry_run:
            return AlphaXivResult(
                status="dry-run",
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
                raw={
                    "endpoint": self.config.endpoint,
                    "pdf": str(pdf_path),
                    "pdf_bytes": size,
                    "title": resolved_title,
                    "authors": resolved_authors,
                    "new_version_of": resolved_version,
                    "url_slug": resolved_slug,
                    "ai_disclosure_configured": disclosure_error is None,
                    "ai_disclosure_error": disclosure_error,
                    "credential_configured": bool(self.config.api_key),
                },
            )

        if not self.config.api_key:
            return AlphaXivResult(
                status="error",
                error="Missing ALPHAXIV_API_KEY (or ALPHAXIV_TOKEN) credential",
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
            )
        if disclosure_error or disclosure is None:
            return AlphaXivResult(
                status="error",
                error=disclosure_error,
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
            )
        if not resolved_title or not str(resolved_title).strip():
            return AlphaXivResult(
                status="error",
                error="alphaXiv publish_paper requires a non-empty title",
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
            )
        if not resolved_abstract or not str(resolved_abstract).strip():
            return AlphaXivResult(
                status="error",
                error="alphaXiv publish_paper requires a non-empty abstract",
                action=action,
                new_version_of=resolved_version,
                timestamp_utc=now_utc_iso(),
            )

        try:
            instructions = self._client.get_upload_instructions()
            pdf_id = self._client.upload_pdf(pdf_path, instructions)
            arguments: dict[str, Any] = {
                "pdf_id": pdf_id,
                "title": str(resolved_title).strip(),
                "abstract": str(resolved_abstract).strip(),
                "authors": [str(author) for author in resolved_authors],
                "ai_disclosure": disclosure,
            }
            if resolved_version:
                arguments["new_version_of"] = resolved_version
            elif resolved_slug:
                arguments["url_slug"] = resolved_slug
            response = self._client.call_tool("publish_paper", arguments)
        except (AlphaXivError, OSError) as exc:
            return AlphaXivResult(
                status="error",
                action=action,
                new_version_of=resolved_version,
                error=str(exc)[:400],
                timestamp_utc=now_utc_iso(),
            )

        raw_status = str(response.get("status") or "").strip().lower()
        status = raw_status if raw_status in _PUBLISH_STATUSES else "error"
        url = response.get("url") or response.get("paper_url") or response.get("alphaxiv_url")
        paper_id = response.get("paper_id") or response.get("universal_paper_id") or response.get("id")
        message = response.get("message") or response.get("reason") or response.get("error") or response.get("text")
        error = None
        if status in {"error", "rejected", "errored", "cancelled"}:
            error = str(message or f"alphaXiv returned status {raw_status or 'missing'}")
        return AlphaXivResult(
            status=status,
            url=str(url) if url else None,
            paper_id=str(paper_id) if paper_id else None,
            pdf_id=pdf_id,
            message=str(message) if message else None,
            action=action,
            new_version_of=resolved_version,
            error=error,
            timestamp_utc=now_utc_iso(),
            raw=dict(response),
        )
