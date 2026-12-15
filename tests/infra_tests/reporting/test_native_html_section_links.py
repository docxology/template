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


def _ast(*, links: tuple[str, ...] = LINKS, other: str = "sec:quality", duplicate: bool = False) -> bytes:
    def marker(token: str) -> dict[str, Any]:
        return {"t": "RawBlock", "c": ["html", f"<!--{token}-->"]}

    def heading(name: str) -> dict[str, Any]:
        return {"t": "Header", "c": [1, [name, [], []], [{"t": "Str", "c": "Heading"}]]}

    first, second = source_context_tokens(tuple(body for _, body in SOURCES))
    inline = [{"t": "Link", "c": [["", [], []], [{"t": "Str", "c": "link"}], [url, ""]]} for url in links]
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


def test_fragment_placement_belongs_to_visible_interactive_text(tmp_path: Path) -> None:
    from infrastructure.reporting.native_html_section_links import link_placements

    _inputs(tmp_path)
    contract = _bind(SnapshotReader(tmp_path), _ast())
    rows = [
        {"box": [0, 0, 20, 12], "href": href, "interactive": True, "text": "link", "text_indices": [i]}
        for i, href in enumerate(HREFS)
    ]
    dom = {
        "links": HREFS,
        "link_placements": rows,
        "text": [{"text": "link"} for _ in rows],
        "width": 240,
        "height": 200,
    }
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
