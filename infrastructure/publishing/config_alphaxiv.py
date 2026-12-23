"""Read and update the ``publication.alphaxiv`` config block."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from infrastructure.core.exceptions import MetadataError
from infrastructure.publishing.alphaxiv.models import ALPHAXIV_DEFAULT_ENDPOINT, AlphaXivConfig

_PUBLICATION_BLOCK_RE = re.compile(r"(^publication:\s*\n(?:[ \t]+[^\n]+\n)*)", re.MULTILINE)


def read_alphaxiv_config(config_path: Path) -> dict[str, Any]:
    """Return the ``publication.alphaxiv`` mapping from config.yaml, if any."""
    if not config_path.exists():
        return {}
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise MetadataError(f"Could not parse config.yaml: {exc}") from exc
    if not isinstance(data, dict):
        return {}
    publication = data.get("publication")
    if not isinstance(publication, dict):
        return {}
    section = publication.get("alphaxiv")
    return dict(section) if isinstance(section, dict) else {}


def alphaxiv_new_version_of(config_path: Path) -> str | None:
    """Return the prior alphaXiv paper URL/id to version from, if recorded."""
    section = read_alphaxiv_config(config_path)
    for key in ("paper_url", "new_version_of", "paper_id"):
        value = section.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        data = None
    if isinstance(data, dict):
        publication = data.get("publication")
        if isinstance(publication, dict):
            artifacts = publication.get("published_artifacts")
            if isinstance(artifacts, dict):
                value = artifacts.get("alphaxiv")
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return None


def build_alphaxiv_config(
    config_path: Path,
    *,
    api_key: str | None = None,
    endpoint: str | None = None,
    new_version_of: str | None = None,
    url_slug: str | None = None,
    title: str | None = None,
    abstract: str | None = None,
    authors: list[str] | tuple[str, ...] | None = None,
) -> AlphaXivConfig:
    """Build :class:`AlphaXivConfig` from config.yaml plus explicit overrides."""
    section = read_alphaxiv_config(config_path)
    disclosure = section.get("ai_disclosure")
    resolved_authors = authors
    if resolved_authors is None and isinstance(section.get("authors"), list):
        resolved_authors = [str(item) for item in section["authors"]]
    resolved_title = title if title is not None else section.get("title")
    resolved_abstract = abstract if abstract is not None else section.get("abstract")
    resolved_slug = url_slug if url_slug is not None else section.get("url_slug")
    resolved_version = new_version_of if new_version_of is not None else alphaxiv_new_version_of(config_path)
    return AlphaXivConfig(
        api_key=api_key or (section.get("api_key") if isinstance(section.get("api_key"), str) else None),
        endpoint=endpoint or str(section.get("endpoint") or ALPHAXIV_DEFAULT_ENDPOINT),
        ai_disclosure=dict(disclosure) if isinstance(disclosure, dict) else None,
        new_version_of=resolved_version,
        url_slug=str(resolved_slug) if resolved_slug else None,
        title=str(resolved_title) if resolved_title else None,
        abstract=str(resolved_abstract) if resolved_abstract else None,
        authors=tuple(resolved_authors) if resolved_authors is not None else None,
    )


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _format_field(indent: str, key: str, value: str) -> str:
    return f'{indent}{key}: "{_escape(value)}"\n'


def update_alphaxiv_state(
    config_path: Path,
    *,
    paper_url: str,
    paper_id: str | None = None,
    version: str | None = None,
    dry_run: bool = False,
) -> bool:
    """Record the published alphaXiv URL/id under ``publication.alphaxiv``.

    Preserves surrounding comments and unrelated keys. Returns True when the
    file content changes (or would change in dry-run mode).
    """
    normalized_url = paper_url.strip()
    if not normalized_url:
        raise MetadataError("alphaXiv paper_url must be non-empty")
    if not config_path.exists():
        raise MetadataError(f"Config file not found: {config_path}")
    original = config_path.read_text(encoding="utf-8")
    updated = _apply_alphaxiv_state_edit(
        original,
        paper_url=normalized_url,
        paper_id=paper_id.strip() if paper_id else None,
        version=version.strip() if version else None,
    )
    if updated == original:
        return False
    if dry_run:
        return True
    config_path.write_text(updated, encoding="utf-8")
    return True


def _apply_alphaxiv_state_edit(
    content: str,
    *,
    paper_url: str,
    paper_id: str | None,
    version: str | None,
) -> str:
    fields = [("paper_url", paper_url)]
    if paper_id:
        fields.append(("paper_id", paper_id))
    if version:
        fields.append(("latest_version", version))
    block_match = _PUBLICATION_BLOCK_RE.search(content)
    if not block_match:
        lines = ["publication:", "  alphaxiv:"]
        lines.extend(f'    {key}: "{value}"' for key, value in fields)
        suffix = "\n" + "\n".join(lines) + "\n"
        return content + ("" if content.endswith("\n") or not content else "\n") + suffix.lstrip("\n")

    block = block_match.group(1)
    block_lines = block.splitlines(keepends=True)
    nested_idx: int | None = None
    nested_indent = "  "
    for index, line in enumerate(block_lines):
        match = re.match(r"^([ \t]+)alphaxiv:\s*(?:#.*)?$", line.rstrip("\r\n"))
        if match:
            nested_idx = index
            nested_indent = match.group(1)
            break
    if nested_idx is not None:
        last_body = nested_idx
        for index in range(nested_idx + 1, len(block_lines)):
            raw = block_lines[index]
            stripped = raw.strip()
            if stripped and not stripped.startswith("#"):
                indent_len = len(raw) - len(raw.lstrip(" \t"))
                if indent_len <= len(nested_indent):
                    break
                last_body = index
        body = block_lines[nested_idx + 1 : last_body + 1]
        for key, value in fields:
            pattern = re.compile(rf"^([ \t]+){re.escape(key)}:\s*.*$")
            replaced = False
            for body_index, line in enumerate(body):
                match = pattern.match(line.rstrip("\r\n"))
                if match:
                    eol = "\n" if line.endswith("\n") else ""
                    body[body_index] = f'{match.group(1)}{key}: "{_escape(value)}"{eol}'
                    replaced = True
                    break
            if not replaced:
                body.append(f'{nested_indent}  {key}: "{_escape(value)}"\n')
        block_lines[nested_idx + 1 : last_body + 1] = body
        updated_block = "".join(block_lines)
        return content[: block_match.start(1)] + updated_block + content[block_match.end(1) :]

    indent = "  "
    for line in block.splitlines()[1:]:
        if line.strip() and not line.lstrip().startswith("#"):
            match = re.match(r"^(\s*)", line)
            if match:
                indent = match.group(1)
            break
    addition = f"{indent}alphaxiv:\n" + "".join(_format_field(indent + "  ", key, value) for key, value in fields)
    new_block = block if block.endswith("\n") else block + "\n"
    new_block += addition
    return content[: block_match.start(1)] + new_block + content[block_match.end(1) :]
