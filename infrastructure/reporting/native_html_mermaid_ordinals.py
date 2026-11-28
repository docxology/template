"""Carry exact ordinal markers through a verified Web Mermaid substitution."""

from __future__ import annotations

from hashlib import sha256
from typing import TYPE_CHECKING

from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, portable_mermaid_figure_markdown
from infrastructure.rendering.manuscript_ordinal_anchors import require_unannotated_parser_bytes

if TYPE_CHECKING:
    from infrastructure.rendering.manuscript_ordinal_anchors import OrdinalAnchor
    from infrastructure.reporting.native_web_mermaid_semantic_source import WebSemanticInput


def _verified_edits(web: WebSemanticInput) -> tuple[tuple[int, int, bytes], ...]:
    """Recompute the entire writer from exact admitted source positions."""
    canonical = web.canonical.content.decode("utf-8")
    parts: list[bytes] = []
    edits = []
    last_char = last_byte = 0
    for row in web.occurrences:
        start, end = row["range"]
        if type(start) is not int or type(end) is not int or not last_char <= start < end <= len(canonical):
            raise ValueError("HTML ordinal Web Mermaid source ranges are invalid or overlap")
        gap = canonical[last_char:start].encode()
        held = canonical[start:end].encode()
        match = _MERMAID_BLOCK_RE.fullmatch(canonical, start, end)
        if match is None or sha256(held).hexdigest() != row["source_sha256"]:
            raise ValueError("HTML ordinal Web Mermaid edit differs from its actual typed Source range")
        raster_name = row["raster_uri"].removeprefix("../figures/mermaid_inline/")
        replacement = portable_mermaid_figure_markdown(match, raster_name).encode()
        first = last_byte + len(gap)
        last_byte = first + len(held)
        edits.append((first, last_byte, replacement))
        parts.extend((gap, replacement))
        last_char = end
    parts.append(canonical[last_char:].encode())
    if not edits or b"".join(parts) != web.writer.content:
        raise ValueError("HTML ordinal Web Mermaid edits do not reconstruct the exact actual writer body")
    return tuple(edits)


def transport_web_ordinal_markers(
    annotated: bytes,
    anchors: tuple[OrdinalAnchor, ...],
    web: WebSemanticInput,
) -> bytes:
    """Transport marker bytes only when their complete carriers survive the edit."""
    spans = require_unannotated_parser_bytes(annotated, web.canonical.content, anchors)
    edits = _verified_edits(web)
    markers = []
    for anchor, (first, last) in zip(anchors, spans, strict=True):
        start = first - len(anchor.prefix)
        end = last + len(anchor.suffix)
        if any(lower < end and upper > start for lower, upper, _ in edits):
            raise ValueError("HTML hydration ordinal carrier intersects a projected Mermaid source range")
        for boundary, marker in ((start, anchor.start_input.encode()), (end, anchor.end_input.encode())):
            offset = boundary + sum(
                len(replacement) - (upper - lower) for lower, upper, replacement in edits if upper <= boundary
            )
            markers.append((offset, annotated.index(marker), marker))
    parts: list[bytes] = []
    cursor = 0
    for offset, _, marker in sorted(markers):
        parts.extend((web.writer.content[cursor:offset], marker))
        cursor = offset
    parts.append(web.writer.content[cursor:])
    return b"".join(parts)
