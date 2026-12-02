"""Independently reconstruct the exact declared Web writer bytes from held Stage data."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE
from infrastructure.rendering._web_mermaid_source import (
    WEB_MERMAID_RASTER_SUBDIR,
    WebMermaidSource,
    project_web_mermaid_figures,
    web_mermaid_sources,
)
from infrastructure.reporting.native_format_acceptance_evidence import _file

if TYPE_CHECKING:
    from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


def reconstruct_web_mermaid_writer(
    canonical: bytes,
    writer: ArtifactSnapshot,
    reader: SnapshotReader,
    *,
    original_project: Path,
    parsers: tuple[ArtifactSnapshot, bytes, bytes, tuple[str, str]] | None,
    producers: list[dict[str, Any]],
    pandoc_identity: tuple[str, str],
) -> list[dict[str, Any]]:
    """Join parser/producer data already authenticated by the actual same Stage.

    The exact Markdown and the full path, raw/configured Mermaid source, fresh
    production result and held PNG must agree. This does not admit native ink.
    """
    content = canonical.decode("utf-8")
    rasters = original_project / "output/figures/mermaid_inline" / WEB_MERMAID_RASTER_SUBDIR
    commands = [row for row in producers if Path(row["output_label"]).is_relative_to(rasters)]
    if parsers is None:
        if _MERMAID_BLOCK_RE.search(content) or commands or writer.content != canonical:
            raise ValueError("Web Mermaid writer changed or omitted its genuine parse/production cohort")
        return []
    held_source, first, second, actual_pandoc = parsers
    if held_source.content != canonical or actual_pandoc != pandoc_identity or not _MERMAID_BLOCK_RE.search(content):
        raise ValueError("Web Mermaid parser stdin or executable differs from the exact Web writer role")

    sources = web_mermaid_sources(content, first, second)
    by_path = {rasters / source.raster_uri.rsplit("/", 1)[1]: source for source in sources}
    replacements: dict[WebMermaidSource, str] = {}
    results = []
    used: set[Path] = set()
    project_relative = Path(writer.relative).parent.parent.parent
    for command in commands:
        original_path = Path(command["output_label"])
        source = by_path.get(original_path)
        if (
            source is None
            or original_path in used
            or command["role"] != "inline"
            or command["output_before"] is not None
        ):
            raise ValueError("Web Mermaid production does not bind a unique selected occurrence and fresh raster role")
        used.add(original_path)
        start, end = source.source_range
        source_match = _MERMAID_BLOCK_RE.fullmatch(content[start:end])
        raw = _file(command["raw_source"], reader)
        normalized = _file(command["normalized_source"], reader)
        if (
            source_match is None
            or raw.content != source_match.group("source").encode()
            or not normalized.content.endswith(b"\n")
            or sha256(normalized.content[:-1]).hexdigest() != source.normal_dsl_sha256
        ):
            raise ValueError("Web Mermaid production substituted its complete exact raw or normalized DSL")
        tool = _file(command["tool_artifacts"][0], reader).json_object()
        if tool["original_exit_code"] != 0:
            continue  # Same selected occurrence keeps every original source byte.
        output = _file(command["output"], reader)
        relative = (project_relative / original_path.relative_to(original_project)).as_posix()
        png = reader.read(relative)
        if png.content != output.content or not png.content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Web Mermaid raster differs from the fresh actual Stage producer output")
        replacements[source] = source.raster_uri
        results.append(
            {
                "ordinal": source.producer_ordinal,
                "range": list(source.source_range),
                "source_sha256": source.source_sha256,
                "raw_dsl_sha256": source.original_dsl_sha256,
                "normalized_dsl_sha256": source.normal_dsl_sha256,
                "raster_uri": source.raster_uri,
                "png": {"path": png.relative, "sha256": png.sha256},
            }
        )
    expected = project_web_mermaid_figures(content, first, second, replacements)
    if writer.content != expected.encode():
        raise ValueError("Web writer bytes differ from independently reconstructed exact Mermaid occurrences")
    return sorted(results, key=lambda row: row["ordinal"])
