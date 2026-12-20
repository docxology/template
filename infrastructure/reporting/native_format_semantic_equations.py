"""Prove the default numbered-display transformation of a complete HTML edition."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from typing import Any, TypedDict

from infrastructure.reporting.native_format_content_contracts import SemanticContentContract

_Sources = tuple[tuple[str, bytes], ...]
CrossrefContext = tuple[_Sources, bytes]
# Each delimiter pair surrounds a single formula. Retain the exact padding
# Pandoc sees and forbid a second dollar-delimited expression on that line.
_FORMULA = rb"(?:[^$\n\\]|\\[^\n])+"
_DEFINITION = re.compile(rb"(?m)^\$\$(\n" + _FORMULA + rb"\n| " + _FORMULA + rb" )\$\$ \{#(eq:[A-Za-z0-9_-]+)\}$")
_REFERENCE = re.compile(rb"\[@(eq:[A-Za-z0-9_-]+)\]")


def owns_numbered_displays(artifact_id: str, sources: _Sources) -> bool:
    """Restrict the proof to literal manuscript HTML and its owned section."""
    return (
        artifact_id == "manuscript:html" or (artifact_id.startswith("section:") and artifact_id.endswith(":html"))
    ) and any(
        _DEFINITION.search(data) or _REFERENCE.search(data) for path, data in sources if not path.endswith(".bib")
    )


class NumberedDisplay(TypedDict):
    """One proved display, keyed by its original (pre-crossref) Math occurrence."""

    projected_id: str
    label: str
    number: str
    tex: str


_Path = tuple[str | int, ...]


def _located_arrays(value: Any, path: _Path = ()) -> Iterator[tuple[_Path, list[Any]]]:
    if isinstance(value, list):
        yield path, value
        for index, child in enumerate(value):
            yield from _located_arrays(child, (*path, index))
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from _located_arrays(child, (*path, key))


def _arrays(value: Any) -> Iterator[list[Any]]:
    for _, array in _located_arrays(value):
        yield array


def _identifiers(blocks: list[Any]) -> list[list[Any]]:
    return [a for a in _arrays(blocks) if a and isinstance(a[0], str) and a[0].startswith("eq:")]


def _links(blocks: list[Any]) -> list[Any]:
    pairs = []
    for a in _arrays(blocks):
        for i, inline in enumerate(a):
            if isinstance(inline, dict) and inline.get("t") == "Link" and inline["c"][2][0].startswith("#eq:"):
                pairs.append(a[max(i - 1, 0) : i + 1])
    return pairs


def _math(blocks: list[Any]) -> list[Any]:
    # A paragraph can mix plain Math and numbered Math inside Spans. Walk
    # children at their actual inline positions, never direct children first.
    def visit(node: Any) -> Iterator[dict[str, Any]]:
        if isinstance(node, list):
            for child in node:
                yield from visit(child)
        elif isinstance(node, dict):
            if node.get("t") == "Math":
                yield node
            else:
                for child in node.values():
                    yield from visit(child)

    return list(visit(blocks))


_THEOREM = re.compile(r"\\begin\{(definition|proposition|lemma|theorem|corollary|hypothesis)\}(.*?)\\end\{\1\}", re.S)
_DELIMITED = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]|(?<![\\$])\$(?!\$)([^$\n]+?)(?<!\\)\$(?!\$)", re.S)


def _math_conserved(expected: list[Any], selected: list[Any]) -> bool:
    """Account for math exposed by theorem conversion without admitting raw prose."""
    ordered = []
    for index, block in enumerate(expected):
        if block["t"] == "RawBlock" and block["c"][0] == "tex" and (match := _THEOREM.fullmatch(block["c"][1])):
            inner = match[2]
            matches = _DELIMITED.findall(inner)
            if (
                sum(bool(inline) for inline, _, _ in matches) != inner.count(r"\(")
                or sum(bool(display) for _, display, _ in matches) != inner.count(r"\[")
                or 2 * sum(bool(dollar) for _, _, dollar in matches) != len(re.findall(r"(?<!\\)\$", inner))
            ):
                return False
            expressions = [
                {
                    "t": "Math",
                    "c": [{"t": "DisplayMath" if display else "InlineMath"}, (inline or display or dollar).strip()],
                }
                for inline, display, dollar in matches
            ]
            if expressions:
                if index >= len(selected) or selected[index]["t"] != "Div":
                    return False
                div = selected[index]
                if div["c"][0][1] != ["theorem-box", match[1]] or _math([div]) != expressions:
                    return False
                ordered.extend(expressions)
        else:
            ordered.extend(_math([block]))
    return ordered == _math(selected)


def _str(text: str) -> dict[str, str]:
    return {"t": "Str", "c": text}


def _display(tex: str) -> dict[str, Any]:
    return {"t": "Math", "c": [{"t": "DisplayMath"}, tex]}


def _references(sources: _Sources) -> list[str]:
    return [label.decode() for _, data in sources for label in _REFERENCE.findall(data)]


def _links_for(refs: list[str], numbers: dict[str, str]) -> list[Any]:
    return [
        [_str("eq.\u00a0"), {"t": "Link", "c": [["", [], []], [_str(numbers[key])], ["#" + key, ""]]}] for key in refs
    ]


def _same_citation(items: list[dict[str, Any]], projected: Any) -> bool:
    """Citeproc owns the display. The selected note has a global note index."""
    if not items or not isinstance(projected, dict) or projected.get("t") != "Cite":
        return False
    entries, display = projected["c"]
    if not display or len(entries) != len(items):
        return False
    for original, actual in zip(items, entries, strict=True):
        if type(actual.get("citationNoteNum")) is not int or actual != {
            **original,
            "citationNoteNum": actual["citationNoteNum"],
        }:
            return False
    return True


def _same_reference_positions(authored: list[Any], selected: list[Any], path: _Path, numbers: dict[str, str]) -> bool:
    """Check the same block, nested inline container and every slot in that container."""
    actual: Any = selected
    try:
        for part in path:
            actual = actual[part]
    except (IndexError, KeyError, TypeError):
        return False
    if not isinstance(actual, list):
        return False
    cursor = 0
    for node in authored:
        if node.get("t") != "Cite":
            if actual[cursor : cursor + 1] != [node]:
                return False
            cursor += 1
            continue
        items = node["c"][0]
        if not items or cursor >= len(actual):
            return False
        key = items[0]["citationId"]
        if not any(ref["citationId"].startswith(("eq:", "fig:", "sec:", "tbl:")) for ref in items):
            if not _same_citation(items, actual[cursor]):
                return False
            cursor += 1
            continue
        if len(items) != 1:
            return False
        pair = actual[cursor : cursor + 2]
        if key in numbers:
            if pair != _links_for([key], numbers)[0]:
                return False
        else:
            # A neighboring figure, section or table citation also occupies
            # two projected slots. Require the corresponding anchored pair.
            prefix = key.partition(":")[0]
            if (
                prefix not in {"fig", "sec", "tbl"}
                or len(pair) != 2
                or pair[0] != _str(prefix + ".\u00a0")
                or pair[1].get("t") != "Link"
                or pair[1]["c"][2] != ["#" + key, ""]
            ):
                return False
        cursor += 2
    return cursor == len(actual)


def _citations(blocks: list[Any], selected: list[Any], numbers: dict[str, str]) -> list[str] | None:
    refs: list[str] = []
    for path, a in _located_arrays(blocks):
        before = len(refs)
        for node in a:
            if not isinstance(node, dict) or node.get("t") != "Cite":
                continue
            items, display = node["c"]
            if not any(item["citationId"].startswith("eq:") for item in items):
                continue
            label = items[0]["citationId"]
            if (
                len(items) != 1
                or display != [_str("[@" + label + "]")]
                or items[0]["citationMode"] != {"t": "NormalCitation"}
                or items[0]["citationPrefix"]
                or items[0]["citationSuffix"]
            ):
                return None
            refs.append(label)
        if len(refs) != before and not _same_reference_positions(a, selected, path, numbers):
            return None
    return refs


def _span(tex: str, label: str, number: str) -> dict[str, Any]:
    return {"t": "Span", "c": [[label, [], []], [_display(tex + r"\qquad{(" + number + ")}")]]}


def _edition(sources: _Sources, complete: list[Any]) -> tuple[dict[str, str], dict[str, dict[str, Any]]] | None:
    """Verify every label, number, formula and reference inside its own source markers."""
    from infrastructure.rendering._web_source_context import source_context_tokens

    bodies = tuple(body for _, body in sources)
    definitions = [[(tex.decode(), key.decode()) for tex, key in _DEFINITION.findall(body)] for body in bodies]
    labels = [key for group in definitions for _, key in group]
    numbers = {key: str(i) for i, key in enumerate(labels, 1)}
    references = _references(sources)
    if (
        not numbers
        or len(numbers) != len(labels)
        or any(len(group) != body.count(b"{#eq:") for group, body in zip(definitions, bodies, strict=True))
        or not set(references) <= numbers.keys()
        or _identifiers(complete) != [[key, [], []] for key in labels]
        or _links(complete) != _links_for(references, numbers)
    ):
        return None

    # project_source_context_ast has already checked the entire ordered marker
    # roster. Numbering is edition-wide even when a section owns no references.
    boundaries = {
        f"<!--{token}-->": ordinal if token.endswith("-start") else None
        for ordinal, pair in enumerate(source_context_tokens(bodies))
        for token in pair
    }
    sections: list[list[Any]] = [[] for _ in sources]
    owner = None
    for block in complete:
        value = block.get("c")
        if block["t"] == "RawBlock" and value[0] == "html" and value[1].strip() in boundaries:
            owner = boundaries[value[1].strip()]
        elif owner is not None:
            sections[owner].append(block)

    spans: dict[str, dict[str, Any]] = {}
    trim: dict[str, bool] = {}
    for blocks, group, source in zip(sections, definitions, sources, strict=True):
        if _links(blocks) != _links_for(_references((source,)), numbers):
            return None
        actual = [
            node
            for block in blocks
            if block["t"] == "Para"
            for node in block["c"]
            if node["t"] == "Span" and node["c"][0][0].startswith("eq:")
        ]
        if len(actual) != len(group):
            return None
        for (tex, key), node in zip(group, actual, strict=True):
            # A writer can trim paired newlines differently from paired
            # spaces. Require one exact convention per layout throughout.
            padding = tex[0]
            if padding not in trim:
                trim[padding] = node == _span(tex[1:-1], key, numbers[key])
            body = tex[1:-1] if trim[padding] else tex
            if node != _span(body, key, numbers[key]):
                return None
            spans[key] = _display(body)
    return numbers, spans


def _project_paragraphs(
    blocks: list[Any], selected: list[Any], labels: list[str], numbers: dict[str, str], displays: dict[str, Any]
) -> tuple[list[Any], dict[str, NumberedDisplay]] | None:
    """Forward-derive the exact display triples, even amid prose and other displays."""
    expected = list(blocks)
    changes: dict[str, NumberedDisplay] = {}
    checked: set[int] = set()
    for i, block in enumerate(blocks):
        if block["t"] != "Para":
            continue
        nodes = block["c"]
        ends = [k for k, node in enumerate(nodes) if node["t"] == "Str" and node["c"].startswith("{#eq:")]
        if not ends:
            continue
        if i >= len(selected) or selected[i]["t"] != "Para":
            return None
        actual = [
            k for k, node in enumerate(selected[i]["c"]) if node["t"] == "Span" and node["c"][0][0].startswith("eq:")
        ]
        if len(ends) != len(actual):
            return None
        replaced: list[Any] = []
        start = 0
        for end, destination in zip(ends, actual, strict=True):
            if end < start + 2 or len(changes) >= len(labels):
                return None
            key = labels[len(changes)]
            if nodes[end - 2 : end + 1] != [displays[key], {"t": "Space"}, _str("{#" + key + "}")]:
                return None
            span = _span(displays[key]["c"][1], key, numbers[key])
            if selected[i]["c"][destination] != span:
                return None
            replaced.extend(nodes[start : end - 2])
            replaced.append(span)
            start = end + 1
            changes[f"ast:blocks/{i}/c/{end - 2}"] = {
                "projected_id": f"ast:blocks/{i}/c/{destination}/c/1/0",
                "label": key,
                "number": numbers[key],
                "tex": span["c"][1][0]["c"][1],
            }
        replaced.extend(nodes[start:])
        expected[i] = {"t": "Para", "c": replaced}
        # Crossref also rewrites citations in surrounding prose. Check every
        # slot after all adjacent display paragraphs have been derived.
        checked.update(j for j in range(max(0, i - 1), min(i + 2, len(blocks))) if blocks[j]["t"] == "Para")
    if len(changes) != len(labels):
        return None
    for i in checked:
        if (
            i >= len(selected)
            or selected[i]["t"] != "Para"
            or not _same_reference_positions(expected[i]["c"], selected, (i, "c"), numbers)
        ):
            return None
    return expected, changes


def prove_numbered_displays(
    document: dict[str, Any],
    owned: _Sources,
    projected: SemanticContentContract,
    context: CrossrefContext,
) -> dict[str, NumberedDisplay] | None:
    """Prove the full edition and the selected section before changing a comparison copy."""
    from infrastructure.rendering._web_source_context import project_source_context_ast

    sources, raw = context
    manuscripts = tuple(row for row in owned if not row[0].endswith(".bib"))
    if len({path for path, _ in sources}) != len(sources):
        return None
    index = None
    if projected.artifact_id == "manuscript:html":
        if sources != manuscripts:
            return None
    else:
        if len(manuscripts) != 1 or manuscripts[0] not in sources:
            return None
        index = sources.index(manuscripts[0])
        name = projected.artifact_id.removeprefix("section:").removesuffix(":html")
        if not (manuscripts[0][0] == name or manuscripts[0][0].endswith("/" + name)):
            return None
    selection = project_source_context_ast(raw, tuple(data for _, data in sources), index)
    if hashlib.sha256(selection).hexdigest() != projected.ast_sha256:
        raise ValueError("numbered display belongs to a different semantic AST")
    edition = _edition(sources, json.loads(raw)["blocks"])
    if edition is None:
        return None
    numbers, displays = edition
    selected = json.loads(selection)["blocks"]
    blocks = document["blocks"]
    labels = [key.decode() for _, data in manuscripts for _, key in _DEFINITION.findall(data)]
    local = _references(manuscripts)
    if (
        _identifiers(blocks)
        or _links(blocks)
        or _identifiers(selected) != [[key, [], []] for key in labels]
        or _links(selected) != _links_for(local, numbers)
    ):
        return None
    proof = _project_paragraphs(blocks, selected, labels, numbers, displays)
    if proof is None:
        return None
    expected, changes = proof
    if _citations(expected, selected, numbers) != local or not _math_conserved(expected, selected):
        return None
    document["blocks"] = expected
    return changes
