"""Derive visible heading numbers and navigation from the complete resolved Pandoc edition."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.rendering._web_source_context import project_source_context_ast, source_context_tokens
from infrastructure.reporting.release_readiness_snapshot import json_object_from_bytes


@dataclass(frozen=True)
class HTMLTextEdition:
    """Exact writer projection after original occurrence survival has been checked."""

    source_sha256: str
    page_sha256: str
    section: int | None
    headings: dict[str, tuple[str, bool]]
    note_numbers: tuple[int, ...] = ()

    def describe(self) -> dict[str, Any]:
        return {
            "source_sha256": self.source_sha256,
            "page_sha256": self.page_sha256,
            "section": self.section,
            "headings": {key: list(pair) for key, pair in self.headings.items()},
            **({"note_numbers": list(self.note_numbers)} if self.note_numbers else {}),
        }


def _note_count(node: Any, depth: int = 0) -> int:
    if depth > 64:
        raise ValueError("Source footnote nesting exceeds the text projection bound")
    if isinstance(node, list):
        return sum(_note_count(child, depth + 1) for child in node)
    if not isinstance(node, dict):
        return 0
    children = sum(_note_count(child, depth + 1) for child in node.values())
    if node.get("t") != "Note":
        return children
    if children:
        raise ValueError("Nested notes require a separate writer-order model")
    return 1


def resolve_text_edition(raw: bytes, bodies: tuple[bytes, ...], section: int | None, page: bytes) -> HTMLTextEdition:
    """Keep global numbering in a split page, with the TOC confined to the index."""
    if len(raw) > 32 * 1024 * 1024 or not 0 < len(bodies) <= 256:
        raise ValueError("resolved HTML edition exceeds its source budget")
    if project_source_context_ast(raw, bodies, section) != page:
        raise ValueError("resolved HTML edition belongs to a different source page")
    boundaries = {
        f"<!--{token}-->": ordinal if token.endswith("-start") else None
        for ordinal, pair in enumerate(source_context_tokens(bodies))
        for token in pair
    }
    active = None
    selected: list[dict[str, Any]] = []
    document = json_object_from_bytes(raw)
    headers = []
    for block in document["blocks"]:
        if block["t"] == "Header":
            level = block.get("c", [None])[0]
            if type(level) is not int or not 1 <= level <= 6:
                raise ValueError("resolved Source heading level is invalid")
            headers.append(level)
    # Pandoc numbers sections relative to the shallowest heading level in the
    # document. A manuscript whose first heading is level 2 ("## Abstract")
    # therefore starts at 1 (not 0.1), matching its actual HTML writer output.
    minimum_level = min(headers) if headers else 1
    numbers = [0] * 6
    headings = {}
    notes: list[int] = []
    count = 0
    has_notes = b'"Note"' in raw
    for block in document["blocks"]:
        kind, content = block["t"], block.get("c")
        if kind == "RawBlock" and content[0] == "html" and content[1].strip() in boundaries:
            active = boundaries[content[1].strip()]
            continue
        include = section is None or section == active
        if has_notes:
            following = count + _note_count(block)
            if include:
                notes.extend(range(count + 1, following + 1))
            count = following
        if kind == "Header":
            level, attributes, _ = content
            classes = attributes[1]
            number = ""
            if "unnumbered" not in classes:
                numbers[level - 1] += 1
                numbers[level:] = [0] * (6 - level)
                number = ".".join(map(str, numbers[minimum_level - 1 : level]))
            if include:
                toc = section is None and level <= 3 and "unlisted" not in classes
                headings[f"blocks/{len(selected)}"] = (number, toc)
        if include:
            selected.append(block)
    if selected != json_object_from_bytes(page)["blocks"]:
        raise ValueError("resolved Source heading roster differs from selected blocks")
    return HTMLTextEdition(
        hashlib.sha256(raw).hexdigest(), hashlib.sha256(page).hexdigest(), section, headings, tuple(notes)
    )


def skip_link_witness(dom: dict[str, Any]) -> dict[str, Any]:
    """Account separately for the writer's keyboard-only control, never body text."""
    rows = [(i, row) for i, row in enumerate(dom["text"]) if row.get("glyph_flow") == "skip-link"]
    if len(rows) != 1:
        raise ValueError("HTML writer needs exactly one accessible skip link")
    index, row = rows[0]
    control = dom.get("skip_link")
    if (
        index != 0
        or row["text"] != "Skip to main content"
        or row.get("hidden") is not False
        or not isinstance(control, dict)
        or control != {"target": "main-content", "keyboard": True, "unique": True}
        or not row["boxes"]
        or any(box[1] + box[3] > 0 for box in row["boxes"])
    ):
        raise ValueError("HTML skip link differs from the unfocused Source navigation control")
    return {"index": index, "control": control, "row_sha256": canonical_digest(row)}
