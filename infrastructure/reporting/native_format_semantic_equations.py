"""Prove the default numbered-display transformation of a complete HTML edition."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from typing import Any

from infrastructure.reporting.native_format_content_contracts import SemanticContentContract

_Sources = tuple[tuple[str, bytes], ...]
CrossrefContext = tuple[_Sources, bytes]
_DEFINITION = re.compile(rb"(?m)^\$\$(\n[^\n]+\n)\$\$ \{#(eq:[A-Za-z0-9_-]+)\}$")
_REFERENCE = re.compile(rb"\[@(eq:[A-Za-z0-9_-]+)\]")


def owns_numbered_displays(artifact_id: str, sources: _Sources) -> bool:
    """Restrict the proof to literal manuscript HTML and its owned section."""
    return (
        artifact_id == "manuscript:html" or (artifact_id.startswith("section:") and artifact_id.endswith(":html"))
    ) and any(_DEFINITION.search(data) for path, data in sources if not path.endswith(".bib"))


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
    return [item for a in _arrays(blocks) for item in a if isinstance(item, dict) and item.get("t") == "Math"]


_THEOREM = re.compile(r"\\begin\{(definition|proposition|lemma|theorem|corollary)\}(.*?)\\end\{\1\}", re.S)
_DELIMITED = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)


def _math_conserved(expected: list[Any], selected: list[Any]) -> bool:
    """Account for math exposed by theorem conversion without admitting raw prose."""
    ordered = []
    for index, block in enumerate(expected):
        if block["t"] == "RawBlock" and block["c"][0] == "tex" and (match := _THEOREM.fullmatch(block["c"][1])):
            inner = match[2]
            expressions = [
                {"t": "Math", "c": [{"t": "InlineMath" if inline else "DisplayMath"}, (inline or display).strip()]}
                for inline, display in _DELIMITED.findall(inner)
            ]
            if len(expressions) != inner.count(r"\(") + inner.count(r"\["):
                return False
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
        if len(items) != 1:
            return False
        key = items[0]["citationId"]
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


def prove_numbered_displays(
    document: dict[str, Any],
    owned: _Sources,
    projected: SemanticContentContract,
    context: CrossrefContext,
) -> dict[str, str] | None:
    """Forward-derive whole equation paragraphs. Never remove a TeX suffix.

    The unfiltered AST and both contracts stay intact. Only after proving the
    entire transformation may the caller use this comparison copy. One source
    must own every numbered equation, including for a split section. Other
    source grammars keep the ordinary literal survival obligations.
    """
    from infrastructure.rendering._web_source_context import project_source_context_ast

    sources, raw = context
    manuscripts = tuple(row for row in owned if not row[0].endswith(".bib"))
    owners = [(path, data) for path, data in sources if b"{#eq:" in data]
    if len(owners) != 1 or owners[0] not in manuscripts:
        return {}
    index = None
    if projected.artifact_id == "manuscript:html":
        if sources != manuscripts:
            return None
    else:
        if manuscripts != (owners[0],):
            return None
        index = sources.index(owners[0])
    selection = project_source_context_ast(raw, tuple(data for _, data in sources), index)
    if hashlib.sha256(selection).hexdigest() != projected.ast_sha256:
        raise ValueError("numbered display belongs to a different semantic AST")
    complete = json.loads(raw)["blocks"]
    selected = json.loads(selection)["blocks"]
    blocks = document["blocks"]
    body = owners[0][1]
    definitions = [(tex.decode(), label.decode()) for tex, label in _DEFINITION.findall(body)]
    numbers = {label: str(i) for i, (_, label) in enumerate(definitions, 1)}
    references = _references(sources)
    local = _references(manuscripts)
    if (
        not numbers
        or len(numbers) != len(definitions)
        or len(numbers) != body.count(b"{#eq:")
        or set(local) != set(numbers)
        or set(references) != set(numbers)
        or _citations(blocks, selected, numbers) != local
        or _identifiers(blocks)
        or _links(blocks)
        or _identifiers(complete) != [[key, [], []] for key in numbers]
        or _links(complete) != _links_for(references, numbers)
        or _links(selected) != _links_for(local, numbers)
    ):
        return None

    expected = list(blocks)
    changes = {}
    positions = [
        i
        for i, block in enumerate(blocks)
        if block.get("t") == "Para"
        and any(node.get("t") == "Str" and node["c"].startswith("{#eq:") for node in block["c"])
    ]
    resolved = [
        i
        for i, block in enumerate(selected)
        if block.get("t") == "Para"
        and any(node.get("t") == "Span" and node["c"][0][0].startswith("eq:") for node in block["c"])
    ]
    if len(positions) != len(definitions) or len(resolved) != len(definitions):
        return None
    # Pandoc versions either preserve the delimiting line feeds or omit
    # exactly that pair. Choose once from the unfiltered parse. Retain all
    # authored TeX and require the same parser convention throughout.
    first_tex = definitions[0][0]
    without_delimiters = blocks[positions[0]]["c"][0] == _display(first_tex[1:-1])
    for i, j, (source_tex, label) in zip(positions, resolved, definitions, strict=True):
        tex = source_tex[1:-1] if without_delimiters else source_tex
        unfiltered = {"t": "Para", "c": [_display(tex), {"t": "Space"}, _str("{#" + label + "}")]}
        numbered = tex + r"\qquad{(" + numbers[label] + ")}"
        span = {"t": "Span", "c": [[label, [], []], [_display(numbered)]]}
        expected[i] = {"t": "Para", "c": [span]}
        if (
            i != j
            or blocks[i] != unfiltered
            or i == 0
            or i + 1 >= len(blocks)
            or blocks[i - 1]["t"] != "Para"
            or blocks[i + 1]["t"] != "Para"
            or selected[j - 1 : j + 2] != [blocks[i - 1], expected[i], blocks[i + 1]]
        ):
            return None
        changes[f"ast:blocks/{i}/c/0"] = numbered
    if not _math_conserved(expected, selected):
        return None
    document["blocks"] = expected
    return changes
