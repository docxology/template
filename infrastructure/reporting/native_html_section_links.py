"""Derive split-page links from the complete resolved AST and verify their edition."""

from __future__ import annotations

import hashlib
import re
import stat
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.rendering._web_postprocess import _FRAGMENT_URL_SAFE, _FragmentDocument
from infrastructure.rendering._web_source_context import source_context_tokens
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact, native_artifact_contract
from infrastructure.reporting.native_format_content_contracts import SemanticContentContract
from infrastructure.reporting.native_format_html_source_metadata import remaining_seconds
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes
from infrastructure.transmission.transmission_bookends import is_transmission_bookend
from infrastructure.validation.output.render_formats import render_config_manuscript_dir

_MAX_EDITION_BYTES = 32 * 1024 * 1024
_MAX_PAGES = 256
_ATTR_FIRST = frozenset({"Div", "Figure", "Table", "CodeBlock", "Code", "Span", "Link", "Image"})


def _keys(target: str) -> tuple[str, ...]:
    fragment = quote(target[1:], safe=_FRAGMENT_URL_SAFE)
    if not fragment or re.search(r"%(?![0-9a-fA-F]{2})", fragment):
        raise ValueError("missing or malformed section fragment")
    decoded = unquote(fragment, errors="strict")
    if decoded.lower() == "top" or any(ord(c) < 32 for c in decoded):
        raise ValueError("ambiguous or unsupported section fragment")
    return tuple(dict.fromkeys((fragment, decoded)))


def _owners(
    full_ast: bytes,
    bodies: tuple[bytes, ...],
    pages: tuple[NativeArtifact, ...],
    index: NativeArtifact,
    wanted: set[str],
    deadline: float,
) -> dict[str, NativeArtifact]:
    """Assign typed IDs to exact source boundaries. Unframed generated refs belong to index."""
    tokens = source_context_tokens(bodies)
    markers = {f"<!--{token}-->": 2 * i + side for i, pair in enumerate(tokens) for side, token in enumerate(pair)}
    ids: dict[str, NativeArtifact] = {}
    owner = index
    nodes = 0

    def walk(value: Any, depth: int) -> None:
        nonlocal nodes
        nodes += 1
        if depth > 256 or nodes > 500_000:
            raise ValueError("section anchor AST exceeds its finite budget")
        if nodes % 2048 == 0:
            remaining_seconds(deadline)
        if isinstance(value, list):
            for child in value:
                walk(child, depth + 1)
        elif isinstance(value, dict):
            tag = value.get("t")
            if tag == "Header" or tag in _ATTR_FIRST:
                c = value.get("c")
                pos = 1 if tag == "Header" else 0
                if not isinstance(c, list) or len(c) <= pos or not isinstance(c[pos], list) or len(c[pos]) != 3:
                    raise ValueError("malformed source anchor")
                name = c[pos][0]
                if not isinstance(name, str):
                    raise ValueError("malformed source identifier")
                if name in wanted:
                    if name in ids:
                        raise ValueError("duplicate source anchor")
                    ids[name] = owner
            for child in value.values():
                walk(child, depth + 1)

    cursor = 0
    for block in json_object_from_bytes(full_ast)["blocks"]:
        raw = block.get("c")
        if block.get("t") == "RawBlock" and isinstance(raw, list) and len(raw) == 2 and raw[0] == "html":
            marker = markers.get(raw[1].strip())
            if marker is not None:
                if marker != cursor:
                    raise ValueError("out-of-order source anchor boundaries")
                owner = index if cursor % 2 else pages[cursor // 2]
                cursor += 1
                continue
        walk(block, 0)
    if cursor != len(markers):
        raise ValueError("missing source anchor boundaries")
    return ids


class _EditionDocument(_FragmentDocument):
    """Stay within the renderer's static relative-link and fragment model."""

    def __init__(self, text: str) -> None:
        self.unavailable: set[str] = set()
        super().__init__(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "base" or any(sum(key == name for key, _ in attrs) > 1 for name in ("id", "name", "href")):
            raise ValueError("ambiguous edition URL or anchor")
        fields = dict(attrs)
        name = fields.get("id")
        if name and (
            "hidden" in fields
            or "inert" in fields
            or (fields.get("aria-hidden") or "").lower() == "true"
            or tag in ("template", "script", "style", "noscript", "meta", "head", "link")
        ):
            self.unavailable.add(name)
        super().handle_starttag(tag, attrs)

    handle_startendtag = handle_starttag


def _verify_edition(
    contract: SemanticContentContract,
    roster: tuple[NativeArtifact, ...],
    reader: SnapshotReader,
    expected: dict[str, NativeArtifact],
    wanted: set[str],
    deadline: float,
) -> str:
    """Physical pages corroborate the AST. They never nominate a destination."""
    remaining = _MAX_EDITION_BYTES
    bindings = []
    for page in roster:
        remaining_seconds(deadline)
        path = reader.public_path(page.path)
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("section edition member must be a single regular file")
        held = reader.read(page.path, max_bytes=remaining)
        remaining -= len(held.content)
        document = _EditionDocument(held.content.decode("utf-8"))
        if page.id == contract.artifact_id and not _exact_routes(contract, [href for _, _, href in document.anchors]):
            raise ValueError("physical section routes differ from the admitted source")
        for name in wanted:
            count = document.identifiers[name]
            required = name in expected and (page.id == "manuscript:html" or page == expected[name])
            if count != int(required) or document.named_anchors[name] or name in document.unavailable:
                raise ValueError("missing, ambiguous or misplaced edition anchor")
        for observed in (before, reader.public_path(page.path).lstat()):
            if observed.st_nlink != 1 or held.identity != (
                observed.st_ino,
                observed.st_size,
                observed.st_mtime_ns,
                observed.st_ctime_ns,
            ):
                raise ValueError("changed section edition member")
        bindings.append([page.id, held.relative, held.sha256])
    remaining_seconds(deadline)
    return canonical_digest(bindings)


def bind_section_links(
    contract: SemanticContentContract,
    artifact: NativeArtifact,
    scope: str,
    sources: tuple[tuple[str, bytes], ...],
    full_ast: bytes,
    reader: SnapshotReader,
    *,
    deadline: float,
) -> SemanticContentContract:
    """Retain original links separately from deployment expectations for split HTML."""
    if not (artifact.id.startswith("section:") and artifact.id.endswith(":html")):
        return contract
    remaining_seconds(deadline)
    fragments = {target: _keys(target) for _, target in contract.link_sources if target.startswith("#")}
    if not fragments:
        return contract
    if len(full_ast) > 32 * 1024 * 1024 or len(sources) > _MAX_PAGES or contract.artifact_id != artifact.id:
        raise ValueError("invalid section source roster")
    from infrastructure.reporting.native_format_semantic_source import semantic_contract_ast

    root = reader.root
    owned = semantic_contract_ast(root, scope, artifact, sources, full_ast)
    if hashlib.sha256(owned).hexdigest() != contract.ast_sha256:
        raise ValueError("section link contract belongs to a different AST")
    roster = tuple(item for item in native_artifact_contract(root, scope, ("html",), reader) if item.format == "html")
    by_id = {item.id: item for item in roster}
    if by_id.get(artifact.id) != artifact or len(roster) > _MAX_PAGES:
        raise ValueError("section link page differs from its source-owned edition")
    index = by_id["manuscript:html"]
    manuscript = render_config_manuscript_dir(root / "projects" / scope)
    pages = []
    for path, body in sources:
        if reader.read(path).content != body:
            raise ValueError("section source bytes changed")
        relative = (root / path).relative_to(manuscript)
        page = index if is_transmission_bookend(relative) else by_id.get(f"section:{relative.as_posix()}:html")
        if page is None:
            raise ValueError("section source has no declared edition member")
        pages.append(page)
    split = [page for page in pages if page != index]
    if len(set(split)) != len(split) or set(split) | {index} != set(roster):
        raise ValueError("section sources do not cover the exact declared edition")
    wanted = {name for keys in fragments.values() for name in keys}
    owners = _owners(full_ast, tuple(body for _, body in sources), tuple(pages), index, wanted, deadline)
    deployed = {}
    for target, keys in fragments.items():
        matches = [owners[key] for key in keys if key in owners]
        if len(matches) != 1:
            raise ValueError("missing or ambiguous source fragment owner")
        page = matches[0]
        prefix = "" if page == artifact else quote(Path(page.path).name, safe="-._~")
        deployed[target] = prefix + target
    links = tuple((identity, deployed[target]) for identity, target in contract.link_sources if target in deployed)
    bound = replace(contract, section_links=links)
    edition = _verify_edition(bound, roster, reader, owners, wanted, deadline)
    return replace(bound, section_edition_sha256=edition)


def _exact_routes(contract: SemanticContentContract, observed: list[str]) -> bool:
    routes = dict(contract.section_links)
    fragments = {target[1:] for key, target in contract.link_sources if key in routes}
    selected = [
        routes.get(key, target) for key, target in contract.link_sources if target.partition("#")[2] in fragments
    ]
    return selected == [href for href in observed if href.partition("#")[2] in fragments]


def inspect_section_links(contract: SemanticContentContract, observed: list[str]) -> list[dict[str, str]]:
    """Check the exact ordered split destinations, including repeated occurrences."""
    routes = dict(contract.section_links)
    expected = [(key, routes.get(key, target)) for key, target in contract.link_sources]
    seen = set(observed)
    findings = [{"code": "html.link.source", "source_id": key} for key, href in expected if href not in seen]
    if routes and not _exact_routes(contract, observed):
        findings.append({"code": "html.link.section-order", "source_id": contract.artifact_id})
    return findings


def link_label(nodes: list[Any], depth: int = 0) -> str | None:
    """Project only explicit, text-bearing link labels from the parsed inlines."""
    if depth > 64:
        raise ValueError("section link label exceeds the inline depth budget")
    parts = []
    for node in nodes:
        tag = node["t"]
        if tag == "Str":
            parts.append(node["c"])
        elif tag in ("Space", "SoftBreak"):
            parts.append(" ")
        elif tag == "Code":
            parts.append(node["c"][1])
        elif tag in ("Emph", "Strong", "SmallCaps", "Underline", "Strikeout", "Span", "Superscript", "Subscript"):
            child = link_label(node["c"][1] if tag == "Span" else node["c"], depth + 1)
            if child is None:
                return None
            parts.append(child)
        else:
            return None
    return "".join(parts)


def link_placements(contract: SemanticContentContract, dom: dict[str, Any], required: set[int]) -> list[dict[str, str]]:
    """Check the native link's actual text, visible area and interactive state."""
    from infrastructure.reporting.native_format_browser_structure import _box_findings

    if not contract.section_links:
        return []
    findings = []
    links = dom["links"]
    placements = dom.get("link_placements")
    if not isinstance(placements, list) or len(placements) != len(links):
        raise ValueError("browser omitted the native link geometry census")
    routes = dict(contract.section_links)
    labels = dict(contract.link_labels)
    selected = {target[1:] for key, target in contract.link_sources if key in routes}
    expected = [
        (key, routes.get(key, target)) for key, target in contract.link_sources if target.partition("#")[2] in selected
    ]
    actual = [(href, row) for href, row in zip(links, placements, strict=True) if href.partition("#")[2] in selected]
    if [item[1] for item in expected] != [item[0] for item in actual]:
        return [{"code": "html.link.placement-order"}]
    for (identity, target), (href, observed) in zip(expected, actual, strict=True):
        if identity not in routes:
            continue
        if not isinstance(observed, dict) or observed.get("href") != target or href != target:
            raise ValueError("browser link geometry belongs to another target")
        indices = observed.get("text_indices")
        if not isinstance(indices, list) or any(type(i) is not int or not 0 <= i < len(dom["text"]) for i in indices):
            raise ValueError("browser link omitted its text occurrence census")
        label = labels.get(identity)
        text = observed.get("text")
        if (
            not label
            or not isinstance(text, str)
            or re.sub(r"[ \t\r\n\f]+", " ", text) != label
            or not indices
            or observed.get("interactive") is not True
        ):
            findings.append({"code": "html.link.label", "source_id": identity})
        findings.extend(_box_findings(observed, dom, "link", identity))
        required.update(indices)
    return findings
