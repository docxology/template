"""Actual Pandoc note, checkbox, definition list and inline-style regressions."""

from __future__ import annotations

import copy
import shutil
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.rendering._web_postprocess import (
    _FragmentDocument,
    enhance_accessibility,
    resolve_split_page_fragments,
)
from infrastructure.rendering._web_source_context import (
    compose_web_source_context,
    project_source_context_ast,
    split_canonical_html,
)
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_browser_oracles import _browser_tokens
from infrastructure.reporting.native_format_browser_structure import inspect_browser_structure
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_html_column_allocation import (
    compile_column_allocation,
    inspect_column_allocation,
)
from infrastructure.reporting.native_format_html_glyph_contours import compile_source_character_runs
from infrastructure.reporting.native_format_html_source_styles import compile_source_html_styles
from infrastructure.reporting.native_format_html_style_calibration import source_style_markup
from infrastructure.reporting.native_format_html_local_paint import inspect_local_paint
from infrastructure.reporting.native_format_html_task_controls import inspect_task_ink, task_placements
from infrastructure.reporting.native_format_html_text_edition import resolve_text_edition
from infrastructure.reporting.native_html_section_links import (
    bind_section_links,
    inspect_section_links,
    link_placements,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _render(root: Path, bodies: tuple[bytes, ...]) -> tuple[bytes, str]:
    pandoc = shutil.which("pandoc")
    assert pandoc
    path = root / "source.md"
    path.write_text(compose_web_source_context(bodies), encoding="utf-8")

    def convert(fmt: str, *extra: str) -> str:
        job = run_bounded_subprocess(
            [pandoc, str(path), "--from=markdown", "--to=" + fmt, *extra],
            cwd=root,
            env=build_bounded_env(),
            timeout=30,
        )
        assert not job.custody_refused and not job.timed_out
        assert job.returncode == job.original_returncode == 0
        return job.stdout

    return convert("json").encode(), convert("html5", "--standalone", "--metadata=pagetitle:Notes")


def test_prose_link_swaps_fail_in_the_index_and_split_abstract(tmp_path: Path) -> None:
    abstract = Path("projects/templates/template_prose_project/manuscript/00_abstract.md")
    sources = ((abstract.as_posix(), abstract.read_bytes()), ("later.md", b"[Other](https://example.org/elsewhere)\n"))
    bodies = tuple(body for _, body in sources)
    raw, html = _render(tmp_path, bodies)
    combined, pages = split_canonical_html(html, bodies)
    for selected, artifact, markup in (
        (None, "manuscript:html", combined),
        (0, "section:00_abstract.md:html", pages[0]),
    ):
        ast = project_source_context_ast(raw, bodies, selected)
        contract = semantic_content_contract_from_ast(artifact, sources, ast)
        anchors = _FragmentDocument(markup).anchors
        links = [href for _, _, href in anchors]
        assert len(links) == (4 if selected is None else 3)
        assert not inspect_section_links(contract, ["#skip", *links, "../figures/chart.png"])
        # Exchanging these two genuine destinations preserves the entire set.
        swapped = [links[0], links[2], links[1], *links[3:]]
        assert {row["code"] for row in inspect_section_links(contract, swapped)} == {"html.link.section-order"}
        assert inspect_section_links(contract, [*links, links[-1]])

        labels = [markup[offset + len(tag) :].split("</a>", 1)[0] for offset, tag, _ in anchors]
        placements = [
            {"href": href, "text": labels[i], "text_indices": [i], "interactive": True, "box": [1, i * 20, 230, 16]}
            for i, href in enumerate(links)
        ]
        dom: dict[str, Any] = {
            "links": links,
            "text": [{"text": label} for label in labels],
            "link_placements": placements,
            "width": 390,
            "height": 900,
        }
        required: set[int] = set()
        assert not link_placements(contract, dom, required)
        assert required == set(range(len(links)))
        assert link_placements(contract, {**dom, "links": swapped}, set())
        for change in ({"text": labels[2]}, {"text_indices": [2]}, {"interactive": False}, {"hidden": True}):
            altered = copy.deepcopy(dom)
            altered["link_placements"][1].update(change)
            assert link_placements(contract, altered, set())


def test_pitch_tree_link_binds_the_public_project_landing_document(tmp_path: Path) -> None:
    from infrastructure.rendering._web_links import rewrite_repository_links

    project = Path("projects/templates/template_pitch_deck")
    chapter = project / "manuscript/00_abstract.md"
    landing = Path("projects/templates/template_template/README.md")
    for path in (chapter, landing, Path("CITATION.cff")):
        (tmp_path / path).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(path, tmp_path / path)
    sources = ((chapter.as_posix(), chapter.read_bytes()),)
    bodies = (sources[0][1],)
    raw, html = _render(tmp_path, bodies)
    artifact = NativeArtifact("manuscript:html", "html", (project / "output/web/index.html").as_posix())
    page = tmp_path / artifact.path
    page.parent.mkdir(parents=True)
    page.write_text(split_canonical_html(html, bodies)[0])
    rewrite_repository_links(page, repository_root=tmp_path, rendered_sources={tmp_path / chapter: "index.html"})
    links = [href for _, _, href in _FragmentDocument(page.read_text()).anchors]
    assert links == ["https://github.com/docxology/template/tree/main/projects/templates/template_template/"]
    contract = semantic_content_contract_from_ast(artifact.id, sources, project_source_context_ast(raw, bodies))

    def bind(reader: SnapshotReader):
        scope = project.relative_to("projects").as_posix()
        return bind_section_links(contract, artifact, scope, sources, raw, reader, deadline=time.monotonic() + 20)

    reader = SnapshotReader(tmp_path)
    bound = bind(reader)
    assert not inspect_section_links(bound, links)
    assert bound.repository_links[0][2:] == (landing.as_posix(), reader.read(landing.as_posix()).sha256)
    assert inspect_section_links(bound, [links[0].replace("/tree/", "/blob/")])
    assert inspect_section_links(bound, [links[0].rstrip("/")])
    (tmp_path / landing).write_text("Changed landing page")
    assert not reader.unchanged()
    assert bind(SnapshotReader(tmp_path)).repository_links != bound.repository_links
    (tmp_path / landing).unlink()
    with pytest.raises(ValueError, match="landing document"):
        bind(SnapshotReader(tmp_path))
    (tmp_path / landing).symlink_to(tmp_path / chapter)
    with pytest.raises(ValueError, match="symlink"):
        bind(SnapshotReader(tmp_path))


def test_gallery_roles_and_table_widths(tmp_path: Path) -> None:
    manuscript = Path("projects/templates/template_textbook/manuscript")
    gallery = manuscript / "appendices/appendix_format_gallery.md"
    excerpt = gallery.read_text(encoding="utf-8").split("## 5.")[0].encode()
    bodies = (excerpt,)
    raw, html = _render(tmp_path, bodies)
    page = project_source_context_ast(raw, bodies)
    edition = resolve_text_edition(raw, bodies, None, page)
    profile = compile_source_html_styles(
        Path("infrastructure/rendering/ide_style.css").read_bytes(), (manuscript / "config.yaml").read_bytes()
    )
    runs = compile_source_character_runs(page, source_styles=profile, edition=edition)
    assert [item["checked"] for item in runs["tasks"]] == [True, True, False, False]
    assert not any("☒" in item["text"] or "☐" in item["text"] for item in runs["runs"])
    assert html.count('<input type="checkbox"') == len(runs["tasks"])
    assert not any("inline presentation" in issue or "DefinitionList" in issue for issue in runs["blockers"])
    roles = [item["source_style"]["inline_roles"] for item in runs["runs"]]
    for role in (
        {"script": ["sub", "sub"]},
        {"script": ["sup", "super"]},
        {"strike": "line-through"},
        {"definition": "dd", "link": "underline"},
        {"definition": "dt"},
        {"link": "none"},
    ):
        assert role in roles
    profile["font_provider"] = "source-web-font-assets-v1"
    runs["source_style_profile"] = profile
    probe = source_style_markup({"characters": runs}, deadline=time.monotonic() + 20)
    for tag in (b"<sub>", b"<sup>", b"<del>", b"<dt>", b"<dd>", b'<nav id="TOC">'):
        assert tag in probe
    semantic = semantic_content_contract_from_ast("manuscript:html", ((str(gallery), excerpt),), page)
    assert len(semantic.table_sources) >= 2
    grid = semantic.table_sources[1]
    assert [col["width"] for col in grid["column_specs"]] == pytest.approx([17 / 72, 33 / 72, 17 / 72])
    evidence = compile_column_allocation(grid, grid, deadline=time.monotonic() + 20)
    assert not evidence["findings"] and not evidence["blockers"]
    assert evidence["table_percent"] == 93 and '<table style="width:93%;">' in html
    assert evidence["fractions"] == pytest.approx([23 / 91, 45 / 91, 23 / 91])


def test_fractional_grid_requires_original_width_container_and_every_cell() -> None:
    deadline = time.monotonic() + 10
    source = {
        "source_id": "grid",
        "column_specs": [{"width": 0.28}, {"width": 0.47}],
        "rows": [{"cells": [{"col_span": 1, "row_span": 1}] * 2}],
    }
    plan = compile_column_allocation(source, source, deadline=deadline)
    edges = {
        "display": "table",
        "min_width": "0px",
        "max_width": "none",
        "borders": [0] * 4,
        "padding": [0] * 4,
        "direction": "ltr",
        "writing_mode": "horizontal-tb",
        "transform": "none",
    }
    allocation = {
        **edges,
        "table_layout": "fixed",
        "border_collapse": "separate",
        "border_spacing": "0px",
        "declared": "75%",
        "container": {"plain": True, "box": [16, 0, 315, 30], "outer": 315, "client": 300},
    }
    columns = [
        {"style_width": "28%", "box": [16, 0, 84, 30]},
        {"style_width": "47%", "box": [100, 0, 141, 30]},
    ]
    cells = [
        {"allocation": {**edges, "display": "table-cell"}, "box": list(col["box"]), "row_span": 1, "col_span": 1}
        for col in columns
    ]
    actual: dict[str, Any] = {
        "box": [16, 0, 225, 30],
        "allocation": allocation,
        "colgroup": columns,
        "rows": [{"cells": cells}],
    }
    assert inspect_column_allocation(plan, actual, deadline=deadline)["status"] == "pass"
    for mutate in (
        lambda row: row["allocation"].pop("container"),
        lambda row: row["allocation"]["container"].update(client=315),
        lambda row: row["allocation"].update(declared="74%"),
        lambda row: row["colgroup"][1].update(style_width="48%"),
        lambda row: row["rows"][0]["cells"].pop(),
        lambda row: row["rows"].pop(),
    ):
        broken = copy.deepcopy(actual)
        mutate(broken)
        assert inspect_column_allocation(plan, broken, deadline=deadline)["status"] == "fail"


def test_standalone_note_selector_shares_only_the_return_arrows_ink() -> None:
    label = "\u21a9\ufe0e"
    chars: list[dict[str, Any]] = [
        {"character": c, "offset_utf16": i, "boxes": [[2, 2, 10, 10]]} for i, c in enumerate(label)
    ]
    row = {"text": label, "characters": chars, "footnote_id": "fn1"}
    link = {"text": label, "text_indices": [0]}
    dom: dict[str, Any] = {
        "text": [row],
        "footnotes": [{"id": "fn1", "backlinks": [link]}],
        "math": [],
        "math_leaf_census": [],
    }
    page = Image.new("RGB", (16, 16), "white")
    blank, painted = BytesIO(), BytesIO()
    page.save(blank, "PNG")
    page.putpixel((5, 6), (0, 0, 0))
    page.save(painted, "PNG")
    ink = inspect_local_paint(dom, painted.getvalue(), [0])
    assert not ink["findings"] and not ink["blockers"]
    assert inspect_local_paint(dom, blank.getvalue(), [0])["findings"]
    assert inspect_local_paint({**dom, "footnotes": []}, painted.getvalue(), [0])["blockers"]
    chars[1]["boxes"] = [[3, 2, 10, 10]]
    assert inspect_local_paint(dom, painted.getvalue(), [0])["findings"]
    chars[1]["boxes"] = chars[0]["boxes"]
    chars[1]["character"] = "x"
    row["text"] = link["text"] = "\u21a9x"
    assert inspect_local_paint(dom, painted.getvalue(), [0])["blockers"]


def test_tasks_require_visible_label_state_and_original_paint() -> None:
    expected = [{"source_id": "entry", "checked": True, "label": "Prepare"}]
    row = {"text": "Prepare", "task_marker": "☒", "hidden": False, "clipped": False, "boxes": [[32, 5, 40, 16]]}
    control = {
        "text_indices": [0],
        "checked": True,
        "complete": True,
        "label": "Prepare",
        "hidden": False,
        "clipped": False,
        "box": [8, 6, 12, 13],
    }
    dom = {"width": 390, "height": 900, "text": [row], "task_controls": [control]}
    tasks = task_placements(expected, dom)
    assert _browser_tokens([row]) == (["☒", "Prepare"], [[0], [0]])
    for change in ({"checked": False}, {"label": "Other"}, {"hidden": True}, {"box": [8, 106, 12, 13]}):
        with pytest.raises(ValueError):
            task_placements(expected, {**dom, "task_controls": [{**control, **change}]})
    with pytest.raises(ValueError):
        task_placements(expected, {**dom, "text": [{**row, "task_marker": "☐"}]})
    with pytest.raises(ValueError):
        task_placements(expected, {**dom, "task_controls": []})
    blank = Image.new("RGB", (390, 900), "white")
    tick = blank.copy()
    tick.putpixel((12, 14), (0, 0, 0))
    assert not inspect_task_ink(tasks, tick, tick)
    assert inspect_task_ink(tasks, tick, blank)
    assert inspect_task_ink(tasks, blank, blank)


def test_split_notes_verify_the_retained_index_and_reference_ordinal(tmp_path: Path) -> None:
    scope = "templates/template_textbook"
    project = tmp_path / "projects" / scope
    web, manuscript = project / "output/web", project / "manuscript"
    manuscript.mkdir(parents=True)
    web.mkdir(parents=True)
    (manuscript / "config.yaml").write_text("render: {formats: {html: true}}\n")
    bodies = (b"Earlier.[^one]\n\n[^one]: Prior note.\n", b"Later.[^two]\n\n[^two]: Signed note -2.\n")
    sources = []
    pages = []
    for name, body in zip(("01_first", "02_second"), bodies, strict=True):
        path = manuscript / (name + ".md")
        path.write_bytes(body)
        sources.append((path.relative_to(tmp_path).as_posix(), body))
        pages.append(web / f"manuscript__{name}.html")
    raw, html = _render(tmp_path, bodies)
    index, sections = split_canonical_html(html, bodies)
    combined = web / "index.html"
    for path, content in zip([combined, *pages], (index, *sections), strict=True):
        path.write_text(content)
        enhance_accessibility(path)
        rendered = path.read_bytes()
        enhance_accessibility(path)
        assert path.read_bytes() == rendered
    resolve_split_page_fragments(combined, tuple(pages))
    assert "Back to reference 2" in combined.read_text() and "↩" not in combined.read_text()
    assert 'href="index.html#fn2"' in pages[1].read_text() and "Signed note" not in pages[1].read_text()
    for selected, numbers in ((None, (1, 2)), (1, (2,))):
        projected = project_source_context_ast(raw, bodies, selected)
        edition = resolve_text_edition(raw, bodies, selected, projected)
        assert edition.note_numbers == numbers
        runs = compile_source_character_runs(projected, edition=edition)
        assert [r["text"] for r in runs["runs"] if r["source_id"].endswith("/reference")] == list(map(str, numbers))
        text = " ".join(row["text"] for row in runs["runs"])
        assert ("Back to reference 2" in text) is (selected is None)
        assert ("Signed" in text) is (selected is None)
    artifact = NativeArtifact("section:02_second.md:html", "html", pages[1].relative_to(tmp_path).as_posix())
    contract = semantic_content_contract_from_ast(artifact.id, tuple(sources), projected)

    def bind():
        return bind_section_links(
            contract, artifact, scope, tuple(sources), raw, SnapshotReader(tmp_path), deadline=time.monotonic() + 20
        )

    bound = bind()
    reference = {
        "text_indices": [0],
        "target": "index.html#fn2",
        "text": "2",
        "id": "fnref2",
        "keyboard": True,
        "hidden": False,
        "clipped": False,
        "box": [24, 42, 7, 12],
    }
    dom: dict[str, Any] = {
        "text": [{"text": "2"}],
        "tables": [],
        "footnote_refs": [reference],
        "footnotes": [],
        "width": 390,
        "height": 900,
    }
    assert not inspect_browser_structure(dom, bound)["findings"]
    changed = copy.deepcopy(dom)
    changed["footnote_refs"][0]["target"] = "index.html#fn1"
    assert inspect_browser_structure(changed, bound)["findings"][0]["code"] == "html.footnote.target"
    for path, before, after in (
        (combined, 'id="fn2"', 'id="fn3"'),
        (combined, 'href="#fn2"', 'href="#fn1"'),
        (pages[1], 'href="index.html#fn2"', 'href="index.html#fn1"'),
    ):
        content = path.read_text()
        assert content.count(before) == 1
        path.write_text(content.replace(before, after))
        with pytest.raises(ValueError):
            bind()
        path.write_text(content)
