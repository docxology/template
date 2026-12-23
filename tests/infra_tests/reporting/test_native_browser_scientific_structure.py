"""Actual Pandoc/Chromium table, note and alpha-source coverage and replay."""

from __future__ import annotations

import copy
import json
import shutil
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.rendering.web_renderer import WebRenderer
from infrastructure.reporting.native_format_browser_driver import observe as observe_browser
from infrastructure.reporting.native_format_browser_oracles import OBSERVER_SCRIPT, inspect_browser_dom
from infrastructure.reporting.native_format_browser_replay import replay_browser_observation
from infrastructure.reporting.native_format_browser_semantic_controls import alpha_figure_bytes, mutate_html
from infrastructure.reporting.native_format_content_contracts import (
    NativeContentContract,
    SemanticContentContract,
    semantic_content_contract_from_ast,
)
from infrastructure.reporting.native_format_observer_dispatch import _chrome
from infrastructure.reporting.native_format_semantic_original import (
    inspect_original_source,
    observe_original_source,
    replay_original_source,
)
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from tests.infra_tests.reporting._audited_browser_child import audited_browser_artifact

# Portable replay of a retained native receipt needs the externally admitted
# Source and the original launch custodian. Receipt DATA and a bare relocated
# SnapshotReader never hold either, so replay refuses at the first native tool
# receipt. Checks before that point are asserted for their own reason; checks
# after it use private DATA predicates without granting native admission.
UNADMITTED = "externally admitted source and original launch custody"


SOURCE = (
    b"# Invented scientific structure\n\n"
    b"| Invented channel | Invented value |\n|---|---:|\n| A | -9.25 |\n| B | 2.75 |\n\n"
    b"Invented footer reference.[^invented-note]\n\n"
    b"[^invented-note]: Invented footer offset -6.25 mV.\n\n"
    b"![Invented alpha pixels](alpha.png)\n\n![Repeated alpha pixels](alpha.png)\n"
)

FIGURES = (
    "file_inventory",
    "schema_overview",
    "provenance_flow",
    "quality_gate",
    "checksum_verification",
)

SURVIVAL_SOURCE = (
    b"# Data provenance\n\n"
    b"The inventory is reported in @sec:schema, the file map in [@fig:file_inventory], "
    b"the schema in [@fig:schema_overview], provenance in [@fig:provenance_flow], "
    b"quality gates in [@fig:quality_gate], and checksums in [@fig:checksum_verification].\n\n"
    b"![File inventory](../output/figures/file_inventory.png){#fig:file_inventory}\n\n"
    b"![Schema overview](../output/figures/schema_overview.png){#fig:schema_overview}\n\n"
    b"![Provenance flow](../output/figures/provenance_flow.png){#fig:provenance_flow}\n\n"
    b"![Quality gate](../output/figures/quality_gate.png){#fig:quality_gate}\n\n"
    b"![Checksum verification](../output/figures/checksum_verification.png){#fig:checksum_verification}\n\n"
    b"## Schema {#sec:schema}\n\n"
    b"The dataset follows the FAIR principles [@wilkinson2016fair].\n"
)


def _refused_before_custody(reason: str, replay: Callable[[], object]) -> None:
    """Tampered DATA is refused for its own reason, not for absent custody."""
    with pytest.raises(ValueError, match=reason) as refused:
        replay()
    assert not isinstance(refused.value, ProjectionSourceUnsupported)


def _parse(source: Path, *, html: Path | None = None) -> bytes:
    pandoc = shutil.which("pandoc")
    assert pandoc, "actual source parser is required"
    args = [pandoc, str(source), "--from=markdown+tex_math_dollars+raw_tex+header_attributes"]
    args.extend(["--standalone", "--to=html5", "-o", str(html)] if html else ["--to=json"])
    result = run_bounded_subprocess(args, cwd=source.parent, env=build_bounded_env(), timeout=30)
    assert result.returncode == result.original_returncode == 0
    assert not result.timed_out and not result.custody_refused
    return result.stdout.encode()


def _parse_projected(source: Path) -> bytes:
    """Parse the canonical filtered HTML projection: crossrefs become Link anchors."""
    from infrastructure.rendering._pandoc_filters import combined_html_lua_filters

    pandoc = shutil.which("pandoc")
    assert pandoc, "actual source parser is required"
    crossref = shutil.which("pandoc-crossref")
    if crossref is None:
        pytest.skip("pandoc-crossref not available on PATH")
    rendering = Path(__file__).resolve().parents[3] / "infrastructure" / "rendering"
    args = [pandoc, str(source), "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"]
    for filter_path in combined_html_lua_filters(rendering, has_crossref=True):
        args.extend(["--lua-filter", str(filter_path)])
    args.extend(["--filter", crossref, "--metadata=linkReferences=true"])
    result = run_bounded_subprocess(args, cwd=source.parent, env=build_bounded_env(), timeout=30)
    assert result.returncode == result.original_returncode == 0
    assert not result.timed_out and not result.custody_refused
    return result.stdout.encode()


def _nodes(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _nodes(child)


def _survival_fixture(
    source_text: bytes, tmp_path: Path
) -> tuple[tuple[tuple[str, bytes], ...], bytes, bytes, SemanticContentContract]:
    fixture = tmp_path / "output/readiness/survival"
    fixture.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = fixture / "source.md"
    source.write_bytes(source_text)
    sources = ((source.relative_to(tmp_path).as_posix(), source_text),)
    original = _parse(source)
    projected_ast = _parse_projected(source)
    projected = semantic_content_contract_from_ast("invented:html", sources, projected_ast)
    return sources, original, projected_ast, projected


def test_actual_source_census_retains_unknown_descendants_and_footnotes(tmp_path: Path) -> None:
    fixture = tmp_path / "output/readiness/fixture"
    fixture.mkdir(mode=0o700, parents=True)
    source = fixture / "source.md"
    source.write_bytes(SOURCE)
    ast = _parse(source)
    contract = semantic_content_contract_from_ast(
        "invented:html", ((source.relative_to(tmp_path).as_posix(), SOURCE),), ast
    )
    assert not contract.blockers
    assert len(contract.table_sources) == len(contract.footnote_sources) == 1
    assert len(contract.image_sources) == 2
    note = contract.footnote_sources[0]
    assert [token for block in note["blocks"] for token in block["tokens"]] == [
        "Invented",
        "footer",
        "offset",
        "-",
        "6",
        ".",
        "25",
        "mV",
        ".",
    ]
    document = json.loads(ast)
    original = document["blocks"][0]
    document["blocks"][0] = {"t": "UnknownScientificContainer", "c": [original]}
    unknown = semantic_content_contract_from_ast(
        "invented:html", ((source.relative_to(tmp_path).as_posix(), SOURCE),), json.dumps(document).encode()
    )
    assert any("unsupported block UnknownScientificContainer" in item for item in unknown.blockers)
    assert any(item["tag"] == "UnknownScientificContainer" for item in unknown.source_occurrences)
    assert any(item["tag"] == "Header" for item in unknown.source_occurrences)
    assert contract.blocks[0].tokens == unknown.blocks[0].tokens


def test_actual_original_source_receipts_and_portable_replay(tmp_path: Path) -> None:
    fixture = tmp_path / "output/readiness/fixture"
    fixture.mkdir(mode=0o700, parents=True)
    source = fixture / "source.md"
    source.write_bytes(SOURCE)
    ast = _parse(source)
    sources = ((source.relative_to(tmp_path).as_posix(), SOURCE),)
    projected = semantic_content_contract_from_ast("invented:html", sources, ast)
    evidence = tmp_path / "output/readiness/original-observation"
    evidence.mkdir(mode=0o700)
    deadline = time.monotonic() + 60
    bound, raw = observe_original_source(
        tmp_path,
        evidence,
        sources,
        projected,
        env=build_bounded_env(),
        deadline=deadline,
        run_id="d" * 32,
    )
    assert bound.original_source_occurrences and not bound.blockers
    # The retained survival obligation is recomputed from the retained AST bytes
    # with the current implementation, independently of the producer's write.
    retained_ast = SnapshotReader(tmp_path).read(raw["ast"]["path"]).content
    assert inspect_original_source("invented:html", sources, retained_ast, projected) == raw["survival"]

    def replay(receipt: dict[str, Any], *, replay_sources: tuple[tuple[str, bytes], ...] = sources) -> object:
        return replay_original_source(
            tmp_path,
            evidence,
            replay_sources,
            projected,
            receipt,
            SnapshotReader(tmp_path),
            run_id="d" * 32,
            custody={
                "root": str(tmp_path),
                "implementation_root": str(Path(__file__).resolve().parents[3] / "infrastructure"),
            },
            env=build_bounded_env(),
            deadline=deadline,
        )

    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        replay(raw)
    # Receipt bindings and source identity are checked before custody.
    forged_ast = copy.deepcopy(raw)
    forged_ast["ast"]["sha256"] = "0" * 64
    _refused_before_custody("bytes differ from their binding", lambda: replay(forged_ast))
    changed = ((sources[0][0], SOURCE.replace(b"-9.25", b"-8.25")),)
    _refused_before_custody("belongs to another source projection", lambda: replay(raw, replay_sources=changed))
    # A forged survival witness is compared only after the Pandoc receipt is
    # admitted; here it fails closed at the custody gate (the DATA predicate is tested separately).
    forged = copy.deepcopy(raw)
    forged["survival"]["contract"]["source_occurrences"].pop()
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        replay(forged)
    mutated = semantic_content_contract_from_ast("invented:html", sources, ast.replace(b"-9.25", b"-8.25"))
    assert any(
        item["code"] == "html.original.content"
        for item in inspect_original_source(
            "invented:html",
            sources,
            ast,
            mutated,
        )["findings"]
    )


@pytest.mark.parametrize("section", [False, True])
def test_numbered_equations_require_an_exact_source_owned_crossref_projection(tmp_path: Path, section: bool) -> None:
    from infrastructure.reporting.native_format_semantic_original import original_source_bytes
    from infrastructure.rendering._web_source_context import compose_web_source_context, project_source_context_ast

    sources = (
        ("manuscript/first.md", b"Prior section refers to [@eq:second].\n"),
        (
            "manuscript/method.md",
            (
                b"See [@eq:first] and [@eq:second].\n\n"
                b"| Name | Reference |\n|------|-----------|\n"
                b"| One | [@eq:first] |\n| Two | [@eq:second] |\n\n"
                b": Registered equations. {#tbl:register}\n\n"
                b"See also [@tbl:register] for [@eq:first].\n\n"
                b"First statement.\n\n$$\nx + y \\qquad z\n$$ {#eq:first}\n\nFirst explanation.\n\n"
                b"Second statement.\n\n$$\ny=x+1\n$$ {#eq:second}\n\nSecond explanation.\n\n"
                b"Separate display.\n\n$$\nx=1\n$$\n"
            ),
        ),
    )
    bodies = tuple(data for _, data in sources)
    artifact = "section:method.md:html" if section else "manuscript:html"
    owned = sources[1:] if section else sources
    root = tmp_path / "output/readiness/equations"
    root.mkdir(mode=0o700, parents=True)
    source = root / "source.md"
    source.write_bytes(original_source_bytes(owned))
    original = _parse(source)
    source.write_text(compose_web_source_context(bodies), encoding="utf-8")
    filtered = _parse_projected(source)

    def contract(raw: bytes) -> SemanticContentContract:
        selected = project_source_context_ast(raw, bodies, 1 if section else None)
        return semantic_content_contract_from_ast(artifact, sources, selected)

    projected = contract(filtered)
    literal = inspect_original_source(artifact, owned, original, projected)
    assert {"html.original.content", "html.original.math"} <= {item["code"] for item in literal["findings"]}
    survival = inspect_original_source(artifact, owned, original, projected, crossref=(sources, filtered))
    assert survival["status"] == "pass", (survival["findings"], survival["blockers"])
    assert survival["contract"] == literal["contract"]
    authored = next(node["c"][1] for node in _nodes(json.loads(original)["blocks"]) if node.get("t") == "Math")
    assert authored in ("\nx + y \\qquad z\n", "x + y \\qquad z")
    assert projected.mathematical_sources[0][1] == authored + r"\qquad{(1)}"

    for mutation in (
        "formula",
        "wrong-label",
        "wrong-ordinal",
        "double-decoration",
        "extra-class",
        "lost-link",
        "renumbered-link",
        "retargeted-link",
        "moved-cell-link",
        "moved-inline-link",
        "shifted-display",
        "duplicate-owner",
        "moved-display",
        "unrelated-math",
        "adjacent-prose",
        "missing-prose",
    ):
        document = json.loads(filtered)
        blocks = document["blocks"]
        pos = next(i for i, block in enumerate(blocks) if block["t"] == "Para" and block["c"][0]["t"] == "Span")
        span = blocks[pos]["c"][0]["c"]
        tex = span[1][0]["c"]
        link = next(node for node in _nodes(document["blocks"]) if node.get("t") == "Link")
        if mutation == "formula":
            tex[1] = tex[1].replace("x + y", "x - y")
        elif mutation == "wrong-label":
            span[0][0] = "eq:forged"
        elif mutation == "wrong-ordinal":
            tex[1] = tex[1].replace("(1)", "(2)")
        elif mutation == "double-decoration":
            tex[1] += r"\qquad{(1)}"
        elif mutation == "extra-class":
            span[0][1].append("hidden")
        elif mutation == "lost-link":
            link.update({"t": "Str", "c": "2"})
        elif mutation == "renumbered-link":
            link["c"][1][0]["c"] = "1"
        elif mutation == "retargeted-link":
            link["c"][2][0] = "#eq:first"
        elif mutation == "moved-cell-link":
            table = next(block for block in blocks if block["t"] == "Table")
            cells = [
                node["c"]
                for node in _nodes(table)
                if node.get("t") == "Plain"
                and any(item["t"] == "Link" and item["c"][2][0].startswith("#eq:") for item in node["c"])
            ]
            first, second = cells
            assert len(first) == len(second) == 2
            second[:0] = first
            first.clear()
        elif mutation == "moved-inline-link":
            paragraph = next(block["c"] for block in blocks if block["t"] == "Para" and block["c"][0].get("c") == "See")
            assert paragraph[3]["t"] == "Link"
            paragraph[:4] = paragraph[2:4] + paragraph[:2]
        elif mutation == "shifted-display":
            blocks.insert(pos - 1, {"t": "Para", "c": [{"t": "Str", "c": "Added"}]})
        elif mutation == "duplicate-owner":
            blocks.insert(pos, copy.deepcopy(blocks[pos]))
        elif mutation == "moved-display":
            blocks[pos], blocks[pos + 1] = blocks[pos + 1], blocks[pos]
        elif mutation == "unrelated-math":
            next(node for node in _nodes(blocks) if node.get("t") == "Math" and node["c"][1] in ("\nx=1\n", "x=1"))[
                "c"
            ][1] = "x=2"
        elif mutation == "adjacent-prose":
            blocks[pos + 1]["c"].append({"t": "Str", "c": "extra"})
        else:
            blocks.pop(pos + 1)
        changed = json.dumps(document).encode()
        result = inspect_original_source(artifact, owned, original, contract(changed), crossref=(sources, changed))
        assert result["status"] == "fail", mutation
        assert {"code": "html.original.equation"} in result["findings"], mutation
        assert result["contract"] == literal["contract"]
        if mutation == "formula":
            with pytest.raises(ValueError, match="different semantic AST"):
                inspect_original_source(artifact, owned, original, projected, crossref=(sources, changed))


def test_numbered_equation_with_web_projection_keeps_theorem_math_and_original_sign(tmp_path: Path) -> None:
    from infrastructure.rendering._web_markdown_preprocess import html_theorem_blocks
    from infrastructure.rendering._web_source_context import compose_web_source_context, project_source_context_ast

    assert shutil.which("pandoc-crossref"), "numbered display proof needs actual pandoc-crossref"
    text = (
        "\\begin{definition}[Risk]\nFor \\(x > 0\\) take the negative score.\n\\end{definition}\n\n"
        "The score follows.\n\n$$\ny=-x\n$$ {#eq:risk}\n\nThe sign is negative.\n\nSee [@eq:risk].\n"
    )
    bodies = (text.encode(),)
    sources = (("manuscript/score.md", bodies[0]),)
    source = tmp_path / "score.md"
    source.write_bytes(bodies[0])
    original = _parse(source)
    source.write_text(compose_web_source_context((html_theorem_blocks(text).encode(),), boundary_bodies=bodies))
    filtered = _parse_projected(source)

    def check(authored: bytes, comparison: bytes, raw: bytes) -> dict[str, Any]:
        selected = project_source_context_ast(raw, bodies)
        contract = semantic_content_contract_from_ast("manuscript:html", sources, selected)
        return inspect_original_source(
            "manuscript:html", sources, authored, contract, web_comparison_ast=comparison, crossref=(sources, raw)
        )

    result = check(original, original, filtered)
    assert not result["findings"], result["findings"]
    assert result["blockers"], "numbering proof cannot discharge the unsupported raw theorem"
    wrong_sign = original.replace(b"y=-x", b"y=+x")
    for changed in (
        check(wrong_sign, original, filtered),
        check(original, wrong_sign, filtered),
        check(original, original, filtered.replace(b"x > 0", b"x < 0")),
        check(original, original, filtered.replace(b"y=-x", b"y=+x")),
    ):
        assert "html.original.equation" in {item["code"] for item in changed["findings"]}


def test_original_source_preserves_authored_figures_and_resolved_crossreferences(tmp_path: Path) -> None:
    sources, original, _, projected = _survival_fixture(SURVIVAL_SOURCE, tmp_path)
    # The projection keeps the authored `../output/figures/` form; the writer's
    # deployment rebase happens only after Pandoc.
    assert [target for _, target, _ in projected.image_sources] == [f"../output/figures/{name}.png" for name in FIGURES]
    survival = inspect_original_source("invented:html", sources, original, projected)
    assert survival["findings"] == []
    assert survival["status"] == "pass"


def test_original_source_refuses_a_genuinely_missing_or_retargeted_figure(tmp_path: Path) -> None:
    sources, original, projected_ast, projected = _survival_fixture(SURVIVAL_SOURCE, tmp_path)
    identity = projected.image_sources[0][0]
    retargeted = json.loads(projected_ast)
    next(node for node in _nodes(retargeted) if node.get("t") == "Image")["c"][2][0] = "../output/figures/elsewhere.png"
    changed = semantic_content_contract_from_ast("invented:html", sources, json.dumps(retargeted).encode())
    findings = inspect_original_source("invented:html", sources, original, changed)["findings"]
    assert {"code": "html.original.figure", "source_id": identity} in findings
    dropped = json.loads(projected_ast)
    block_index = next(
        index
        for index, block in enumerate(dropped["blocks"])
        if block.get("t") == "Figure" and block["c"][2][0]["c"][0]["c"][2][0] == "../output/figures/file_inventory.png"
    )
    dropped["blocks"].pop(block_index)
    changed = semantic_content_contract_from_ast("invented:html", sources, json.dumps(dropped).encode())
    findings = inspect_original_source("invented:html", sources, original, changed)["findings"]
    assert {"code": "html.original.figure", "source_id": identity} in findings


def test_original_source_refuses_undefined_crossreference_and_changed_bibliographic_key(tmp_path: Path) -> None:
    undefined = SURVIVAL_SOURCE.replace(b"[@fig:provenance_flow]", b"[@sec:missing]")
    sources, original, _, projected = _survival_fixture(undefined, tmp_path)
    findings = inspect_original_source("invented:html", sources, original, projected)["findings"]
    assert {"code": "html.original.reference", "key": "sec:missing"} in [
        {key: row[key] for key in ("code", "key")} for row in findings
    ]
    sources, original, projected_ast, projected = _survival_fixture(SURVIVAL_SOURCE, tmp_path)
    identity = projected.citation_sources[0][0]
    changed_ast = json.loads(projected_ast)
    next(node for node in _nodes(changed_ast) if node.get("t") == "Cite")["c"][0][0]["citationId"] = "someone2020"
    changed = semantic_content_contract_from_ast("invented:html", sources, json.dumps(changed_ast).encode())
    findings = inspect_original_source("invented:html", sources, original, changed)["findings"]
    assert {"code": "html.original.citation", "source_id": identity} in findings


def test_browser_figure_bytes_resolve_the_deployed_source_form(tmp_path: Path) -> None:
    import base64
    from io import BytesIO

    from PIL import Image

    from infrastructure.reporting.native_format_browser_figures import inspect_browser_figures

    figures = tmp_path / "output/readiness/figures"
    figures.mkdir(mode=0o700, parents=True)
    web = tmp_path / "output/readiness/web"
    web.mkdir(mode=0o700, parents=True)
    (web / "index.html").write_text("<!doctype html>", encoding="utf-8")
    with BytesIO() as buffer:
        Image.new("RGBA", (2, 2), (255, 0, 0, 255)).save(buffer, format="PNG")
        png = buffer.getvalue()
    (figures / "figure.png").write_bytes(png)
    with BytesIO() as buffer:
        Image.new("RGBA", (2, 2), (255, 0, 0, 255)).save(buffer, format="PNG")
        screenshot = buffer.getvalue()
    dom = {
        "images": [
            {
                "src": "../figures/figure.png",
                "alt": "",
                "alt_present": True,
                "decoded_png": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
                "box": [0, 0, 2, 2],
                "hidden": False,
                "clipped": False,
                "presentation": {
                    "filter": "none",
                    "transform": "none",
                    "mix_blend_mode": "normal",
                    "object_fit": "fill",
                    "opacity": "1",
                },
                "background_layers": [],
            }
        ]
    }
    contract = SemanticContentContract(
        artifact_id="invented:html",
        sources=(),
        blocks=(),
        blockers=(),
        image_sources=(("ast:blocks/0/c/2/0/c/0", "../output/figures/figure.png", ""),),
    )
    reader = SnapshotReader(tmp_path)
    artifact = reader.read("output/readiness/web/index.html")
    observation = inspect_browser_figures(dom, screenshot, contract, artifact, reader)
    assert observation["findings"] == []
    assert observation["blockers"] == []
    assert observation["figures"][0]["source"]["path"] == "output/readiness/figures/figure.png"


def test_original_source_links_crossref_ranges_apart_from_an_undefined_middle(tmp_path: Path) -> None:
    ranged = SURVIVAL_SOURCE.replace(
        b"the schema in [@fig:schema_overview], provenance in [@fig:provenance_flow], "
        b"quality gates in [@fig:quality_gate]",
        b"the schema, provenance and quality gates in [@fig:schema_overview; @fig:provenance_flow; @fig:quality_gate]",
    )
    sources, original, _, projected = _survival_fixture(ranged, tmp_path)
    # pandoc-crossref collapses a three-figure run to "figs. 2-4" and links only
    # the endpoints; the bracketed middle reference is still resolved.
    assert inspect_original_source("invented:html", sources, original, projected)["findings"] == []
    broken = ranged.replace(b"@fig:provenance_flow;", b"@fig:missing;")
    sources, original, _, projected = _survival_fixture(broken, tmp_path)
    findings = inspect_original_source("invented:html", sources, original, projected)["findings"]
    assert [(row["code"], row.get("key")) for row in findings] == [("html.original.reference", "fig:missing")]


@pytest.mark.timeout(240)
@pytest.mark.parametrize(
    "name,expected",
    [
        ("baseline-structure", None),
        ("changed-table-cell", "html.table.content"),
        ("changed-table-span", "html.table.span"),
        ("reordered-table-cell", "html.table.content"),
        ("hidden-table-cell", "html.table.visibility"),
        ("changed-footnote", "html.footnote.content"),
        ("hidden-footnote", "html.footnote.visibility"),
        ("wrong-footnote-target", "html.footnote.target"),
        ("opaque-footnote", "html.visual.invisible"),
        ("changed-alpha-pixel", "html.figure.pixels"),
        ("opaque-alpha-figure", "html.figure.visual"),
    ],
)
def test_actual_structure_and_alpha_browser_controls(tmp_path: Path, name: str, expected: str | None) -> None:
    fixture = tmp_path / "output/readiness/fixture"
    fixture.mkdir(mode=0o700, parents=True)
    source = fixture / "source.md"
    source.write_bytes(SOURCE)
    ast = _parse(source)
    contract = semantic_content_contract_from_ast(
        "invented:html", ((source.relative_to(tmp_path).as_posix(), SOURCE),), ast
    )
    original = fixture / "original.html"
    _parse(source, html=original)
    for filename, mutant in (("alpha.png", False), ("wrong-alpha.png", True)):
        (fixture / filename).write_bytes(alpha_figure_bytes(mutant=mutant))
    original.write_text(mutate_html(original.read_text(), name))
    snapshot = SnapshotReader(tmp_path).read(original.relative_to(tmp_path).as_posix())
    evidence = tmp_path / "output/readiness/observation"
    evidence.mkdir(mode=0o700)
    # The HTML parent custodian requires an interpreter that installed the
    # executed-bytecode audit before importing the SDK, as trusted launchers do.
    raw = audited_browser_artifact(
        tmp_path,
        evidence,
        snapshot.relative,
        sources=(source.relative_to(tmp_path).as_posix(),),
        artifact_id="invented:html",
        ast=ast,
        workspace=tmp_path / "audited-child",
        deadline=time.monotonic() + 120,
        run_id="d" * 32,
    )
    # Preserve only retained observation custody; retired browser caches are not
    # inputs to replay and can be removed from this disposable test root.
    for width in (390, 1280):
        shutil.rmtree(evidence / f"profile-{width}")
    assert not raw["blockers"]
    for viewport in raw["viewports"]:
        codes = {finding["code"] for finding in viewport["findings"]}
        assert not codes if expected is None else expected in codes, codes
        assert len(viewport["figures"]["figures"]) == 2
        assert len(viewport["structure"]["tables"]) == len(viewport["structure"]["footnotes"]) == 1
    # Independent parsing uses the current implementation and retained bytes,
    # not producer outcomes or an equal-writer assertion. Each retained DOM
    # independently recomputes the exact structure witness it was bound to.
    independent = semantic_content_contract_from_ast(
        "invented:html", ((source.relative_to(tmp_path).as_posix(), SOURCE),), _parse(source)
    )
    assert independent.to_dict() == contract.to_dict()
    for viewport in raw["viewports"]:
        assert inspect_browser_dom(viewport["dom"], independent, None)["structure"] == viewport["structure"]

    def replay(observation: dict[str, Any], replay_contract: NativeContentContract = independent) -> object:
        return replay_browser_observation(
            tmp_path,
            evidence,
            snapshot,
            replay_contract,
            observation,
            SnapshotReader(tmp_path),
            run_id="d" * 32,
            custody={
                "root": str(tmp_path),
                "implementation_root": str(Path(__file__).resolve().parents[3] / "infrastructure"),
            },
            runtime={"executable": sys.executable},
        )

    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        replay(raw)
    # Removing a source cell changes the source contract, which is compared
    # before custody: the retained native receipt cannot be reused for it.
    removed = tmp_path / "removed-cell/source.md"
    removed.parent.mkdir()
    removed_bytes = SOURCE.replace(b"| B | 2.75 |\n", b"")
    removed.write_bytes(removed_bytes)
    without_cell = semantic_content_contract_from_ast(
        "invented:html", ((source.relative_to(tmp_path).as_posix(), removed_bytes),), _parse(removed)
    )
    assert without_cell.digest != independent.digest
    _refused_before_custody("source/policy identity changed", lambda: replay(raw, without_cell))
    # A forged structure witness is compared only after the native browser
    # receipt is admitted; here it fails closed at the custody gate (the DATA predicate is tested separately).
    forged = copy.deepcopy(raw)
    forged["viewports"][0]["structure"]["tables"][0]["cells"].pop()
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        replay(forged)


@pytest.mark.timeout(240)
@pytest.mark.parametrize("obligation", ["forged-original-survival-witness", "forged-browser-structure-witness"])
def test_forged_semantic_witness_rejection_needs_original_launch_custody(tmp_path: Path, obligation: str) -> None:
    """Real retained candidate DATA exercises the shared post-admission predicate.

    These pure comparisons grant no Source or Original capability. The complete
    replay still refuses both genuine and tampered DATA without launch custody.
    """
    from infrastructure.reporting.native_format_semantic_original import _validate_survival_candidate_witness
    from infrastructure.reporting.native_format_browser_replay import _validate_browser_candidate_semantic_witness
    from infrastructure.reporting.native_format_browser_oracles import inspect_browser_pixels
    from infrastructure.reporting.native_format_browser_figures import inspect_browser_figures

    fixture = tmp_path / "output/readiness/fixture"
    fixture.mkdir(mode=0o700, parents=True)
    source = fixture / "source.md"
    source.write_bytes(SOURCE)
    ast = _parse(source)
    sources = ((source.relative_to(tmp_path).as_posix(), SOURCE),)
    contract = semantic_content_contract_from_ast("invented:html", sources, ast)
    evidence = tmp_path / "output/readiness/observation"
    evidence.mkdir(mode=0o700)
    deadline = time.monotonic() + 120
    if obligation == "forged-original-survival-witness":
        _, raw = observe_original_source(
            tmp_path, evidence, sources, contract, env=build_bounded_env(), deadline=deadline, run_id="d" * 32
        )
        retained_ast = SnapshotReader(tmp_path).read(raw["ast"]["path"]).content
        independent = inspect_original_source(contract.artifact_id, sources, retained_ast, contract)
        _validate_survival_candidate_witness(raw["survival"], independent)
        forged = copy.deepcopy(raw)
        forged["survival"]["contract"]["source_occurrences"].pop()
        with pytest.raises(ValueError, match="occurrence/survival obligations changed") as refused:
            _validate_survival_candidate_witness(forged["survival"], independent)
        assert not isinstance(refused.value, ProjectionSourceUnsupported)
        for candidate in (raw, forged):
            with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
                replay_original_source(
                    tmp_path,
                    evidence,
                    sources,
                    contract,
                    candidate,
                    SnapshotReader(tmp_path),
                    run_id="d" * 32,
                    custody={"root": str(tmp_path)},
                    env=build_bounded_env(),
                    deadline=deadline,
                )
    else:
        original = fixture / "original.html"
        _parse(source, html=original)
        (fixture / "alpha.png").write_bytes(alpha_figure_bytes())
        snapshot = SnapshotReader(tmp_path).read(original.relative_to(tmp_path).as_posix())
        raw = audited_browser_artifact(
            tmp_path,
            evidence,
            snapshot.relative,
            sources=(sources[0][0],),
            artifact_id=contract.artifact_id,
            ast=ast,
            workspace=tmp_path / "audited-child",
            deadline=deadline,
            run_id="d" * 32,
        )
        assert not raw["blockers"]
        forged = copy.deepcopy(raw)
        for viewport, changed in zip(raw["viewports"], forged["viewports"], strict=True):
            independent = inspect_browser_dom(viewport["dom"], contract, None)
            reader = SnapshotReader(tmp_path)
            pixels = reader.read(viewport["screenshot"]["path"]).content
            localized = inspect_browser_pixels(viewport["dom"], pixels, independent["source_text_indices"])
            figures = inspect_browser_figures(viewport["dom"], pixels, contract, snapshot, reader)
            independent["findings"].extend(figures["findings"])
            independent["blockers"].extend(figures["blockers"])
            independent["findings"].extend(localized["findings"])
            independent["blockers"].extend(localized["blockers"])
            independent["status"] = (
                "fail" if independent["findings"] else "blocked" if independent["blockers"] else independent["status"]
            )
            _validate_browser_candidate_semantic_witness(viewport, independent)
            changed["structure"]["tables"][0]["cells"].pop()
            with pytest.raises(ValueError, match="semantic/layout observations differ") as refused:
                _validate_browser_candidate_semantic_witness(changed, independent)
            assert not isinstance(refused.value, ProjectionSourceUnsupported)
        for candidate in (raw, forged):
            with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
                replay_browser_observation(
                    tmp_path,
                    evidence,
                    snapshot,
                    contract,
                    candidate,
                    SnapshotReader(tmp_path),
                    run_id="d" * 32,
                    custody={"root": str(tmp_path)},
                    runtime={"executable": sys.executable},
                )


@pytest.mark.timeout(240)
def test_shared_html_figure_sizing_keeps_narrow_figures_proportional(tmp_path: Path) -> None:
    fixture = tmp_path / "output/readiness/fixture"
    fixture.mkdir(mode=0o700, parents=True)
    source = fixture / "source.md"
    source.write_text(
        "# Responsive figures\n\n"
        "![Figure with an authored height](authored.png){height=60mm}\n\n"
        "![Figure with no authored height](natural.png)\n",
        encoding="utf-8",
    )
    figure = alpha_figure_bytes()
    (fixture / "authored.png").write_bytes(figure)
    (fixture / "natural.png").write_bytes(figure)
    original = fixture / "original.html"
    _parse(source, html=original)
    WebRenderer._embed_css(original)
    assert 'style="height:60mm"' in original.read_text(encoding="utf-8")

    # This is a writer layout check. The scientific source-paint witness
    # requires unscaled pixels and is exercised by the controls above.
    observer = tmp_path / "observer.js"
    observer.write_text(OBSERVER_SCRIPT.removeprefix("\n<script>\n").removesuffix("\n</script>\n"), encoding="utf-8")
    chrome = Path(_chrome(build_bounded_env()))
    deadline = time.monotonic() + 120
    viewports = []
    for width in (390, 1280):
        output = tmp_path / f"geometry-{width}.json"
        observed = observe_browser(
            chrome,
            original,
            tmp_path / f"profile-{width}",
            width,
            output,
            deadline=deadline,
            observer_script=observer,
            asset_root=fixture,
        )
        dom = observed["dom"]
        assert dom["width"] == width and observed["browser_original_exit"] == 0
        viewport = {"width": width, "images": dom["images"]}
        output.write_text(json.dumps(viewport), encoding="utf-8")
        viewports.append(viewport)

    for dom in viewports:
        images = {image["src"]: image for image in dom["images"]}
        assert set(images) == {"authored.png", "natural.png"}
        for image in images.values():
            assert image["complete"] and (image["width"], image["height"]) == (160, 80)
            width, height = image["box"][2:]
            assert width > 0
            expected_height = width * image["height"] / image["width"]
            assert height == pytest.approx(expected_height, rel=0.02), (dom["width"], image["src"])
        if dom["width"] == 1280:
            assert images["authored.png"]["box"][3] == pytest.approx(60 * 96 / 25.4, abs=1)
