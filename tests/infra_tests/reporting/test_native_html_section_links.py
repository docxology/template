"""Exercise immutable split-page membership and source-derived reference routing."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from infrastructure.rendering._web_source_context import source_context_tokens
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_content_contracts import (
    SemanticContentContract,
    semantic_content_contract_from_ast,
)
from infrastructure.reporting.native_format_semantic_source import semantic_contract_ast
from infrastructure.reporting.native_html_section_links import bind_section_links, inspect_section_links
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

SCOPE = "templates/template_data_descriptor"
PROJECT = f"projects/{SCOPE}"
WEB = PROJECT + "/output/web"
PAGE = NativeArtifact("section:02_data.md:html", "html", WEB + "/manuscript__02_data.html")
OTHER = "manuscript__05_quality.html"
SOURCES = (
    (PROJECT + "/manuscript/02_data.md", b"# Data {#sec:data}\n\nSee [@sec:quality]."),
    (PROJECT + "/manuscript/05_quality.md", b"# Quality {#sec:quality}"),
)
QUALITY = '<h1 id="sec:quality">Quality</h1>'
DATA = '<h1 id="sec:data">Data</h1>'
REF = '<div id="ref-paper">Paper</div>'
LINKS = ("#sec:data", "#sec:quality", "#sec:quality", "#ref-paper")
HREFS = ["#sec:data", OTHER + "#sec:quality", OTHER + "#sec:quality", "index.html#ref-paper"]


def test_native_roster_and_writer_bind_the_entire_section_path(tmp_path: Path) -> None:
    import hashlib
    from infrastructure.rendering.config import RenderingConfig
    from infrastructure.rendering.web_renderer import WebRenderer
    from infrastructure.reporting.native_format_acceptance_contracts import native_artifact_contract

    manuscript = tmp_path / PROJECT / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "intro.md").write_text("# Intro")
    web = tmp_path / WEB
    renderer = WebRenderer(RenderingConfig(manuscript_dir=str(manuscript), web_dir=str(web)))
    cases = {
        "a/chapters/start.md": "chapters__start",
        "b/chapters/start.md": "chapters__start",
        "data notes.md": "manuscript__data-notes",
    }
    for rel in cases:
        target = manuscript / rel
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text("# Heading")
    with (manuscript / "config.yaml").open("x") as config:
        config.write("front_matter:\n  files:\n")
        for section in ("intro.md", *cases):
            config.write(f"    - {section}\n")
    roster = {p.id: p.path for p in native_artifact_contract(tmp_path, SCOPE, ("html",), SnapshotReader(tmp_path))}
    assert roster["section:intro.md:html"] == WEB + "/manuscript__intro.html"
    for rel, stem in cases.items():
        expected = web / f"{stem}~{hashlib.sha256(rel.encode()).hexdigest()}.html"
        assert renderer._output_file_for_source(manuscript / rel) == expected
        assert roster[f"section:{rel}:html"] == expected.relative_to(tmp_path).as_posix()


def _inputs(root: Path) -> None:
    manuscript = root / PROJECT / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "config.yaml").write_text("render: {formats: {html: true}}\n")
    for name, body in SOURCES:
        (root / name).write_bytes(body)
    web = root / WEB
    web.mkdir(parents=True)
    (web / "index.html").write_text(DATA + QUALITY + REF)
    (web / OTHER).write_text(QUALITY)
    (root / PAGE.path).write_text(DATA + "".join(f'<a href="{url}">link</a>' for url in HREFS))


def _ast(
    *,
    links: tuple[str, ...] = LINKS,
    other: str = "sec:quality",
    duplicate: bool = False,
    label: dict[str, Any] | None = None,
) -> bytes:
    def marker(token: str) -> dict[str, Any]:
        return {"t": "RawBlock", "c": ["html", f"<!--{token}-->"]}

    def heading(name: str) -> dict[str, Any]:
        return {"t": "Header", "c": [1, [name, [], []], [{"t": "Str", "c": "Heading"}]]}

    first, second = source_context_tokens(tuple(body for _, body in SOURCES))
    if label is None:
        label = {"t": "Str", "c": "link"}
    inline = [{"t": "Link", "c": [["", [], []], [label], [url, ""]]} for url in links]
    blocks = [
        marker(first[0]),
        heading("sec:data"),
        {"t": "Para", "c": inline},
        marker(first[1]),
        marker(second[0]),
        heading(other),
        *([heading("sec:quality")] if duplicate else []),
        marker(second[1]),
        {"t": "Div", "c": [["ref-paper", [], []], []]},
    ]
    return json.dumps({"pandoc-api-version": [1, 23], "meta": {}, "blocks": blocks}).encode()


def _bind(reader: SnapshotReader, ast: bytes, *, deadline: float | None = None) -> SemanticContentContract:
    projected = semantic_contract_ast(reader.root, SCOPE, PAGE, SOURCES, ast)
    contract = semantic_content_contract_from_ast(PAGE.id, SOURCES, projected)
    return bind_section_links(
        contract, PAGE, SCOPE, SOURCES, ast, reader, deadline=time.monotonic() + 30 if deadline is None else deadline
    )


def test_incoming_fragment_requires_the_visible_source_element_on_its_own_page(tmp_path: Path) -> None:
    from infrastructure.reporting.native_html_section_links import inspect_destinations

    _inputs(tmp_path)
    ast = _ast()
    reader = SnapshotReader(tmp_path)
    artifact = NativeArtifact("section:05_quality.md:html", "html", WEB + "/" + OTHER)
    projection = semantic_contract_ast(tmp_path, SCOPE, artifact, SOURCES, ast)
    raw = semantic_content_contract_from_ast(artifact.id, SOURCES, projection)
    contract = bind_section_links(raw, artifact, SCOPE, SOURCES, ast, reader, deadline=time.monotonic() + 30)
    assert not contract.section_links
    assert contract.section_destinations == (("sec:quality", "h1", "Heading"),)
    assert contract.digest != raw.digest
    row = {
        "id": "sec:quality",
        "tag": "h1",
        "content": "Heading",
        "available": True,
        "box": [10, 12, 90, 24],
        "hidden": False,
        "clipped": False,
    }
    dom = {"width": 390, "height": 900, "fragment_destinations": [row]}
    assert not inspect_destinations(contract, dom)
    for rows in ([], [row, row], [{**row, "tag": "span"}], [{**row, "id": "sec:data"}]):
        assert inspect_destinations(contract, {**dom, "fragment_destinations": rows})
    for defect in (
        {"available": False},
        {"content": "Other heading"},
        {"hidden": True},
        {"clipped": True},
        {"box": [0, 0, 0, 0]},
        {"box": [428, 0, 10, 10]},
    ):
        assert inspect_destinations(contract, {**dom, "fragment_destinations": [{**row, **defect}]})
    with pytest.raises(ValueError, match="destination census"):
        inspect_destinations(contract, {})


def test_combined_page_rechecks_deployed_ids_including_index_only_references(tmp_path: Path) -> None:
    _inputs(tmp_path)
    ast = _ast()
    reader = SnapshotReader(tmp_path)
    artifact = NativeArtifact("manuscript:html", "html", WEB + "/index.html")
    projection = semantic_contract_ast(tmp_path, SCOPE, artifact, SOURCES, ast)
    raw = semantic_content_contract_from_ast(artifact.id, SOURCES, projection)
    contract = bind_section_links(raw, artifact, SCOPE, SOURCES, ast, reader, deadline=time.monotonic() + 30)
    assert contract.to_dict()["section_destinations"] == [
        ["sec:data", "h1", "Heading"],
        ["sec:quality", "h1", "Heading"],
        ["ref-paper", "div", None],
    ]
    assert not contract.section_links

    from infrastructure.reporting.native_html_section_links import inspect_destinations

    rows = [
        dict(id=k, tag=t, content=v, available=True, hidden=False, clipped=False, box=[0, 0, 30, 12])
        for k, t, v in contract.section_destinations
    ]
    dom = {"width": 390, "height": 900, "fragment_destinations": rows}
    assert not inspect_destinations(contract, dom)
    rows[0]["id"], rows[1]["id"] = rows[1]["id"], rows[0]["id"]
    assert any(f["code"] == "html.link.heading-order" for f in inspect_destinations(contract, dom))


def test_highlighted_code_target_must_contain_the_original_listing(tmp_path: Path) -> None:
    from infrastructure.reporting.native_html_section_links import inspect_destinations

    _inputs(tmp_path)
    source = json.loads(_ast())
    source["blocks"][1] = {"t": "CodeBlock", "c": [["sec:data", ["python"], []], "print(1)"]}
    ast = json.dumps(source).encode()
    originals = {p: p.read_text() for p in (tmp_path / WEB / "index.html", tmp_path / PAGE.path)}
    for tag, highlighted in (("div", True), ("pre", False)):
        element = (
            '<pre id="sec:data"><code>print(1)</code></pre>'
            if tag == "pre"
            else '<div class="sourceCode" id="sec:data"><pre class="sourceCode python"><code class="sourceCode python">print(1)</code></pre></div>'
        )
        for path, original in originals.items():
            path.write_text(original.replace(DATA, element))
        contract = _bind(SnapshotReader(tmp_path), ast)
        assert contract.section_destinations == (("sec:data", "pre", "print(1)"),)
        row = dict(
            id="sec:data",
            tag=tag,
            highlighted=highlighted,
            content="print(1)",
            available=True,
            hidden=False,
            clipped=False,
            box=[0, 0, 90, 12],
        )
        dom = {"width": 390, "height": 900, "fragment_destinations": [row]}
        assert not inspect_destinations(contract, dom)
        for change in ({"content": "print(2)"}, {"tag": "div", "highlighted": False}):
            assert inspect_destinations(contract, {**dom, "fragment_destinations": [{**row, **change}]})


def test_closing_foreign_paths_do_not_exhaust_the_html_ancestry_budget(tmp_path: Path) -> None:
    _inputs(tmp_path)
    path = tmp_path / WEB / OTHER
    path.write_text("<svg hidden>" + "<path/>" * 300 + "</svg>" + QUALITY)
    assert _bind(SnapshotReader(tmp_path), _ast()).section_links
    path.write_text("<div hidden/>" + QUALITY)
    with pytest.raises(ValueError, match="anchor"):
        _bind(SnapshotReader(tmp_path), _ast())


def test_source_links_stay_raw_and_split_routes_are_bound_to_every_held_page(tmp_path: Path) -> None:
    _inputs(tmp_path)
    reader = SnapshotReader(tmp_path)
    contract = _bind(reader, _ast())
    assert tuple(target for _, target in contract.link_sources) == LINKS
    assert [target for _, target in contract.section_links] == HREFS
    assert contract.to_dict()["section_edition_sha256"] == contract.section_edition_sha256
    assert len(contract.section_edition_sha256) == 64
    assert reader.unchanged() and all(tmp_path / WEB / page in reader.snapshots for page in ("index.html", OTHER))
    assert not inspect_section_links(contract, ["#skip-navigation", *HREFS])
    assert _bind(SnapshotReader(tmp_path), _ast()).to_dict() == contract.to_dict()
    for wrong in (
        list(LINKS),
        HREFS[1:],
        HREFS[:2] + HREFS[3:],
        [*HREFS, HREFS[1]],
        HREFS[::-1],
        [HREFS[0], "other.html#sec:quality", *HREFS[2:]],
        [HREFS[0], OTHER + "#sec%3Aquality", *HREFS[2:]],
    ):
        assert inspect_section_links(contract, wrong)
    (tmp_path / WEB / OTHER).write_text(QUALITY + "\n")
    assert not reader.unchanged()
    assert _bind(SnapshotReader(tmp_path), _ast()).digest != contract.digest


@pytest.mark.parametrize(
    "change",
    ["missing", "duplicate", "wrong-page", "named", "base", "alias", "unknown-page", "wrong-link", "hidden-anchor"],
)
def test_a_physical_page_cannot_nominate_or_steal_an_anchor(tmp_path: Path, change: str) -> None:
    _inputs(tmp_path)
    web = tmp_path / WEB
    path = web / OTHER
    if change == "missing":
        path.write_text(DATA)
    elif change == "hidden-anchor":
        path.write_text('<h1>Quality</h1><span hidden id="sec:quality"></span>')
    elif change == "duplicate":
        path.write_text(QUALITY + QUALITY)
    elif change == "wrong-page":
        path.write_text("<p>Moved</p>")
        (tmp_path / PAGE.path).write_text(DATA + QUALITY)
    elif change == "named":
        path.write_text(QUALITY + '<a name="sec:quality"></a>')
    elif change == "base":
        path.write_text('<base href="elsewhere/">' + QUALITY)
    elif change == "alias":
        path.unlink()
        path.symlink_to(web / "index.html")
    elif change == "wrong-link":
        current = tmp_path / PAGE.path
        current.write_text(current.read_text().replace(OTHER, "wrong.html"))
    else:
        path.rename(web / "invented.html")
    with pytest.raises((FileNotFoundError, ValueError)):
        _bind(SnapshotReader(tmp_path), _ast())


@pytest.mark.parametrize("attribute", ["hidden", "inert", 'aria-hidden="true"'])
def test_section_anchors_inherit_ancestor_visibility_but_not_sibling_state(tmp_path: Path, attribute: str) -> None:
    _inputs(tmp_path)
    for member, anchor in ((PAGE.path, DATA), (WEB + "/" + OTHER, QUALITY), (WEB + "/index.html", QUALITY)):
        path = tmp_path / member
        original = path.read_text()
        visible = f"<section {attribute}><p>Other text</p></section><div>{anchor}</div>"
        path.write_text(original.replace(anchor, visible))
        assert _bind(SnapshotReader(tmp_path), _ast()).section_links
        hidden = f'<section {attribute}><p>Other text</p><div aria-hidden="false">{anchor}</div></section>'
        path.write_text(original.replace(anchor, hidden))
        with pytest.raises(ValueError, match="anchor"):
            _bind(SnapshotReader(tmp_path), _ast())
        path.write_text(original)


def test_source_ownership_is_recomputed_even_when_the_local_projection_is_identical(tmp_path: Path) -> None:
    _inputs(tmp_path)
    reader = SnapshotReader(tmp_path)
    successful = _bind(reader, _ast())
    for wrong in (_ast(other="other"), _ast(duplicate=True), _ast(other="sec:data")):
        with pytest.raises(ValueError):
            _bind(reader, wrong)
    with pytest.raises(TimeoutError):
        _bind(reader, _ast(), deadline=time.monotonic() - 1)
    with pytest.raises(ValueError):
        bind_section_links(
            successful, PAGE, SCOPE, SOURCES, _ast(links=("#sec:data",)), reader, deadline=time.monotonic() + 30
        )


def test_encoded_spelling_survives_and_literal_plus_decoded_owners_are_ambiguous(tmp_path: Path) -> None:
    _inputs(tmp_path)
    (tmp_path / PAGE.path).write_text(DATA + f'<a href="{OTHER}#sec%3Aquality">link</a>')
    reader = SnapshotReader(tmp_path)
    links = ("#sec%3Aquality",)
    contract = _bind(reader, _ast(links=links))
    assert not inspect_section_links(contract, [OTHER + links[0]])
    assert inspect_section_links(contract, [OTHER + "#sec:quality"])
    with pytest.raises(ValueError):
        _bind(reader, _ast(links=links, other="sec%3Aquality", duplicate=True))


def _placement_dom(hrefs: list[str], labels: list[str]) -> dict[str, Any]:
    return {
        "links": hrefs,
        "link_placements": [
            {"box": [0, 0, 20, 12], "href": href, "interactive": True, "text": label, "text_indices": [i]}
            for i, (href, label) in enumerate(zip(hrefs, labels, strict=True))
        ],
        "text": [{"text": label} for label in labels],
        "width": 240,
        "height": 200,
    }


def test_repository_routes_bind_held_files_and_each_painted_occurrence(tmp_path: Path) -> None:
    import hashlib

    from infrastructure.reporting.native_html_section_links import link_placements

    _inputs(tmp_path)
    code = "https://github.com/example/public"
    (tmp_path / "CITATION.cff").write_text(f"repository-code: {code}\n")
    path = "docs/_generated/COUNTS.md"
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_bytes(b"published counts")
    bib = PROJECT + "/manuscript/references.bib"
    (tmp_path / bib).write_bytes(b"bibliography")
    raw = ("../../../../" + path + "?view=1#counts", "references.bib", "references.bib")
    expected = [code + "/blob/main/" + item for item in (path + "?view=1#counts", bib, bib)]
    contract = _bind(SnapshotReader(tmp_path), _ast(links=raw))
    assert [url for _, url in contract.link_sources] == list(raw)
    assert [row[1] for row in contract.repository_links] == expected
    assert contract.to_dict()["repository_links"][0][2:] == [path, hashlib.sha256(b"published counts").hexdigest()]
    assert not inspect_section_links(contract, expected)
    required: set[int] = set()
    assert not link_placements(contract, _placement_dom(expected, ["link"] * 3), required)
    assert required == {0, 1, 2}
    for altered in (expected[:-1], expected[::-1], list(raw), [expected[0].replace("main", "other"), *expected[1:]]):
        assert inspect_section_links(contract, altered)
    assert link_placements(contract, _placement_dom(expected, ["link", "wrong", "link"]), set())
    (tmp_path / bib).write_bytes(b"new bibliography")
    assert _bind(SnapshotReader(tmp_path), _ast(links=raw)).repository_links != contract.repository_links
    (tmp_path / bib).unlink()
    with pytest.raises(ValueError, match="unambiguous"):
        _bind(SnapshotReader(tmp_path), _ast(links=raw))


def test_hydrated_page_owns_generated_data_and_retains_authored_bibliography(tmp_path: Path) -> None:
    _inputs(tmp_path)
    root = tmp_path / PROJECT
    (tmp_path / "CITATION.cff").write_text("repository-code: https://github.com/example/public\n")
    sources = tuple((name.replace("/manuscript/", "/output/manuscript/"), body) for name, body in SOURCES)
    for folder in ("output/manuscript", "manuscript", "output/data", "data"):
        directory = root / folder
        directory.mkdir(parents=True, exist_ok=True)
        filename = "references.bib" if folder.endswith("manuscript") else "ml_task_results.json"
        (directory / filename).write_text(folder)
    for name, body in (*sources, *SOURCES):
        (tmp_path / name).write_bytes(body)
    links = ("../data/ml_task_results.json", "references.bib")
    ast = _ast(links=links)
    projected = semantic_contract_ast(tmp_path, SCOPE, PAGE, sources, ast)
    contract = semantic_content_contract_from_ast(PAGE.id, sources, projected)
    bound = bind_section_links(
        contract, PAGE, SCOPE, sources, ast, SnapshotReader(tmp_path), deadline=time.monotonic() + 10
    )
    routes = bound.repository_links
    assert [row[2] for row in routes] == [
        PROJECT + "/output/data/ml_task_results.json",
        PROJECT + "/manuscript/references.bib",
    ]
    assert routes[0][1] == "https://github.com/example/public/blob/main/" + routes[0][2]


def test_fragment_placement_belongs_to_visible_interactive_text(tmp_path: Path) -> None:
    from infrastructure.reporting.native_html_section_links import link_placements

    _inputs(tmp_path)
    contract = _bind(SnapshotReader(tmp_path), _ast())
    dom = _placement_dom(HREFS, ["link"] * len(HREFS))
    rows = dom["link_placements"]
    required: set[int] = set()
    assert not link_placements(contract, dom, required)
    assert required == set(range(len(rows)))
    for change in (
        {"hidden": True},
        {"interactive": False},
        {"text": ""},
        {"text": "wrong"},
        {"text_indices": []},
        {"box": [0, 0, 0, 0]},
    ):
        changed = [{**rows[0], **change}, *rows[1:]]
        assert link_placements(contract, {**dom, "link_placements": changed}, set())
    with pytest.raises(ValueError, match="geometry census"):
        link_placements(contract, {**dom, "link_placements": []}, set())


@pytest.mark.parametrize(
    ("kind", "label", "altered"),
    [("DoubleQuote", "“link”", "link"), ("SingleQuote", "‘link’", "“link”"), ("Code", "x  y", "x y")],
)
def test_local_and_split_link_placements_preserve_pandoc_labels(
    tmp_path: Path, kind: str, label: str, altered: str
) -> None:
    from infrastructure.reporting.native_html_section_links import link_placements

    _inputs(tmp_path)
    if kind == "Code":
        inline = {"t": "Code", "c": [["", [], []], "x  y"]}
        html = "<code>x  y</code>"
    else:
        inline = {"t": "Quoted", "c": [{"t": kind}, [{"t": "Str", "c": "link"}]]}
        html = label
    hrefs = HREFS[:2]
    (tmp_path / PAGE.path).write_text(DATA + "".join(f'<a href="{href}">{html}</a>' for href in hrefs))
    contract = _bind(SnapshotReader(tmp_path), _ast(links=LINKS[:2], label=inline))
    assert [href for _, href in contract.section_links] == hrefs
    assert [text for _, text in contract.link_labels] == [label, label]
    required: set[int] = set()
    assert not link_placements(contract, _placement_dom(hrefs, [label, label]), required)
    assert required == {0, 1}
    for index, (identity, _) in enumerate(contract.section_links):
        changed = [label, label]
        changed[index] = altered
        assert link_placements(contract, _placement_dom(hrefs, changed), set()) == [
            {"code": "html.link.label", "source_id": identity}
        ]


def test_split_html_keeps_all_parser_inputs_and_only_the_owned_original(tmp_path: Path) -> None:
    """Real two-chapter Pandoc parses with equal basenames but distinct ownership."""
    import hashlib
    import shutil
    import subprocess
    from copy import deepcopy

    from infrastructure.rendering._web_source_context import compose_web_source_context, web_section_filename
    from infrastructure.reporting.native_format_acceptance_contracts import native_artifact_contract
    from infrastructure.reporting.native_format_html_fidelity_components import compile_html_fidelity_source
    from infrastructure.reporting.native_format_semantic_original import (
        _bind_original,
        inspect_original_source,
        original_source_bytes,
    )
    from infrastructure.reporting.native_format_semantic_source import semantic_owned_sources
    from infrastructure.reporting.native_oracle_axis_facts import _document_census

    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("Pandoc is required for the section AST and its independent original")

    def parse(content: bytes) -> bytes:
        return subprocess.run(
            [pandoc, "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"],
            input=content,
            check=True,
            capture_output=True,
            timeout=15,
        ).stdout

    manuscript = tmp_path / PROJECT / "manuscript"
    (manuscript / "nested").mkdir(parents=True)
    (manuscript / "config.yaml").write_text("front_matter:\n  files: [chapter.md, nested/chapter.md]\n")
    first, second = manuscript / "chapter.md", manuscript / "nested/chapter.md"
    first.write_bytes(b"# One\n\nAlpha. Alpha.\n")
    second.write_bytes(b"# Two\n\nBeta.\n")
    bib = manuscript / "references.bib"
    bib.write_bytes(b"@book{item, title={Example}}\n")
    sources = tuple((path.relative_to(tmp_path).as_posix(), path.read_bytes()) for path in (first, second))
    expected = tuple((name, hashlib.sha256(data).hexdigest()) for name, data in sources)
    references = ((bib.relative_to(tmp_path).as_posix(), bib.read_bytes()),)
    inputs = (*sources, *references)
    artifact = NativeArtifact("section:chapter.md:html", "html", WEB + "/" + web_section_filename(first, manuscript))
    assert artifact in native_artifact_contract(tmp_path, SCOPE, ("html",), SnapshotReader(tmp_path))
    full = parse(compose_web_source_context(tuple(data for _, data in sources)).encode())
    projected = semantic_contract_ast(tmp_path, SCOPE, artifact, sources, full)
    contract = semantic_content_contract_from_ast(artifact.id, inputs, projected)
    owned = (*semantic_owned_sources(tmp_path, SCOPE, artifact, sources), *references)
    assert owned == (sources[0], *references)
    original = parse(original_source_bytes(owned))
    survival = inspect_original_source(artifact.id, owned, original, contract)
    contract = _bind_original(contract, original, survival)
    fidelity = compile_html_fidelity_source(
        inputs, original, projected, metadata_source=None, deadline=time.monotonic() + 30
    )
    body = {
        "contract": contract.to_dict(),
        "bibliographies": [{"path": references[0][0], "sha256": hashlib.sha256(references[0][1]).hexdigest()}],
        "original_source": {"ast": {"sha256": hashlib.sha256(original).hexdigest()}, "survival": survival},
    }
    observer: dict[str, Any] = {
        "semantic_source": {"body": body},
        "content_contract": contract.to_dict(),
        "observation": {"source_fidelity": fidelity},
    }

    def census(row: dict[str, Any]) -> tuple[str, ...]:
        return _document_census(artifact, SCOPE, expected, row, {})

    assert census(observer) == tuple(fidelity["blockers"])
    retained = deepcopy(observer)
    retained["observation"]["source_fidelity"]["blockers"].append("unresolved-source-lineage")
    assert "unresolved-source-lineage" in census(retained)
    with pytest.raises(ValueError, match="held Source manuscript"):
        _document_census(artifact, SCOPE, expected[::-1], observer, {})
    for defect in ("foreign", "omitted", "digest", "other-chapter", "bibliography", "ast", "original", "projected"):
        changed = deepcopy(observer)
        raw = changed["semantic_source"]["body"]
        rows = raw["contract"]["sources"]
        if defect == "foreign":
            rows.append({"path": PROJECT + "/manuscript/extra.md", "sha256": expected[0][1]})
            assert any("unaccounted" in reason for reason in census(changed))
            continue
        if defect == "omitted":
            rows.pop(1)
        elif defect == "digest":
            rows[1]["sha256"] = expected[0][1]
        elif defect == "other-chapter":
            raw["original_source"]["survival"]["contract"]["sources"][0] = rows[1]
        elif defect == "bibliography":
            raw["bibliographies"].clear()
        elif defect == "ast":
            changed["observation"]["source_fidelity"]["projected_ast_sha256"] = hashlib.sha256(full).hexdigest()
        elif defect == "original":
            raw["original_source"]["survival"]["contract"]["source_occurrences"].pop()
        else:
            raw["contract"]["source_occurrences"].pop()
        with pytest.raises(ValueError, match="held Source manuscript|split HTML"):
            census(changed)


def test_section_pdf_still_excludes_other_source_documents() -> None:
    import hashlib

    from infrastructure.reporting.native_oracle_axis_facts import _document_census

    documents = (
        (PROJECT + "/manuscript/02_data.tex", rb"\section{Data}"),
        (PROJECT + "/manuscript/05_quality.tex", rb"\section{Quality}"),
    )
    inputs = tuple((path, hashlib.sha256(data).hexdigest()) for path, data in documents)
    artifact = NativeArtifact("section:02_data.tex:pdf", "pdf", PROJECT + "/output/pdf/02_data.pdf")
    pdf = {"source_predicates": {"source_plan": {"sources": inputs}}}
    assert any("unaccounted" in reason for reason in _document_census(artifact, SCOPE, inputs, {}, pdf))
