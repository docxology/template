"""Exact source identities for semantic Web Mermaid figure projection.

The caller retains custody of the complete Markdown and the two real Pandoc
parses of those same bytes. This module performs a pure selection/projection.
The caller also admits the generated PNG bytes before providing raster URIs.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from infrastructure.rendering._pdf_mermaid import (
    _MERMAID_BLOCK_RE,
    _normalise_mermaid_source,
    _source_hash,
    portable_mermaid_figure_markdown,
)

# This reader supports the renderer's complete-line triple-backtick syntax,
# including fenced Divs. Pandoc emits compound positions for prefixed blocks.
_POSITION = re.compile(r"([1-9][0-9]{0,8}):1-([1-9][0-9]{0,8}):1")
_MAX_SOURCE_BYTES = 32 * 1024 * 1024
_MAX_AST_BYTES = 64 * 1024 * 1024
_MAX_DIAGRAMS = 100
WEB_MERMAID_WRITER_RELATIVE = ".pipeline/web_mermaid_writer.md"
WEB_MERMAID_RASTER_SUBDIR = "web"


def web_mermaid_parser_arguments() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Use canonical Markdown and source-positioned Pandoc JSON over stdin."""
    return (
        ("-f", "markdown+tex_math_dollars+raw_tex+header_attributes", "-t", "json"),
        ("-f", "commonmark_x+sourcepos", "-t", "json"),
    )


@dataclass(frozen=True)
class WebMermaidSource:
    """One exact replacement range in the source passed to the HTML writer."""

    producer_ordinal: int
    source_range: tuple[int, int]  # Character offsets in the exact UTF-8 input.
    input_sha256: str
    source_sha256: str
    original_dsl_sha256: str
    normal_dsl_sha256: str
    raster_uri: str


@dataclass(frozen=True)
class _CodeBlock:
    identifier: str
    classes: tuple[str, ...]
    literal: str
    position: str | None

    def identity(self) -> tuple[str, tuple[str, ...], str]:
        return self.identifier, self.classes, self.literal


def _code_blocks(ast: bytes) -> tuple[_CodeBlock, ...]:
    if len(ast) > _MAX_AST_BYTES:
        raise ValueError("Web Mermaid Pandoc AST exceeds its source budget")
    try:
        document = json.loads(ast)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Web Mermaid requires a bounded real Pandoc document") from exc
    if (
        not isinstance(document, dict)
        or not document.get("pandoc-api-version")
        or not isinstance(document.get("blocks"), list)
    ):
        raise ValueError("Web Mermaid requires a bounded real Pandoc document")

    code = []
    pending = [document["blocks"]]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(reversed(node))
        elif isinstance(node, dict):
            body = node.get("c")
            if node.get("t") != "CodeBlock":
                pending.append(body)
                continue
            if not isinstance(body, list):
                raise ValueError("Malformed Pandoc CodeBlock")
            try:
                (identifier, classes, attributes), literal = body
                positions = [value for key, value in attributes if key == "data-pos"]
            except (ValueError, TypeError) as exc:
                raise ValueError("Malformed Pandoc CodeBlock") from exc
            if not isinstance(identifier, str) or not isinstance(literal, str) or not isinstance(classes, list):
                raise ValueError("Malformed Pandoc CodeBlock")
            if (
                any(not isinstance(item, str) for item in classes)
                or len(positions) > 1
                or any(not isinstance(value, str) for value in positions)
            ):
                raise ValueError("Malformed Pandoc CodeBlock attributes")
            code.append(_CodeBlock(identifier, tuple(classes), literal, positions[0] if positions else None))
    return tuple(code)


def _matched_sources(
    content: str, canonical_ast: bytes, positioned_ast: bytes
) -> tuple[tuple[WebMermaidSource, re.Match[str]], ...]:
    input_bytes = content.encode("utf-8")
    if len(input_bytes) > _MAX_SOURCE_BYTES or "\r" in content or content.startswith("\ufeff"):
        raise ValueError("Web Mermaid needs bounded normalized HTML writer source")

    canonical = tuple(block for block in _code_blocks(canonical_ast) if "mermaid" in block.classes)
    positioned = _code_blocks(positioned_ast)
    diagrams = tuple(block for block in positioned if "mermaid" in block.classes)
    if (
        len(diagrams) > _MAX_DIAGRAMS
        or [block.identity() for block in canonical] != [block.identity() for block in diagrams]
        or any(block.position is None for block in diagrams)
    ):
        raise ValueError("Source-positioned Pandoc changed the HTML Markdown Mermaid roster")
    if not diagrams:
        return ()

    lexical = {
        match.start(): (ordinal, match) for ordinal, match in enumerate(_MERMAID_BLOCK_RE.finditer(content), start=1)
    }
    line_offsets = [0, *(match.end() for match in re.finditer("\n", content)), len(content)]
    literal_spans = []
    for block in positioned:
        if "mermaid" not in block.classes and (span := _POSITION.fullmatch(block.position or "")):
            start, end = map(int, span.groups())
            if 0 < start < end <= len(line_offsets):
                literal_spans.append((line_offsets[start - 1], line_offsets[end - 1]))

    input_digest = sha256(input_bytes).hexdigest()
    selected = []
    previous_end = 0
    for block in diagrams:
        span = _POSITION.fullmatch(block.position or "")
        if span is None:
            continue
        start, end = map(int, span.groups())
        if not 0 < start < end <= len(line_offsets):
            raise ValueError("Pandoc Mermaid source position is outside its held Markdown")
        offset, after = line_offsets[start - 1], line_offsets[end - 1]
        candidate = lexical.get(offset)
        if candidate is None:
            continue
        producer_ordinal, match = candidate
        closing = match.end("source") + 3
        if closing > after or content[closing:after].strip():
            continue
        opening = content.find("\n", offset, closing)
        literal = content[opening + 1 : match.end("source")].removesuffix("\n")
        if (
            literal != block.literal
            or offset < previous_end
            or any(offset < upper and after > lower for lower, upper in literal_spans)
        ):
            raise ValueError("Pandoc Mermaid CodeBlock does not bind its exact source range")
        raw = match.group("source")
        normalized = _normalise_mermaid_source(raw.strip())
        if not normalized:
            continue
        end_replacement = match.end()
        name = f"inline_mermaid_{producer_ordinal:04d}_{_source_hash(normalized)}.png"
        selected.append(
            (
                WebMermaidSource(
                    producer_ordinal,
                    (offset, end_replacement),
                    input_digest,
                    sha256(content[offset:end_replacement].encode()).hexdigest(),
                    sha256(literal.encode()).hexdigest(),
                    sha256(normalized.encode()).hexdigest(),
                    f"../figures/mermaid_inline/{WEB_MERMAID_RASTER_SUBDIR}/{name}",
                ),
                match,
            )
        )
        previous_end = end_replacement
    return tuple(selected)


def web_mermaid_sources(content: str, canonical_ast: bytes, positioned_ast: bytes) -> tuple[WebMermaidSource, ...]:
    """Select true Mermaid CodeBlocks with exact original Markdown positions."""
    return tuple(source for source, _ in _matched_sources(content, canonical_ast, positioned_ast))


def project_web_mermaid_figures(
    content: str,
    canonical_ast: bytes,
    positioned_ast: bytes,
    raster_uris: Mapping[WebMermaidSource, str],
) -> str:
    """Project exact admitted source/raster pairs and retain source fallbacks."""
    pairs = _matched_sources(content, canonical_ast, positioned_ast)
    actual = {source: source.raster_uri for source, _ in pairs}
    if any(actual.get(source) != uri for source, uri in raster_uris.items()):
        raise ValueError("Web Mermaid raster URI does not bind an exact current source occurrence")

    parts: list[str] = []
    cursor = 0
    for source, match in pairs:
        if source not in raster_uris:
            continue
        start, end = source.source_range
        name = source.raster_uri.removeprefix("../figures/mermaid_inline/")
        parts.extend((content[cursor:start], portable_mermaid_figure_markdown(match, name)))
        cursor = end
    parts.append(content[cursor:])
    return "".join(parts)
