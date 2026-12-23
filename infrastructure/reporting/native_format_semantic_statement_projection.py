"""Bind typed statements to the same block in every held HTML source view."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import TYPE_CHECKING, Any

from infrastructure.rendering._web_source_context import project_source_context_ast, source_context_tokens
from infrastructure.reporting.native_format_semantic_print import raw_block
from infrastructure.reporting.native_format_semantic_statements import (
    parse_statement,
    statement_ordinal,
    statement_texts,
)

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_content_contracts import SemanticContentContract
    from infrastructure.reporting.native_format_semantic_equations import CrossrefContext
    from infrastructure.reporting.native_web_mermaid_comparison import WebComparison

_Sources = tuple[tuple[str, bytes], ...]


def _numbered(node: dict[str, Any]) -> bool:
    return node.get("t") == "Div" and "theorem-box" in node["c"][0][1]


def _box_count(value: Any) -> int:
    """A second copy inside a table, note or other container also counts."""
    if isinstance(value, list):
        return sum(_box_count(item) for item in value)
    if isinstance(value, dict):
        return int(_numbered(value)) + _box_count(value.get("c"))
    return 0


def _edition(resolved: bytes, bodies: tuple[bytes, ...], groups: list[list[str]], web: WebComparison | None) -> bool:
    """Verify global numbers and owners, even when inspecting a section without statements."""
    expected = [(owner, text) for owner, group in enumerate(groups) for text in group]
    originals = [parse_statement(text) for _, text in expected]
    blocks = json.loads(resolved)["blocks"]
    if _box_count(blocks) != len(expected):
        return False
    boundaries = {
        f"<!--{token}-->": (owner if token.endswith("-start") else None)
        for owner, pair in enumerate(source_context_tokens(bodies))
        for token in pair
    }
    ordinal = 0
    current = None
    if web is not None:
        authored = json.loads(web.authored)["blocks"]
        comparison = json.loads(web.comparison)["blocks"]
        if not web.occurrences or len(authored) != len(comparison):
            return False
        if len(blocks) != len(authored) and not (
            len(blocks) == len(authored) + 1
            and blocks[-1]["t"] == "Div"
            and blocks[-1]["c"][0][:2] == ["refs", ["references", "csl-bib-body", "hanging-indent"]]
        ):
            return False
    diagrams = 0
    for i, block in enumerate(blocks):
        marker = raw_block(block, "html")
        if marker in boundaries:
            current = boundaries[marker]
        if _numbered(block):
            ordinal += 1
            owner, text = expected[ordinal - 1]
            if current != owner or statement_ordinal(block["c"], originals) != ordinal:
                return False
            if web is not None and (raw_block(authored[i], "tex") != text or authored[i] != comparison[i]):
                return False
        elif web is not None and i < len(authored):
            source, compared = authored[i], comparison[i]
            if compared != source:
                if diagrams >= len(web.occurrences) or not _diagram(source, compared, block, web.occurrences[diagrams]):
                    return False
                diagrams += 1
            elif source["t"] != block["t"] or (source["t"] in {"Header", "RawBlock"} and source != block):
                return False
    return ordinal == len(expected) and (web is None or diagrams == len(web.occurrences))


def _diagram(
    raw: dict[str, Any], compared: dict[str, Any], projected: dict[str, Any], occurrence: dict[str, Any]
) -> bool:
    """Only an exact held Mermaid literal can become its admitted raster at this position."""
    # Authored range and normalized DSL custody are verified before these
    # comparisons by authored_mermaid_comparison on both launch and replay.
    if (
        raw["t"] != "CodeBlock"
        or "mermaid" not in raw["c"][0][1]
        or sha256(raw["c"][1].encode()).hexdigest() != occurrence["raw_dsl_sha256"]
        or compared["t"] != "Figure"
        or compared != projected
    ):
        return False
    body = compared["c"][2]
    if len(body) != 1 or body[0]["t"] != "Plain" or len(body[0]["c"]) != 1:
        return False
    image = body[0]["c"][0]
    return bool(image["t"] == "Image" and image["c"][2] == [occurrence["raster_uri"], ""])


def _selected(
    original: list[Any], projected: SemanticContentContract, expected: list[str], offset: int, *, bibliography: bool
) -> bool:
    """Compare typed positions, including copies, omissions and nested statement boxes."""
    actual = {
        row["source_id"]: row["statement_ordinal"] for row in projected.source_occurrences if "statement_ordinal" in row
    }
    ordered: dict[str, int] = {}
    top = [
        row
        for row in projected.source_occurrences
        if row["source_id"].startswith("ast:blocks/") and row["source_id"].count("/") == 1
    ]
    if len(top) != len(original) and not (bibliography and len(top) == len(original) + 1 and top[-1]["tag"] == "Div"):
        return False
    for i, node in enumerate(original):
        raw = raw_block(node, "tex")
        if raw and parse_statement(raw):
            if len(ordered) >= len(expected) or raw != expected[len(ordered)]:
                return False
            ordered[f"ast:blocks/{i}"] = offset + len(ordered) + 1
            if top[i]["tag"] != "Div":
                return False
        elif top[i]["tag"] != node["t"]:
            return False
        elif node["t"] == "Header":
            canonical = json.dumps(node, sort_keys=True, separators=(",", ":")).encode()
            if sha256(canonical).hexdigest() != top[i]["payload_sha256"]:
                return False
    return len(expected) == len(ordered) and ordered == actual


def prove_statement_projection(
    owned: _Sources,
    original_ast: bytes,
    projected: SemanticContentContract,
    context: CrossrefContext | None,
    comparison_ast: bytes | None,
    web: WebComparison | None,
) -> bool:
    """Join the actual pre-transform parse, authenticated comparison and resolved writer view."""
    manuscripts = tuple(row for row in owned if not row[0].endswith(".bib"))
    bibliographies = tuple(row for row in owned if row[0].endswith(".bib"))
    sources = context[0] if context is not None else manuscripts
    if projected.sources != tuple((p, sha256(data).hexdigest()) for p, data in (*sources, *bibliographies)):
        return False
    index = None
    if projected.artifact_id == "manuscript:html":
        if manuscripts != sources:
            return False
    else:
        if not projected.artifact_id.startswith("section:") or not projected.artifact_id.endswith(":html"):
            return False
        name = projected.artifact_id.removeprefix("section:").removesuffix(":html")
        if (
            len(manuscripts) != 1
            or manuscripts[0] not in sources
            or not (manuscripts[0][0] == name or manuscripts[0][0].endswith("/" + name))
        ):
            return False
        index = sources.index(manuscripts[0])
    groups = [statement_texts((row,)) for row in sources]
    original = json.loads(original_ast)["blocks"]
    if context is not None:
        bodies = tuple(data for _, data in sources)
        selected = project_source_context_ast(context[1], bodies, index)
        if sha256(selected).hexdigest() != projected.ast_sha256 or not _edition(context[1], bodies, groups, web):
            return False
        if web is not None:
            authored = json.loads(project_source_context_ast(web.authored, bodies, index))["blocks"]
            comparison = project_source_context_ast(web.comparison, bodies, index)
            if comparison_ast != comparison or len(original) != len(authored):
                return False
            for node, held in zip(original, authored, strict=True):
                if node["t"] != held["t"] or (node["t"] in {"RawBlock", "Header", "CodeBlock"} and node != held):
                    return False
            original = json.loads(comparison_ast)["blocks"]
    elif web is not None or index is not None:
        return False
    offset = sum(len(group) for group in groups[:index]) if index is not None else 0
    return _selected(
        original, projected, statement_texts(manuscripts), offset, bibliography=bool(bibliographies) and index is None
    )
