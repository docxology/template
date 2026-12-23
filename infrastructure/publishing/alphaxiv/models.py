"""Data models for the alphaXiv (AI Track) publishing adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ALPHAXIV_DEFAULT_ENDPOINT = "https://api.alphaxiv.org/mcp/v1"
ALPHAXIV_MCP_PROTOCOL_VERSION = "2025-11-25"
ALPHAXIV_MAX_PDF_BYTES = 50 * 1024 * 1024


@dataclass(frozen=True)
class AlphaXivConfig:
    """Configuration for an alphaXiv publication.

    ``api_key`` falls back to ``ALPHAXIV_API_KEY`` then ``ALPHAXIV_TOKEN`` in the
    environment. ``ai_disclosure`` is required for real submissions and must
    follow alphaXiv's ``publish_paper`` schema::

        {
          "stages": {"idea": "human", "literature": "mixed",
                     "experiments": "ai", "analysis": "mixed", "writing": "mixed"},
          "tools": [{"model": "gpt-5", "harness": "codex", "contribution": "..."}]
        }
    """

    api_key: str | None = None
    endpoint: str = ALPHAXIV_DEFAULT_ENDPOINT
    timeout: float = 60.0
    upload_timeout: float = 120.0
    ai_disclosure: dict[str, Any] | None = None
    new_version_of: str | None = None
    url_slug: str | None = None
    title: str | None = None
    abstract: str | None = None
    authors: tuple[str, ...] | None = None
    max_pdf_bytes: int = ALPHAXIV_MAX_PDF_BYTES


@dataclass(frozen=True)
class AlphaXivUploadInstructions:
    """Parsed shell-upload instructions returned by alphaXiv's MCP tool."""

    upload_url: str
    field_name: str = "file"
    fields: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    raw_body: bool = False
    content_type: str = "application/pdf"


@dataclass(frozen=True)
class AlphaXivResult:
    """Result of an alphaXiv publish attempt. Never raised — inspect fields."""

    status: str  # "published" | "in_review" | "rejected" | "dry-run" | "error" | ...
    url: str | None = None
    paper_id: str | None = None
    pdf_id: str | None = None
    message: str | None = None
    action: str = "new_paper"  # "new_paper" | "new_version"
    new_version_of: str | None = None
    error: str | None = None
    timestamp_utc: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """Return True only when alphaXiv reports the paper as published."""
        return self.status == "published"

    @property
    def pending(self) -> bool:
        """Return True when alphaXiv accepted the submission for asynchronous review."""
        return self.status == "in_review"
