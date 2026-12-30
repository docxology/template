"""Pure HTML input/Figure cases; no JSON constructs native authority."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.exceptions import RenderingError
from infrastructure.reporting._native_html_endpoints import _paired_roles, _projected_page
from infrastructure.reporting.native_format_html_text_edition import resolve_text_edition
from infrastructure.rendering._pandoc_filters import formalism_filter_path
from infrastructure.rendering._web_mermaid_source import (
    WEB_MERMAID_WRITER_RELATIVE,
    project_web_mermaid_figures,
    web_mermaid_parser_arguments,
    web_mermaid_sources,
)
from infrastructure.rendering.manuscript_hydration_replay import SharedHydrationWriter, reconstruct_shared_hydration
from infrastructure.rendering.manuscript_ordinal_anchors import (
    annotate_manuscript_ordinals,
    require_complete_ordinal_ast_equivalence,
    require_unannotated_parser_bytes,
)
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_semantic_source import (
    semantic_contract_ast,
    semantic_lua_filters,
    semantic_parser_options,
)
from infrastructure.reporting.native_format_html_glyph_contours import compile_source_character_runs
from infrastructure.reporting.native_html_hydration_ordinals import (
    compose_html_ordinal_input,
    _contract_ordinal_positions,
    _table_native_projection,
)
from infrastructure.reporting.native_html_mermaid_ordinals import transport_web_ordinal_markers
from infrastructure.reporting.native_format_semantic_original import original_source_bytes
from infrastructure.reporting.native_web_mermaid_semantic_source import WebSemanticInput
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.reporting.native_format_semantic_ast import compile_semantic_ast
from infrastructure.reporting.native_format_html_image_alt import (
    compile_original_image_alt,
    figure_caption_image_aliases,
    inspect_original_image_alt,
)


def _ast(blocks: list[dict]) -> bytes:
    return json.dumps({"pandoc-api-version": [1, 23, 1], "meta": {}, "blocks": blocks}).encode()


def _str(text: str) -> dict:
    return {"t": "Str", "c": text}


def _figure(caption: list[dict], *, short: list[dict] | None = None) -> dict:
    return {
        "t": "Figure",
        "c": [
            ["fig:case", [], []],
            [short, [{"t": "Plain", "c": caption}]],
            [{"t": "Plain", "c": [{"t": "Image", "c": [["", [], []], caption, ["figure.png", ""]]}]}],
        ],
    }


def _figure_at(target: str) -> dict:
    figure = _figure([_str("caption")])
    figure["c"][2][0]["c"][0]["c"][2][0] = target
    return figure


def test_html_ordinal_bytes_retain_unicode_payload_in_composed_parser_input() -> None:
    body = "Before é and $0.01$ after.\n".encode()
    first = len("Before ".encode())
    last = first + len("é".encode())
    marked, anchors = annotate_manuscript_ordinals(
        (body,), ((0, 1, "UNICODE", first, last, hashlib.sha256(body[first:last]).hexdigest()),)
    )
    original = compose_html_ordinal_input((body,))
    annotated = compose_html_ordinal_input(marked, boundary_bodies=(body,))
    ranges = require_unannotated_parser_bytes(annotated, original, anchors)
    assert tuple(original[start:end] for start, end in ranges) == (body[first:last],)


def test_real_mermaid_writer_keeps_complete_hydration_ordinals_and_raw_original(tmp_path: Path) -> None:
    """Compare actual Pandoc ASTs after transporting only independently selected markers."""
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("pandoc not available on PATH")
    scope = "templates/template_code_project"
    source = (
        "# Résultats\n\nBefore {{FIRST}} readers.\n\n"
        "```mermaid\nflowchart LR\n  A[Readers] --> B[Table]\n```\n\n"
        "<!-- alt: Readers point to Table. -->\n\n*Reading path.*\n\n"
        "After {{LAST}} readers.\n"
    ).encode()
    hydration = reconstruct_shared_hydration(
        source, {"FIRST": "é7", "LAST": "é7"}, writer=SharedHydrationWriter.HYDRATED_UPPERCASE_TREE
    )
    bodies = (b"# Introduction\n\nUnrelated section.\n", hydration.output)
    manuscript = tmp_path / "projects" / scope / "manuscript"
    manuscript.mkdir(parents=True)
    sources = []
    for name, text in zip(("01_intro.md", "02_results.md"), bodies, strict=True):
        path = manuscript / name
        path.write_bytes(text)
        sources.append((path.relative_to(tmp_path).as_posix(), text))
    canonical = compose_html_ordinal_input(bodies)
    markdown, positions = web_mermaid_parser_arguments()

    def parse(content: bytes, args: list[str] | tuple[str, ...]) -> bytes:
        return subprocess.run([pandoc, *args], input=content, capture_output=True, check=True).stdout

    first, second = parse(canonical, markdown), parse(canonical, positions)
    (diagram,) = web_mermaid_sources(canonical.decode(), first, second)
    projected = project_web_mermaid_figures(canonical.decode(), first, second, {diagram: diagram.raster_uri}).encode()
    output = manuscript.parent / "output"
    canonical_path = output / "web/_combined_manuscript.md"
    writer_path = output / WEB_MERMAID_WRITER_RELATIVE
    for path, text in ((canonical_path, canonical), (writer_path, projected)):
        path.parent.mkdir(parents=True)
        path.write_bytes(text)
    reader = SnapshotReader(tmp_path)
    original, writer = (reader.read(path.relative_to(tmp_path).as_posix()) for path in (canonical_path, writer_path))
    with Path(pandoc).open("rb") as stream:
        executable_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    web = WebSemanticInput(
        writer,
        original,
        original,
        (
            {
                "range": list(diagram.source_range),
                "source_sha256": diagram.source_sha256,
                "raster_uri": diagram.raster_uri,
            },
        ),
        (pandoc, executable_sha256),
    )
    selectors = tuple(
        (1, row.ordinal, row.key, row.output_start_byte, row.output_end_byte, row.replacement_sha256)
        for row in hydration.occurrences
    )
    marked, anchors = annotate_manuscript_ordinals(bodies, selectors)
    annotated = compose_html_ordinal_input(marked, boundary_bodies=bodies)
    transported = transport_web_ordinal_markers(annotated, anchors, web)
    spans = require_unannotated_parser_bytes(transported, projected, anchors)
    unprojected_spans = require_unannotated_parser_bytes(annotated, canonical, anchors)
    assert [projected[start:end].decode() for start, end in spans] == ["é7", "é7"]
    assert spans[0] == unprojected_spans[0]
    assert spans[1] != unprojected_spans[1]
    parser_options = semantic_parser_options(tmp_path, scope)
    for lua_filter in semantic_lua_filters(has_crossref=False):
        parser_options.extend(["--lua-filter", str(lua_filter)])
    artifact = NativeArtifact(
        id="section:02_results.md:html", format="html", path=f"projects/{scope}/output/web/02_results.html"
    )
    actual_ast = parse(projected, parser_options)
    full, owned = _contract_ordinal_positions(
        tmp_path, scope, artifact, tuple(sources), parse(transported, parser_options), actual_ast, anchors
    )
    raw = require_complete_ordinal_ast_equivalence(
        parse(original_source_bytes(((sources[1][0], marked[1]),)), markdown),
        parse(original_source_bytes((sources[1],)), markdown),
        anchors,
    )
    assert [row["input_index"] for row in full] == [1, 1]
    assert (
        [row["ordinal"] for row in full]
        == [row["ordinal"] for row in owned]
        == [row["ordinal"] for row in raw]
        == [1, 2]
    )
    assert diagram.raster_uri.encode() in actual_ast
    start = hydration.output.index(b"Readers]")
    stop = start + len(b"Readers")
    marked, anchors = annotate_manuscript_ordinals(
        bodies,
        ((1, 1, "DSL", start, stop, hashlib.sha256(hydration.output[start:stop]).hexdigest()),),
    )
    with pytest.raises(ValueError, match="ordinal carrier intersects a projected Mermaid"):
        transport_web_ordinal_markers(compose_html_ordinal_input(marked, boundary_bodies=bodies), anchors, web)


def test_html_complete_table_carrier_preserves_actual_grid_and_payload_interval() -> None:
    body = b"| Key | Value |\n| --- | --- |\n| a | 7 |\n"
    first = body.index(b"a |")
    last = first + len(b"a | 7")
    marked, anchors = annotate_manuscript_ordinals(
        (body,), ((0, 1, "TABLE", first, last, hashlib.sha256(body[first:last]).hexdigest()),)
    )
    assert anchors[0].boundary_kind == "containing-table"
    assert (anchors[0].carrier_first, anchors[0].carrier_last) == (0, len(body) - 1)
    original = compose_html_ordinal_input((body,))
    ranges = require_unannotated_parser_bytes(
        compose_html_ordinal_input(marked, boundary_bodies=(body,)), original, anchors
    )
    assert tuple(original[start:end] for start, end in ranges) == (body[first:last],)


def test_html_transform_inside_selected_payload_is_refused_without_a_span_adapter() -> None:
    body = b"`\\hyperref[item]{visible}`{=latex}\n"
    first, last = 1, len(body) - len(b"`{=latex}\n")
    marked, anchors = annotate_manuscript_ordinals(
        (body,), ((0, 1, "RAW", first, last, hashlib.sha256(body[first:last]).hexdigest()),)
    )
    with pytest.raises(ValueError):
        require_unannotated_parser_bytes(
            compose_html_ordinal_input(marked, boundary_bodies=(body,)),
            compose_html_ordinal_input((body,)),
            anchors,
        )


class _CustodyDocument(HTMLParser):
    """Observe only actual Pandoc destinations, reference labels, and table cells."""

    def __init__(self, content: str) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.links: list[tuple[str, str]] = []
        self.cells: list[str] = []
        self.text: list[str] = []
        self.link: tuple[str, list[str]] | None = None
        self.cell: list[str] | None = None
        self.feed(content)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id") is not None:
            self.ids.add(str(values["id"]))
        if tag == "a" and values.get("href") is not None:
            self.link = (str(values["href"]), [])
        if tag == "td":
            self.cell = []

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self.link is not None:
            self.link[1].append(data)
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.link is not None:
            self.links.append((self.link[0], " ".join("".join(self.link[1]).split())))
            self.link = None
        if tag == "td" and self.cell is not None:
            self.cells.append(" ".join("".join(self.cell).split()))
            self.cell = None


def test_annotated_whole_html_context_preserves_real_reference_and_table_consumers() -> None:
    """Ordinal custody must preserve globally resolved prose and an actual table DOM."""
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("pandoc not available on PATH")
    bodies = (
        ("# Opening\n\n::: {.definition #def:first}\nFirst body.\n:::\n\nForward [@def:later]; visible é.\n").encode(),
        (
            "# Later\n\n::: {.definition #def:later}\nLater body.\n:::\n\n| Key | Value |\n| --- | --- |\n| a | 7 |\n"
        ).encode(),
    )
    unicode_first = bodies[0].index("é".encode())
    unicode_last = unicode_first + len("é".encode())
    table_first = bodies[1].index(b"a | 7")
    table_last = table_first + len(b"a | 7")
    occurrences = tuple(
        (index, 1, key, first, last, hashlib.sha256(bodies[index][first:last]).hexdigest())
        for index, key, first, last in [
            (0, "UNICODE", unicode_first, unicode_last),
            (1, "TABLE", table_first, table_last),
        ]
    )
    marked, anchors = annotate_manuscript_ordinals(bodies, occurrences)
    original = compose_html_ordinal_input(bodies)
    annotated = compose_html_ordinal_input(marked, boundary_bodies=bodies)
    ranges = require_unannotated_parser_bytes(annotated, original, anchors)
    assert [original[first:last] for first, last in ranges] == ["é".encode(), b"a | 7"]

    result = subprocess.run(
        [
            pandoc,
            "--from=markdown+tex_math_dollars+raw_tex+header_attributes",
            "--to=html5",
            "--lua-filter",
            str(formalism_filter_path()),
        ],
        input=annotated,
        capture_output=True,
        check=True,
    )
    document = _CustodyDocument(result.stdout.decode("utf-8"))
    assert {"def:first", "def:later"} <= document.ids
    assert ("#def:later", "Definition 2") in document.links
    visible = " ".join("".join(document.text).split())
    assert "Definition 1." in visible and "Definition 2." in visible
    assert "visible é" in visible
    assert document.cells == ["a", "7"]


def test_real_source_projection_retains_owned_definitions_and_global_reference_values(tmp_path: Path) -> None:
    """Real parser and writer data exercise source ownership without inventing native authority."""
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("pandoc not available on PATH")
    scope = "templates/template_formal"
    manuscript = tmp_path / "projects" / scope / "manuscript"
    manuscript.mkdir(parents=True)
    bodies = (
        (
            "---\ntitle: Global source ownership\nformalism_kinds:\n  definition: Contract\n---\n\n"
            "# Opening\n\n::: {.definition #def:first}\nOpening body.\n:::\n"
        ).encode(),
        (
            "# Later\n\n::: {.definition #def:second}\nLater body.\n:::\n\nEarlier [@def:first]; local [@def:second].\n"
        ).encode(),
    )
    sources = []
    for name, body in zip(("00_opening.md", "01_later.md"), bodies, strict=True):
        path = manuscript / name
        path.write_bytes(body)
        sources.append((path.relative_to(tmp_path).as_posix(), body))
    arguments = [pandoc, *semantic_parser_options(tmp_path, scope)]
    for lua_filter in semantic_lua_filters(has_crossref=False):
        arguments.extend(["--lua-filter", str(lua_filter)])
    actual = subprocess.run(arguments, input=compose_html_ordinal_input(bodies), capture_output=True, check=True).stdout
    artifact = NativeArtifact(
        id="section:01_later.md:html",
        format="html",
        path=f"projects/{scope}/output/web/manuscript__01_later.html",
    )
    projected = semantic_contract_ast(tmp_path, scope, artifact, tuple(sources), actual)
    first = NativeArtifact("section:00_opening.md:html", "html", "web/first.html")
    first_page = semantic_contract_ast(tmp_path, scope, first, tuple(sources), actual)
    assert b"Opening" in first_page
    assert b"def:first" in first_page and b"def:second" not in first_page
    assert first_page != projected
    rendered = subprocess.run(
        [pandoc, "--from=json", "--to=html5"], input=projected, capture_output=True, check=True
    ).stdout
    document = _CustodyDocument(rendered.decode())
    assert "def:second" in document.ids and "def:first" not in document.ids
    assert "Contract 2." in " ".join("".join(document.text).split())
    assert document.links == [("#def:first", "Contract 1"), ("#def:second", "Contract 2")]
    assert json.loads(projected)["meta"] == {}

    # The held parser input and exact resolved page determine the glyph edition.
    # This projects checked DATA only and creates no native browser authority.
    parser = manuscript.parent / "output" / "semantic-ast.json"
    parser.parent.mkdir(parents=True, exist_ok=True)
    parser.write_bytes(actual)
    raw = {"path": parser.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(actual).hexdigest()}
    observer = {
        "id": artifact.id,
        "input": {"path": artifact.path},
        "semantic_source": {"body": {"ast": raw, "bibliographies": []}},
    }
    entries = [{"path": path, "sha256": hashlib.sha256(content).hexdigest()} for path, content in sources]
    selection = {
        "scope": scope,
        "artifact_id": artifact.id,
        "source_inputs": [{**entries[1], "bytes": len(bodies[1])}],
    }
    source: dict[str, Any] = {
        "source_admission": {"consumption": selection},
        "source_bytes": entries,
        "projected_ast_sha256": hashlib.sha256(projected).hexdigest(),
        "characters": compile_source_character_runs(
            projected, edition=resolve_text_edition(actual, bodies, 1, projected)
        ),
    }
    reader = SnapshotReader(tmp_path)
    assert _projected_page(observer, source, reader) == projected
    for key in ("source_sha256", "page_sha256", "section"):
        altered = copy.deepcopy(source)
        altered["characters"]["edition"][key] = None
        with pytest.raises(ValueError, match="writer edition"):
            _projected_page(observer, altered, reader)
    selection["source_inputs"] = [{**entries[0], "bytes": len(bodies[0])}]
    with pytest.raises(ValueError, match="source roster"):
        _projected_page(observer, source, reader)
    damaged = json.loads(actual)
    first_boundary = next(index for index, block in enumerate(damaged["blocks"]) if block["t"] == "RawBlock")
    del damaged["blocks"][first_boundary]
    with pytest.raises(RenderingError):
        semantic_contract_ast(tmp_path, scope, artifact, tuple(sources), json.dumps(damaged).encode())


@pytest.mark.parametrize("owned_index", [0, 1])
def test_real_table_ordinals_follow_owned_projection_not_repeated_values(tmp_path: Path, owned_index: int) -> None:
    """The same genuine full pair supplies full custody and owned Table identity."""
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("pandoc not available on PATH")
    scope = "working/table-proof"
    manuscript = tmp_path / "projects" / scope / "manuscript"
    manuscript.mkdir(parents=True)
    body = b"# Results\n\n| Key | Value |\n| --- | --- |\n| a | 7 |\n"
    bodies = (body, body)
    sources = []
    for name in ("03_results.md", "05_experimental_setup.md"):
        path = manuscript / name
        path.write_bytes(body)
        sources.append((path.relative_to(tmp_path).as_posix(), body))
    first = body.index(b"a | 7")
    marked, anchors = annotate_manuscript_ordinals(
        bodies, ((owned_index, 1, "TABLE", first, first + len(b"a | 7"), hashlib.sha256(b"a | 7").hexdigest()),)
    )
    arguments = [pandoc, *semantic_parser_options(tmp_path, scope)]
    for lua_filter in semantic_lua_filters(has_crossref=False):
        arguments.extend(["--lua-filter", str(lua_filter)])
    actual = subprocess.run(arguments, input=compose_html_ordinal_input(bodies), capture_output=True, check=True).stdout
    annotated = subprocess.run(
        arguments, input=compose_html_ordinal_input(marked, boundary_bodies=bodies), capture_output=True, check=True
    ).stdout
    artifact = NativeArtifact(
        id=f"section:{Path(sources[owned_index][0]).name}:html",
        format="html",
        path=f"projects/{scope}/output/web/owned.html",
    )
    full, owned = _contract_ordinal_positions(tmp_path, scope, artifact, tuple(sources), annotated, actual, anchors)
    assert full[0]["input_index"] == owned[0]["input_index"] == owned_index
    assert full[0]["container_ast_path"] != owned[0]["container_ast_path"]
    contract = compile_semantic_ast(
        (sources[owned_index],), semantic_contract_ast(tmp_path, scope, artifact, tuple(sources), actual)
    )
    projected_table_ids = [row["source_id"] for row in contract["tables"]]
    assert projected_table_ids == ["ast:" + "/".join(map(str, owned[0]["container_ast_path"]))]

    # Identical values in another source cannot stand in for the owned carrier.
    other = NativeArtifact(
        id=f"section:{Path(sources[1 - owned_index][0]).name}:html",
        format="html",
        path=f"projects/{scope}/output/web/other.html",
    )
    with pytest.raises(ValueError):
        _contract_ordinal_positions(tmp_path, scope, other, tuple(sources), annotated, actual, anchors)

    # One simultaneous parse keeps both identities even for identical columns,
    # labels, values and authored ordinals. Only this page's marker is owned.
    joined, all_anchors = annotate_manuscript_ordinals(
        bodies,
        tuple((i, 1, "TABLE", first, first + len(b"a | 7"), hashlib.sha256(b"a | 7").hexdigest()) for i in (0, 1)),
    )
    combined = compose_html_ordinal_input(joined, boundary_bodies=bodies)
    spans = require_unannotated_parser_bytes(combined, compose_html_ordinal_input(bodies), all_anchors)
    assert spans[0] != spans[1] and all_anchors[owned_index].start != anchors[0].start
    both = subprocess.run(arguments, input=combined, capture_output=True, check=True).stdout
    positions = require_complete_ordinal_ast_equivalence(both, actual, all_anchors)
    assert [row["input_index"] for row in positions] == [0, 1]
    full_page, local_page = _contract_ordinal_positions(
        tmp_path, scope, artifact, tuple(sources), both, actual, all_anchors
    )
    assert full_page == (positions[owned_index],) == full
    assert local_page == owned
    assert _contract_ordinal_positions(tmp_path, scope, other, tuple(sources), both, actual, all_anchors)[0] == (
        positions[1 - owned_index],
    )
    with pytest.raises(ValueError):
        _contract_ordinal_positions(tmp_path, scope, artifact, tuple(sources), both, actual, anchors)

    for defect in ("missing", "changed", "reordered"):
        damaged_pair = []
        for original_ast in (annotated, actual):
            damaged = json.loads(original_ast)
            boundaries = [
                index
                for index, block in enumerate(damaged["blocks"])
                if block["t"] == "RawBlock" and "template-web-source-" in str(block["c"])
            ]
            assert len(boundaries) == 4
            if defect == "missing":
                del damaged["blocks"][boundaries[0]]
            elif defect == "changed":
                damaged["blocks"][boundaries[0]]["c"][1] += "changed"
            else:
                left, right = boundaries[:2]
                damaged["blocks"][left], damaged["blocks"][right] = damaged["blocks"][right], damaged["blocks"][left]
            damaged_pair.append(json.dumps(damaged).encode())
        with pytest.raises((ValueError, RenderingError)):
            _contract_ordinal_positions(
                tmp_path, scope, artifact, tuple(sources), damaged_pair[0], damaged_pair[1], anchors
            )


def test_modern_figure_caption_has_own_visible_source_run_and_no_alt_relabel() -> None:
    result = compile_source_character_runs(_ast([_figure([_str("seven")])]))
    assert [(row["source_id"], row["text"]) for row in result["runs"]] == [
        ("glyph-source:blocks/0/c/1/1/0/c/0", "seven")
    ]
    assert result["blockers"] == []


def test_figure_math_and_code_keep_existing_role_predicates() -> None:
    caption: list[dict] = [
        {"t": "Math", "c": [{"t": "InlineMath"}, "x+1"]},
        {"t": "Code", "c": [["", [], []], "run"]},
    ]
    result = compile_source_character_runs(_ast([_figure(caption)]))
    assert [row["text"] for row in result["runs"]] == ["run"]
    assert any("MathJax shaping/contours" in value for value in result["blockers"])
    assert any("image caption/alternative" in value for value in result["blockers"])


def test_figure_short_caption_is_separate_unsupported_role() -> None:
    result = compile_source_character_runs(_ast([_figure([_str("long")], short=[_str("short")])]))
    assert [row["text"] for row in result["runs"]] == ["long"]
    assert any("short-caption" in value for value in result["blockers"])


@pytest.mark.parametrize("content", [None, [], [["", [], []], [None], []], [["", [], []], [None, "wrong"], []]])
def test_malformed_modern_figure_cannot_supply_a_visible_caption(content: object) -> None:
    with pytest.raises(ValueError, match="modern caption/body shape"):
        compile_source_character_runs(_ast([{"t": "Figure", "c": content}]))


def test_unknown_figure_descendant_is_not_silently_ignored() -> None:
    result = compile_source_character_runs(_ast([_figure([{"t": "UnknownInline", "c": "seven"}])]))
    assert result["runs"] == []
    assert any("UnknownInline" in value for value in result["blockers"])


def test_modern_figure_semantic_caption_and_image_keep_distinct_actual_ast_ids() -> None:
    body = _ast([_figure([_str("seven")])])
    result = compile_semantic_ast((("source.md", b"![seven](figure.png)\n"),), body)
    assert [(row.id, row.tokens) for row in result["blocks"]] == [("ast:blocks/0/c/1/1/0/c:text:0", ("seven",))]
    assert result["images"] == [("ast:blocks/0/c/2/0/c/0", "figure.png", "seven")]
    assert result["blockers"] == []
    assert any(row["tag"] == "Figure" for row in result["occurrences"])


def test_modern_figure_semantics_keep_caption_math_and_rich_alt_obligation() -> None:
    caption = [_str("score"), {"t": "Space"}, {"t": "Math", "c": [{"t": "InlineMath"}, "x+1"]}]
    result = compile_semantic_ast((("source.md", b"fixture"),), _ast([_figure(caption)]))
    assert result["maths"] == [("ast:blocks/0/c/1/1/0/c/2", "x+1")]
    assert result["images"] == [("ast:blocks/0/c/2/0/c/0", "figure.png", "score x+1")]
    assert result["blockers"] == []


def test_modern_figure_semantics_do_not_drop_unknown_caption_descendants() -> None:
    result = compile_semantic_ast(
        (("source.md", b"fixture"),), _ast([_figure([{"t": "UnknownInline", "c": [_str("seven")]}])])
    )
    assert any("unsupported inline UnknownInline" in value for value in result["blockers"])
    assert any("seven" in row.tokens for row in result["blocks"])


def test_modern_figure_semantic_short_caption_stays_a_separate_role() -> None:
    result = compile_semantic_ast((("source.md", b"fixture"),), _ast([_figure([_str("long")], short=[_str("short")])]))
    assert figure_caption_image_aliases(_ast([_figure([_str("long")], short=[_str("short")])])) == {}
    assert [token for row in result["blocks"] for token in row.tokens] == ["short", "long"]


def test_authored_figure_target_binds_the_deployed_html_form() -> None:
    body = _ast([_figure_at("../output/figures/file_inventory.png")])
    source = compile_original_image_alt(body, body)
    assert source["blockers"] == []
    # The source contract keeps the authored form; the witness records the
    # writer's deployed form for the DOM and figure-byte comparisons.
    assert source["images"][0]["native_target"] == "../figures/file_inventory.png"
    dom = {"images": [{"src": "../figures/file_inventory.png", "alt_present": True, "alt": "caption"}]}
    assert inspect_original_image_alt(source, dom)["status"] == "pass"
    dom["images"][0]["src"] = "../output/figures/file_inventory.png"
    assert inspect_original_image_alt(source, dom)["findings"] == [
        {"code": "html.figure.alt-source", "source_id": "image-alt:blocks/0/c/2/0/c/0"}
    ]


def test_math_caption_alias_has_exact_attribute_string_and_distinct_visible_math() -> None:
    caption = [_str("score"), {"t": "Space"}, {"t": "Math", "c": [{"t": "InlineMath"}, r"\alpha_{2}+1"]}]
    body = _ast([_figure(caption)])
    aliases = figure_caption_image_aliases(body)
    assert aliases["blocks/0/c/2/0/c/0"]["expected_alt"] == r"score \alpha_{2}+1"
    source = compile_original_image_alt(body, body)
    assert source["blockers"] == []
    assert source["images"][0]["caption_alias"]["caption_path"] == "blocks/0/c/1/1/0/c"
    dom = {"images": [{"src": "figure.png", "alt_present": True, "alt": r"score \alpha_{2}+1"}]}
    assert inspect_original_image_alt(source, dom)["status"] == "pass"
    dom["images"][0]["alt"] = "score alpha2+1"
    assert inspect_original_image_alt(source, dom)["status"] == "fail"
    glyph = compile_source_character_runs(body)
    assert [row["text"] for row in glyph["runs"]] == ["score"]
    assert any("MathJax shaping/contours" in item for item in glyph["blockers"])
    assert not any("image caption/alternative" in item for item in glyph["blockers"])


@pytest.mark.parametrize(
    "alternative",
    [
        [],
        [{"t": "Code", "c": [["", [], []], "x"]}],
        [{"t": "RawInline", "c": ["html", "x"]}],
        [{"t": "Strong", "c": [_str("x")]}],
    ],
)
def test_unknown_empty_or_rich_nonmodel_caption_alternatives_stay_obligated(alternative: list[dict]) -> None:
    body = _ast([_figure(alternative)])
    assert figure_caption_image_aliases(body) == {}
    assert compile_original_image_alt(body, body)["blockers"]
    assert any("image caption/alternative" in item for item in compile_source_character_runs(body)["blockers"])


def test_nonalias_math_alternative_cannot_borrow_visible_caption_model() -> None:
    figure = _figure([_str("caption")])
    figure["c"][2][0]["c"][0]["c"][1] = [{"t": "Math", "c": [{"t": "InlineMath"}, "2"]}]
    body = _ast([figure])
    assert figure_caption_image_aliases(body) == {}
    assert compile_original_image_alt(body, body)["blockers"]


def test_explicit_alt_override_does_not_acquire_alias_permission() -> None:
    figure = _figure([{"t": "Math", "c": [{"t": "InlineMath"}, "2"]}])
    figure["c"][2][0]["c"][0]["c"][0][2] = [["alt", "override"]]
    body = _ast([figure])
    assert figure_caption_image_aliases(body) == {}
    assert compile_original_image_alt(body, body)["blockers"]


def test_projected_alt_change_is_not_qualified_by_original_alias() -> None:
    original = _ast([_figure([{"t": "Math", "c": [{"t": "InlineMath"}, "2"]}])])
    projected = _ast([_figure([{"t": "Math", "c": [{"t": "InlineMath"}, "3"]}])])
    assert compile_original_image_alt(original, projected)["findings"]


def _table_case() -> tuple:
    original = [{"source_id": "ast:blocks/0", "rows": [{"cells": [{"source_id": "raw-cell"}]}]}]
    filtered = [{"source_id": "ast:blocks/3", "rows": [{"cells": [{"source_id": "cell-a"}, {"source_id": "cell-b"}]}]}]
    native = [{"source_id": "ast:blocks/3", "cells": [{"source_id": "cell-a"}, {"source_id": "cell-b"}]}]
    return (
        "ast:blocks/0",
        [{"kind": "Table", "ast_path": ["blocks", 3]}],
        original,
        filtered,
        native,
        [{"source_id": "ast:blocks/0", "digest": "allocation"}],
        [{"source_digest": "allocation"}],
    )


def test_table_endpoint_uses_filtered_identity_and_retains_original_complete_roster() -> None:
    result = _table_native_projection(*_table_case())
    assert result is not None
    assert result["original_table"]["source_id"] == "ast:blocks/0"
    assert result["table"]["source_id"] == "ast:blocks/3"
    assert result["filtered_ast_path"] == ["blocks", 3]
    assert [cell["source_id"] for cell in result["table"]["cells"]] == ["cell-a", "cell-b"]


@pytest.mark.parametrize("defect", ["raw-path", "missing-cell", "reordered-cells", "repeated-table", "allocation"])
def test_table_projection_cannot_borrow_raw_path_or_partial_native_cells(defect: str) -> None:
    case = _table_case()
    if defect == "raw-path":
        case[1][0]["ast_path"] = ["blocks", 0]
    elif defect == "missing-cell":
        case[4][0]["cells"].pop()
    elif defect == "reordered-cells":
        case[4][0]["cells"].reverse()
    elif defect == "repeated-table":
        case[4].append(case[4][0])
    else:
        case[6][0]["source_digest"] = "other-allocation"
    assert _table_native_projection(*case) is None


@pytest.mark.parametrize("wrapper", [True, False])
def test_generated_multiblock_table_keeps_caption_and_following_prose(wrapper: bool) -> None:
    from infrastructure.reporting.native_code_native_endpoints import selected_ast_roles

    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("pandoc not available on PATH")
    table = b"| Name | Value |\n| --- | --- |\n| sample | -7 |"
    payload = (
        b"```{=tex}\n\\begingroup\\footnotesize\n```\n\n"
        + table
        + b"\n\n: Evidence. {#tbl:source}\n\n```{=tex}\n\\endgroup\n```"
        if wrapper
        else table + b"\n\n**Narrative moves**\n\n**Methods** and evidence"
    )
    before = b"Prior paragraph.\n\n"
    body = before + payload + b"\n\nFollowing paragraph.\n"
    first, last = len(before), len(before) + len(payload)
    marked, anchors = annotate_manuscript_ordinals(
        (body,), ((0, 1, "TABLE", first, last, hashlib.sha256(payload).hexdigest()),)
    )
    assert require_unannotated_parser_bytes(marked[0], body, anchors) == ((first, last),)

    def parse(markdown: bytes) -> bytes:
        return subprocess.run(
            [pandoc, "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"],
            input=markdown,
            capture_output=True,
            check=True,
            timeout=20,
        ).stdout

    actual = parse(body)
    annotated = parse(marked[0])
    (mapping,) = require_complete_ordinal_ast_equivalence(annotated, actual, anchors)
    assert mapping["block_roles"] == (
        ["BeginGroup", "CaptionedTable", "EndGroup"] if wrapper else ["Table", "Para", "Para"]
    )
    roles = selected_ast_roles(actual, mapping)
    assert [row["kind"] for row in roles].count("Table") == 1
    assert set(row["ast_path"][1] for row in roles) == ({2} if wrapper else {1, 2, 3})
    assert all(row["kind"] != "RawBlock" for row in roles)
    for text in (b"-7", b"Evidence." if wrapper else b"Narrative"):
        assert text in annotated
        with pytest.raises(ValueError, match="complete original AST"):
            require_complete_ordinal_ast_equivalence(annotated.replace(text, b"changed"), actual, anchors)
    if wrapper:
        with pytest.raises(ValueError, match="TeX framing"):
            selected_ast_roles(actual.replace(b"footnotesize", b"othercommand"), mapping)


def test_table_grouping_keeps_legacy_roles_and_rejects_foreign_controls() -> None:
    table = b"| A | B |\n| --- | --- |\n| 1 | 2 |\n\n: Evidence. {#tbl:sample}"
    legacy = b"\\begingroup\\footnotesize\n\n" + table + b"\n\n\\endgroup"
    fenced = b"```{=tex}\n\\begingroup\\footnotesize\n```\n\n" + table + b"\n\n```{=tex}\n\\endgroup\n```"

    def mark(body: bytes) -> None:
        annotate_manuscript_ordinals((body,), ((0, 1, "TABLE", 0, len(body), hashlib.sha256(body).hexdigest()),))

    mark(legacy)
    mark(fenced)
    for changed in (
        fenced.replace(b"footnotesize", b"small"),
        fenced.replace(b"=tex", b"=html"),
        fenced.replace(b"endgroup", b"endgroup extra"),
    ):
        with pytest.raises(ValueError):
            mark(changed)


def _duplicate_projection(count: int = 2) -> tuple[bytes, bytes, list[dict]]:
    values = [_str("-7") if index % 2 == 0 else {"t": "Space"} for index in range(2 * count - 1)]
    body = {"t": "Para", "c": values}
    left = _ast([body])
    right = _ast([{"t": "Para", "c": [_str("resolved")]}, body])
    selected = []
    for ordinal, position in enumerate(range(0, 2 * count, 2), 1):
        digest = hashlib.sha256(b"-7").hexdigest()

        def mapping(block: int) -> dict:
            boundary = {"ast_path": ["blocks", block, "c", position, "c"], "kind": "literal-codepoint"}
            return {
                "input_index": 0,
                "ordinal": ordinal,
                "key": "VALUE",
                "payload_sha256": digest,
                "input_payload_byte_range": [3 * ordinal, 3 * ordinal + 2],
                "boundary_kind": "exact-occurrence",
                "start": {**boundary, "offset": 0},
                "end": {**boundary, "offset": 2},
            }

        selected.append(
            {
                "hydration": {"ordinal": ordinal, "key": "VALUE", "replacement_sha256": digest},
                "original_ast": mapping(0),
                "contract_ast": mapping(1),
            }
        )
    return left, right, selected


def test_projected_duplicate_sites_follow_paired_anchors_through_shifted_blocks() -> None:
    left, right, selected = _duplicate_projection()
    pairs = _paired_roles(left, right, selected)
    assert [(a["ast_path"], b["ast_path"]) for group in pairs for a, b in group] == [
        (["blocks", 0, "c", offset], ["blocks", 1, "c", offset]) for offset in (0, 2)
    ]


@pytest.mark.parametrize("defect", ["sign", "offset", "duplicate", "swap", "ordinal", "removed"])
def test_projected_roles_refuse_changed_sign_missing_role_or_equal_value_swaps(defect: str) -> None:
    left, right, selected = _duplicate_projection()
    a, b = [item["contract_ast"] for item in selected]
    if defect == "sign":
        right = right.replace(b"-7", b"+7", 1)
    elif defect == "offset":
        a["start"]["offset"] = 1
    elif defect == "ordinal":
        a["ordinal"] = b["ordinal"]
    elif defect == "removed":
        right = right.replace(b'"Str"', b'"FutureNode"')
    else:
        for side in ("start", "end"):
            saved = a[side]
            a[side] = b[side]
            if defect == "swap":
                b[side] = saved
    with pytest.raises(ValueError):
        _paired_roles(left, right, selected)


def test_one_index_covers_hundreds_of_identical_signed_sites_in_each_fresh_projection() -> None:
    left, right, selected = _duplicate_projection(421)
    pairs = _paired_roles(left, right, selected)
    assert len(pairs) == 421
    assert pairs[-1][0][1]["ast_path"] == ["blocks", 1, "c", 840]
    with pytest.raises(ValueError, match="sign"):
        _paired_roles(left, right.replace(b"-7", b"+7", 1), selected)


def test_unchanged_page_cannot_relabel_a_single_duplicate() -> None:
    left, _, selected = _duplicate_projection()
    isolated = selected[0]
    for side in ("start", "end"):
        isolated["contract_ast"][side]["ast_path"] = ["blocks", 0, "c", 2, "c"]
    with pytest.raises(ValueError, match="projected location"):
        _paired_roles(left, left, [isolated])
