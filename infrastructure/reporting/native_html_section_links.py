"""Derive split-page links from the complete resolved AST and verify their edition."""

from __future__ import annotations

import hashlib
import posixpath
import re
import stat
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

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


def _targets(ast: bytes, deadline: float) -> set[str]:
    """Include incoming links from other sections, even on a page with no links."""
    pending = [(json_object_from_bytes(ast)["blocks"], 0)]
    names: set[str] = set()
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        if depth > 256 or count + len(pending) > 500_000:
            raise ValueError("section target AST exceeds its finite budget")
        if count % 2048 == 0:
            remaining_seconds(deadline)
        if isinstance(node, dict):
            if node.get("t") == "Link":
                target = node["c"][2][0]
                if target.startswith("#"):
                    names.update(_keys(target))
            pending.extend((part, depth + 1) for part in node.values())
        elif isinstance(node, list):
            pending.extend((part, depth + 1) for part in node)
    return names


def _owners(
    full_ast: bytes,
    bodies: tuple[bytes, ...],
    pages: tuple[NativeArtifact, ...],
    index: NativeArtifact,
    wanted: set[str],
    deadline: float,
) -> tuple[dict[str, NativeArtifact], dict[str, tuple[str, str | None]]]:
    """Assign typed IDs to exact source boundaries. Unframed generated refs belong to index."""
    tokens = source_context_tokens(bodies)
    markers = {f"<!--{token}-->": 2 * i + side for i, pair in enumerate(tokens) for side, token in enumerate(pair)}
    ids: dict[str, NativeArtifact] = {}
    elements: dict[str, tuple[str, str | None]] = {}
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
                    if tag == "Header":
                        elements[name] = (f"h{c[0]}", link_label(c[2]))
                    elif tag == "CodeBlock":
                        elements[name] = ("pre", c[1])
                    else:
                        elements[name] = ({"Image": "img", "Link": "a"}.get(tag, tag.lower()), None)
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
    return ids, elements


_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())


class _EditionDocument(_FragmentDocument):
    """Stay within the renderer's static relative-link and fragment model."""

    def __init__(self, text: str) -> None:
        self.unavailable: set[str] = set()
        self.parents: list[tuple[str, bool]] = []
        self.note_routes: dict[str, str | None] = {}
        self.note_bodies: set[str] = set()
        super().__init__(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "base" or any(sum(key == name for key, _ in attrs) > 1 for name in ("id", "name", "href")):
            raise ValueError("ambiguous edition URL or anchor")
        fields = dict(attrs)
        name = fields.get("id")
        suppressed = (
            bool(self.parents and self.parents[-1][1])
            or "hidden" in fields
            or "inert" in fields
            or (fields.get("aria-hidden") or "").strip().lower() == "true"
            or tag in ("template", "script", "style", "noscript", "meta", "head", "link")
        )
        if name and suppressed:
            self.unavailable.add(name)
        if name and tag == "a" and fields.get("role") == "doc-noteref":
            self.note_routes[name] = fields.get("href")
        if name and tag == "li" and self.parents and self.parents[-1][0] == "ol":
            self.note_bodies.add(name)
        if tag not in _VOID:
            if len(self.parents) >= 256:
                raise ValueError("section anchor ancestry exceeds its finite budget")
            self.parents.append((tag, suppressed))
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        super().handle_endtag(tag)
        for index in range(len(self.parents) - 1, -1, -1):
            if self.parents[index][0] == tag:
                del self.parents[index:]
                break

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # HTML ignores a terminal slash on nonvoid elements. Foreign content
        # such as a series of SVG paths uses genuine self-closing tags.
        foreign = tag in {"math", "svg"} or any(name in {"math", "svg"} for name, _ in self.parents)
        self.handle_starttag(tag, attrs)
        if foreign and tag not in _VOID:
            self.handle_endtag(tag)


def _verify_edition(
    contract: SemanticContentContract,
    roster: tuple[NativeArtifact, ...],
    reader: SnapshotReader,
    expected: dict[str, NativeArtifact],
    wanted: set[str],
    deadline: float,
    note_numbers: tuple[int, ...] = (),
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
        for number in note_numbers:
            if page.id == "manuscript:html":
                if (
                    f"fn{number}" not in document.note_bodies
                    or document.note_routes.get(f"fnref{number}") != f"#fn{number}"
                ):
                    raise ValueError("Combined HTML footnote is missing or redirected")
            elif page.id == contract.artifact_id:
                if document.note_routes.get(f"fnref{number}") != f"index.html#fn{number}":
                    raise ValueError("Split HTML footnote does not target its combined edition")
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


def _repository_links(
    contract: SemanticContentContract,
    page: NativeArtifact,
    sources: tuple[tuple[str, bytes], ...],
    reader: SnapshotReader,
    deadline: float,
) -> tuple[tuple[tuple[str, str, str, str], ...], dict[str, str]]:
    """Resolve repository files, public project roots and manuscript pages."""
    from yaml import safe_load

    from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES

    bindings: list[tuple[str, str, str, str]] = []
    manuscript_documents: dict[str, str] = {}
    repository = None
    documents = {name for name, _ in sources if name.endswith(".md")}
    for name in tuple(documents):
        parent, filename = posixpath.split(name)
        if parent.endswith("/output/manuscript"):
            authored = parent.removesuffix("/output/manuscript") + "/manuscript/" + filename
            if (reader.root / authored).is_file():
                documents.add(authored)
    parents = {posixpath.dirname(name) for name in documents}

    def candidate(parent: str, path: str) -> str | None:
        relative = posixpath.normpath(posixpath.join(parent, path))
        if relative == ".." or relative.startswith("../") or relative.startswith("/"):
            return None
        resolved = reader.root / relative
        return relative if resolved.is_file() or resolved.is_dir() else None

    for identity, href in contract.link_sources:
        remaining_seconds(deadline)
        parsed = urlsplit(href)
        if parsed.scheme or parsed.netloc or not parsed.path or parsed.path.startswith("/"):
            continue
        path = unquote(parsed.path, errors="strict")
        if path.startswith("/") or "\\" in path or "\x00" in path:
            raise ValueError("unsafe local manuscript link")
        if path.endswith(".html") or path.startswith("../figures/"):
            continue
        # The deployed page owns sibling assets, including generated results.
        # Prefer an authored counterpart only for a duplicate manuscript file.
        relative = candidate(posixpath.dirname(page.path), path)
        if relative is None:
            targets = {match for parent in parents if (match := candidate(parent, path)) is not None}
            for target_path in tuple(targets):
                directory, basename = posixpath.split(target_path)
                if directory.endswith("/output/manuscript"):
                    sibling = directory.removesuffix("/output/manuscript") + "/manuscript/" + basename
                    if sibling in targets:
                        targets.remove(target_path)
            if len(targets) > 1:
                raise ValueError("local manuscript file link lacks one unambiguous Source target")
            relative = targets.pop() if targets else candidate("", path)
            if relative is None:
                raise ValueError("local manuscript file link lacks one unambiguous Source target")
        is_directory = reader.public_path(relative).is_dir()
        if is_directory:
            # A project tree URL presents its landing document. Hold those
            # bytes separately from the directory's deployed URL and spelling.
            if not relative.startswith("projects/") or relative.removeprefix("projects/") not in PUBLIC_PROJECT_NAMES:
                raise ValueError("directory link must name a public project root")
            landing = relative + "/README.md"
            if not reader.public_path(landing).is_file():
                raise ValueError("public project directory link lacks a landing document")
            target = reader.read(landing)
        else:
            target = reader.read(relative)
        if relative in documents:
            # Rendered manuscript-to-manuscript links have split-page destinations.
            manuscript_documents[identity] = relative
            continue
        if repository is None:
            citation = safe_load(reader.read("CITATION.cff", max_bytes=1024 * 1024).content)
            url = citation.get("repository-code") if isinstance(citation, dict) else None
            if not isinstance(url, str) or not re.fullmatch(r"https://github[.]com/[\w.-]+/[\w.-]+/?", url):
                raise ValueError("local manuscript file link lacks a canonical repository")
            repository = url.rstrip("/")
        route = "tree" if is_directory else "blob"
        deployed = repository + f"/{route}/main/" + quote(relative, safe="/-._~")
        if is_directory and parsed.path.endswith("/"):
            deployed += "/"
        if parsed.query:
            deployed += "?" + parsed.query
        if parsed.fragment:
            deployed += "#" + parsed.fragment
        bindings.append((identity, deployed, target.relative, target.sha256))
    return tuple(bindings), manuscript_documents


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
    section = artifact.id.startswith("section:") and artifact.id.endswith(":html")
    if not section and artifact.id != "manuscript:html":
        return contract
    remaining_seconds(deadline)
    if len(full_ast) > 32 * 1024 * 1024 or len(sources) > _MAX_PAGES or contract.artifact_id != artifact.id:
        raise ValueError("invalid section source roster")
    from infrastructure.reporting.native_format_semantic_source import semantic_contract_ast

    repository_links, manuscript_documents = _repository_links(contract, artifact, sources, reader, deadline)
    contract = replace(contract, repository_links=repository_links)
    wanted = _targets(full_ast, deadline)
    split_notes = section and bool(contract.footnote_sources)
    if not wanted and not split_notes and not manuscript_documents:
        if section and any(target.startswith("#") for _, target in contract.link_sources):
            raise ValueError("section fragment has no complete source context")
        return contract
    fragments = {target: _keys(target) for _, target in contract.link_sources if section and target.startswith("#")}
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
        page_relative = (root / path).relative_to(manuscript)
        page = (
            index if is_transmission_bookend(page_relative) else by_id.get(f"section:{page_relative.as_posix()}:html")
        )
        if page is None:
            raise ValueError("section source has no declared edition member")
        pages.append(page)
    split = [page for page in pages if page != index]
    if len(set(split)) != len(split) or set(split) | {index} != set(roster):
        raise ValueError("section sources do not cover the exact declared edition")
    owners, elements = _owners(full_ast, tuple(body for _, body in sources), tuple(pages), index, wanted, deadline)
    destinations = tuple(
        (name, *elements[name]) for name, page in owners.items() if artifact == index or artifact == page
    )
    unresolved = tuple(
        f"unsupported section heading label at {name}"
        for name, tag, label in destinations
        if tag.startswith("h") and not label
    )
    contract = replace(contract, section_destinations=destinations, blockers=contract.blockers + unresolved)
    if not fragments and not split_notes and not manuscript_documents:
        return contract
    deployed = {}
    for target, keys in fragments.items():
        matches = [owners[key] for key in keys if key in owners]
        if len(matches) != 1:
            raise ValueError("missing or ambiguous source fragment owner")
        page = matches[0]
        prefix = "" if page == artifact else quote(Path(page.path).name, safe="-._~")
        deployed[target] = prefix + target
    page_by_source: dict[Path, NativeArtifact] = {}
    for (path, _), page in zip(sources, pages, strict=True):
        variants = {path}
        if "/output/manuscript/" in path:
            variants.add(path.replace("/output/manuscript/", "/manuscript/", 1))
        elif "/manuscript/" in path:
            variants.add(path.replace("/manuscript/", "/output/manuscript/", 1))
        for variant in variants:
            resolved = (root / variant).resolve()
            if resolved in page_by_source and page_by_source[resolved] != page:
                raise ValueError("local manuscript source resolves to two admitted pages")
            page_by_source[resolved] = page
    manuscript_links = []
    for identity, relative in manuscript_documents.items():
        target_page = page_by_source.get((root / relative).resolve())
        if target_page is None:
            raise ValueError("local manuscript link resolution lost its admitted page")
        manuscript_links.append((identity, quote(Path(target_page.path).name, safe="-._~")))
    links = tuple((identity, deployed[target]) for identity, target in contract.link_sources if target in deployed)
    links += tuple(manuscript_links)
    bound = replace(contract, section_links=links)
    note_numbers: tuple[int, ...] = ()
    if split_notes:
        from infrastructure.reporting.native_format_html_text_edition import resolve_text_edition

        if Path(index.path).name != "index.html":
            raise ValueError("Split footnotes require the canonical combined edition")
        note_numbers = resolve_text_edition(
            full_ast, tuple(body for _, body in sources), pages.index(artifact), owned
        ).note_numbers
        if len(note_numbers) != len(bound.footnote_sources):
            raise ValueError("Section lost one or more original footnotes")
        for number in note_numbers:
            for name, owner in ((f"fn{number}", index), (f"fnref{number}", artifact)):
                if name in owners:
                    raise ValueError("Authored fragment collides with a generated note")
                wanted.add(name)
                owners[name] = owner
    edition = _verify_edition(bound, roster, reader, owners, wanted, deadline, note_numbers)
    if split_notes:
        notes = tuple(
            {**note, "edition_ordinal": number, "index_edition_sha256": edition}
            for note, number in zip(bound.footnote_sources, note_numbers, strict=True)
        )
        bound = replace(bound, footnote_sources=notes)
    return replace(bound, section_edition_sha256=edition)


def _routes(contract: SemanticContentContract) -> dict[str, str]:
    # Web links retain their Pandoc spelling. Select only destinations from
    # this page's own AST so navigation, thumbnails and backlinks stay separate.
    routes = {key: href for key, href in contract.link_sources if href.lower().startswith(("https://", "http://"))}
    routes.update(contract.section_links)
    routes.update((key, target) for key, target, _, _ in contract.repository_links)
    return routes


def _selected_links(contract: SemanticContentContract, observed: list[str]) -> tuple[list[tuple[str, str]], list[int]]:
    routes = _routes(contract)
    sections = dict(contract.section_links)
    fragments = {target[1:] for key, target in contract.link_sources if key in sections}
    destinations = set(routes.values())

    def selected(href: str) -> bool:
        return href in destinations or href.partition("#")[2] in fragments

    expected = [
        (key, routes.get(key, target)) for key, target in contract.link_sources if selected(routes.get(key, target))
    ]
    return expected, [index for index, href in enumerate(observed) if selected(href)]


def _exact_routes(contract: SemanticContentContract, observed: list[str]) -> bool:
    ordered, indices = _selected_links(contract, observed)
    return [target for _, target in ordered] == [observed[i] for i in indices]


def inspect_section_links(contract: SemanticContentContract, observed: list[str]) -> list[dict[str, str]]:
    """Check the exact ordered destinations, including repeated occurrences."""
    routes = _routes(contract)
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
        elif tag == "Quoted":
            kind, children = node["c"]
            pair = {"DoubleQuote": "“”", "SingleQuote": "‘’"}.get(kind["t"])
            inner = link_label(children, depth + 1)
            if pair is None or inner is None:
                return None
            parts.extend((pair[0], inner, pair[1]))
        elif tag in ("Emph", "Strong", "SmallCaps", "Underline", "Strikeout", "Span", "Superscript", "Subscript"):
            child = link_label(node["c"][1] if tag == "Span" else node["c"], depth + 1)
            if child is None:
                return None
            parts.append(child)
        else:
            return None
    return "".join(parts)


def inspect_destinations(contract: SemanticContentContract, dom: dict[str, Any]) -> list[dict[str, str]]:
    """Recheck every referenced ID on its receiving page in each actual viewport."""
    from infrastructure.reporting.native_format_browser_structure import _box_findings

    if not contract.section_destinations:
        return []
    rows = dom.get("fragment_destinations")
    if not isinstance(rows, list) or len(rows) > 32768:
        raise ValueError("browser omitted the bounded destination census")
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError("invalid browser destination observation")
        by_id.setdefault(row["id"], []).append(row)
    findings = []
    headings = [name for name, tag, _ in contract.section_destinations if tag.startswith("h")]
    selected = set(headings)
    if [row["id"] for row in rows if row["id"] in selected] != headings:
        findings.append({"code": "html.link.heading-order", "source_id": contract.artifact_id})
    for name, tag, label in contract.section_destinations:
        hits = by_id.get(name, [])
        if (
            len(hits) != 1
            or (
                hits[0].get("tag") != tag
                and not (tag == "pre" and hits[0].get("tag") == "div" and hits[0].get("highlighted") is True)
            )
            or hits[0].get("available") is not True
            or any(type(hits[0].get(flag)) is not bool for flag in ("hidden", "clipped"))
        ):
            findings.append({"code": "html.link.destination", "source_id": name})
            continue
        if label is not None:
            actual = hits[0].get("content")
            if not isinstance(actual, str) or (actual != label if tag == "pre" else actual.split() != label.split()):
                findings.append({"code": "html.link.destination-text", "source_id": name})
        findings.extend(_box_findings(hits[0], dom, "link.destination", name))
    return findings


def link_placements(contract: SemanticContentContract, dom: dict[str, Any], required: set[int]) -> list[dict[str, str]]:
    """Check the native link's actual text, visible area and interactive state."""
    from infrastructure.reporting.native_format_browser_structure import _box_findings

    routes = _routes(contract)
    if not routes:
        return []
    findings = []
    links = dom["links"]
    placements = dom.get("link_placements")
    if not isinstance(placements, list) or len(placements) != len(links):
        raise ValueError("browser omitted the native link geometry census")
    labels = dict(contract.link_labels)
    expected, positions = _selected_links(contract, links)
    actual = [(links[i], placements[i]) for i in positions]
    if [item[1] for item in expected] != [item[0] for item in actual]:
        return [{"code": "html.link.placement-order"}]
    previous = -1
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
        # The browser omits whitespace-only nodes. Bind the remaining nodes in
        # order to the label whose geometry and interactive state were checked.
        indexed = "".join(dom["text"][i]["text"] for i in indices)
        if (
            not label
            or not isinstance(text, str)
            or (text != label and re.sub(r" *[\t\r\n\f][ \t\r\n\f]*", " ", text) != label)
            or not indices
            or indices[0] <= previous
            or any(left >= right for left, right in zip(indices, indices[1:]))
            or "".join(indexed.split()) != "".join(text.split())
            or observed.get("interactive") is not True
        ):
            findings.append({"code": "html.link.label", "source_id": identity})
        findings.extend(_box_findings(observed, dom, "link", identity))
        required.update(indices)
        if indices:
            previous = indices[-1]
    return findings
