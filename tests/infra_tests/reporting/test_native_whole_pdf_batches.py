"""Real page mutations, disjoint batch effects and Source break anchors."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from io import BytesIO
from pathlib import Path

import pytest

from infrastructure.reporting.native_format_content_contracts import ContentBlock
from infrastructure.reporting.native_format_pdf_layout_roles import raw_visible_content
from infrastructure.reporting.native_format_pdf_oracles import inspect_pdf_content
from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity
from infrastructure.reporting.native_format_pdf_semantic_plan import PDFSemanticPlan, compile_pdf_semantic_plan
from infrastructure.reporting.native_format_pdf_source_layout import inspect_pdf_source_pagebreaks
from infrastructure.reporting.native_pdf_stream_decode import _bounded_predictor
from infrastructure.reporting.native_pdf_whole_batches import batch_members, batch_outcomes, whole_pdf_batches
from infrastructure.reporting.native_pdf_whole_control_effect import (
    _page_text_census_matches,
    inspect_whole_pdf_native_effect,
)
from infrastructure.reporting.native_pdf_whole_controls import (
    compile_whole_pdf_control_requirements,
    mutate_whole_pdf_native,
)
from infrastructure.reporting.native_pdf_whole_diagnostics import (
    check_pdf_source_join,
    manuscript_control_residuals,
    pdf_writer_suite,
    whole_pdf_diagnostics,
    writer_controls,
)


def _pdf() -> bytes:
    from reportlab.pdfgen.canvas import Canvas

    body = BytesIO()
    canvas = Canvas(body, pagesize=(300, 240), invariant=True, pageCompression=1)
    for number in range(2):
        canvas.setFont("Helvetica", 12)
        canvas.drawString(20, 180, "Alpha")
        canvas.drawString(140, 180, "Bravo")
        canvas.drawString(20, 45, f"Page {number + 1}")
        canvas.showPage()
    canvas.save()
    return body.getvalue()


def _raster(folder: Path, name: str, pdf: bytes) -> tuple[bytes, ...]:
    executable = shutil.which("pdftoppm")
    assert executable, "whole PDF raster controls require Poppler pdftoppm"
    subprocess.run(
        [executable, "-r", "150", "-png", "-", str(folder / name)],
        input=pdf,
        capture_output=True,
        check=True,
        timeout=10,
    )
    return tuple(path.read_bytes() for path in sorted(folder.glob(f"{name}-*.png")))


def _requirements(pdf: bytes, deadline: float) -> dict:
    import pdfplumber

    with pdfplumber.open(BytesIO(pdf)) as native:
        words = [
            {
                "word_index": i * 2 + j,
                "page": i + 1,
                "box_pt": [word[k] for k in ("x0", "top", "x1", "bottom")],
            }
            for i, page in enumerate(native.pages)
            for j, word in enumerate(page.extract_words()[:2])
        ]
    text = tuple(ContentBlock(f"word-{index}", "body", 0, ("Alpha",)) for index in range(5))
    plan = PDFSemanticPlan("manuscript:pdf", "a" * 64, (), text, (), (), (), ())
    literal = {
        "pages": [{"page": 1}, {"page": 2}],
        "supported_words": words,
        # The repeated box must have its own mutation and independent effect.
        "matches": [{"block_id": block.id, "word_indices": [i % 4]} for i, block in enumerate(text)],
    }
    return compile_whole_pdf_control_requirements(
        plan,
        {
            "pdf_sha256": hashlib.sha256(pdf).hexdigest(),
            "source_plan_digest": plan.digest,
            "literal": literal,
            "figures": {"figures": []},
            "tables": {"rows": []},
        },
        deadline=deadline,
    )


def test_rotation_allows_layout_regrouping_only_when_glyph_count_is_preserved() -> None:
    original = {"char": 10, "textlinehorizontal": 3, "textboxhorizontal": 1}
    regrouped = {"char": 10, "textlinehorizontal": 2, "textboxhorizontal": 1}
    assert _page_text_census_matches(
        rotation_target=True,
        original_counts=original,
        mutant_counts=regrouped,
        original_census="a",
        mutant_census="b",
    )
    assert not _page_text_census_matches(
        rotation_target=True,
        original_counts=original,
        mutant_counts={**regrouped, "char": 9},
        original_census="a",
        mutant_census="b",
    )
    assert not _page_text_census_matches(
        rotation_target=False,
        original_counts=original,
        mutant_counts=regrouped,
        original_census="a",
        mutant_census="b",
    )
    assert not _page_text_census_matches(
        rotation_target=False,
        original_counts=original,
        mutant_counts=original,
        original_census="a",
        mutant_census="b",
    )


def test_every_disjoint_control_needs_its_own_native_effect_and_diagnostic(tmp_path: Path) -> None:
    deadline = time.monotonic() + 60
    pdf = _pdf()
    rasters = _raster(tmp_path, "original", pdf)
    requirements = _requirements(pdf, deadline)
    batches = requirements["batches"]
    assert [len(batch["members"]) for batch in batches] == [1, 2, 4, 1]
    assert [name for batch in batches for name in batch["members"]] == [
        row["identity"] for row in requirements["controls"]
    ]
    for batch in batches:
        members = batch_members(requirements, batch)
        mutant = mutate_whole_pdf_native(pdf, requirements, batch["identity"], deadline=deadline)
        assert mutant == mutate_whole_pdf_native(pdf, requirements, batch["identity"], deadline=deadline)
        actual = _raster(tmp_path, batch["identity"], mutant)
        effect = inspect_whole_pdf_native_effect(
            pdf, mutant, rasters, actual, batch, members=members, deadline=deadline
        )
        parity = inspect_pdf_reference_parity(mutant, pdf, actual, rasters, deadline=deadline)
        results = batch_outcomes(members, effect, parity)
        assert [result["identity"] for result in results] == batch["members"]
        if batch["intended_diagnostic"] is not None:
            with pytest.raises(ValueError, match="intended diagnostic"):
                batch_outcomes(members, effect, {**parity, "findings": []})
        if effect["targets"]:
            with pytest.raises(ValueError, match="independently visible"):
                batch_outcomes(members, {**effect, "targets": effect["targets"][:-1]}, parity)
            with pytest.raises(ValueError, match="no actual decoded pixels"):
                inspect_whole_pdf_native_effect(
                    pdf, mutant, rasters, rasters, batch, members=members, deadline=deadline
                )


def test_interruption_and_duplicate_cases_cannot_create_a_batch() -> None:
    controls = _requirements(_pdf(), time.monotonic() + 60)["controls"]
    with pytest.raises(TimeoutError):
        whole_pdf_batches(controls, deadline=time.monotonic() - 1)
    with pytest.raises(ValueError, match="duplicate"):
        whole_pdf_batches([*controls, controls[-1]], deadline=time.monotonic() + 60)


@pytest.mark.parametrize(
    "command,previous_page,caption_page,following_page,fail",
    [
        ("newpage", 1, 3, 2, False),
        ("clearpage", 1, 3, 2, True),
        ("newpage", 1, 3, 1, True),
    ],
)
def test_newpage_follows_text_without_flushing_a_pending_float(
    command: str, previous_page: int, caption_page: int, following_page: int, fail: bool
) -> None:
    text = tuple(ContentBlock(name, name, 0, (name,)) for name in ("body", "caption", "heading"))
    raw = {
        "identity": "break",
        "context": "body",
        "text_cursor": 2,
        "kind": "RawBlock",
        "content": ["tex", "\\" + command],
    }
    plan = PDFSemanticPlan("manuscript:pdf", "a" * 64, (), text, (), (raw,), (), ())
    literal = {
        "matches": [{"block_id": block.id, "word_indices": [i]} for i, block in enumerate(text)],
        "supported_words": [
            {"word_index": i, "page": page} for i, page in enumerate([previous_page, caption_page, following_page])
        ],
    }
    observed = inspect_pdf_source_pagebreaks(plan, literal, deadline=time.monotonic() + 60)
    assert bool(observed["findings"]) is fail
    assert not observed["blockers"]
    literal["matches"].pop()
    assert inspect_pdf_source_pagebreaks(plan, literal, deadline=time.monotonic() + 60)["blockers"]


def test_dedicated_pdf_suites_are_scope_bound_and_unknown_writers_stay_blocked() -> None:
    scope = "templates/template_storybook"
    assert pdf_writer_suite(scope, "storybook:print:pdf") == "configured_print"
    assert pdf_writer_suite(scope, "pitch:long:pdf") is None
    assert pdf_writer_suite(scope, "section:a.md:slides") == "manuscript_slides"
    row = writer_controls(scope, {"id": "section:a.tex:pdf", "format": "pdf", "path": "section.pdf"})
    report = {"scope": scope, "artifacts": [row], "remaining": [], "status": "blocked"}
    blockers, findings = whole_pdf_diagnostics(report, control_suite=True)
    assert blockers and not findings
    with pytest.raises(ValueError, match="conceals"):
        whole_pdf_diagnostics({**report, "status": "pass"}, control_suite=True)
    row["unsupported"] = []
    with pytest.raises(ValueError, match="omitted"):
        whole_pdf_diagnostics({**report, "status": "pass"}, control_suite=True)


@pytest.mark.parametrize("colors", [1, 3, 4])
@pytest.mark.parametrize("predictor", [2, 15])
def test_native_predictor_matches_independent_pdfminer_and_preserves_finite_budget(colors: int, predictor: int) -> None:
    import zlib
    from pdfminer.pdftypes import PDFStream
    from pdfminer.psparser import LIT

    width, height = 512, 80
    rows = []
    for n in range(height):
        row = bytes((i * 17 + n) % 256 for i in range(width * colors))
        rows.append(row if predictor == 2 else bytes([n % 5]) + row)
    data = b"".join(rows)
    params = {"Predictor": predictor, "Columns": width, "Colors": colors, "BitsPerComponent": 8}
    expected = PDFStream({"Filter": LIT("FlateDecode"), "DecodeParms": params}, zlib.compress(data)).get_data()
    assert _bounded_predictor(data, params, len(expected)) == expected
    with pytest.raises(ValueError, match="exceeds finite decode budget"):
        _bounded_predictor(data, params, len(expected) - 1)


def test_bookend_table_does_not_reuse_the_title_prefix_ink(tmp_path: Path) -> None:
    pdf = _pdf()
    text = tuple(
        ContentBlock(f"blocks/5/c/4/0/3/{i}/1/0/4/0/c/text/0", "bookend", 0, (name,))
        for i, name in enumerate(("Bravo", "Alpha"))
    )
    plan = PDFSemanticPlan("manuscript:pdf", "a" * 64, (), text, (), (), (), ())
    result = inspect_pdf_content(
        pdf, _raster(tmp_path, "bookend", pdf), plan.text_contract(), deadline=time.monotonic() + 60
    )
    assert not result["findings"]
    assert result["matches"][1]["word_indices"] == [4]


def test_only_exact_writer_layout_syntax_acquires_visible_roles() -> None:
    diagram = (
        "\\begin{figure}[htbp]\n\\centering\n"
        "\\includegraphics[width=0.82\\linewidth,height=4.2in,keepaspectratio,alt={Mermaid diagram}]"
        "{../figures/mermaid_inline/inline_mermaid_0001_abcdef012345.png}\n"
        "\\caption{Mermaid diagram}\n\\end{figure}"
    )
    assert raw_visible_content("tex", diagram) == (
        "caption",
        "Mermaid diagram",
        "../figures/mermaid_inline/inline_mermaid_0001_abcdef012345.png",
    )
    assert raw_visible_content("tex", diagram + r"\input{other}") is None
    assert raw_visible_content("tex", diagram.replace("mermaid_inline", "..")) is None
    assert raw_visible_content("tex", r"\section*{Unsafe\input{another}}") is None
    ast = json.dumps({"pandoc-api-version": [1, 23], "blocks": [{"t": "RawBlock", "c": ["tex", diagram]}]}).encode()
    plan = compile_pdf_semantic_plan("manuscript:pdf", (("article.md", diagram.encode()),), ast)
    assert [row["kind"] for row in plan.occurrences] == ["RawBlock", "Image"]
    assert plan.occurrences[1]["rendered_caption_text_ids"] == [plan.text[0].id]


@pytest.mark.parametrize("cut", [False, True])
def test_link_glyphs_own_their_annotation_without_enclosing_punctuation(tmp_path: Path, cut: bool) -> None:
    from reportlab.pdfgen.canvas import Canvas

    from infrastructure.reporting.native_format_pdf_source_witness import inspect_pdf_source_witness

    uri = "https://example.org/proof"
    body = BytesIO()
    canvas = Canvas(body, pagesize=(300, 240), invariant=True)
    canvas.setFont("Helvetica", 12)
    canvas.drawString(20, 180, "(proof).")
    left = 20 + canvas.stringWidth("(", "Helvetica", 12)
    right = left + canvas.stringWidth("proof", "Helvetica", 12)
    canvas.linkURL(uri, (left, 176, right - (4 if cut else 0), 192), relative=0)
    canvas.showPage()
    canvas.save()
    pdf = body.getvalue()
    rasters = _raster(tmp_path, "link", pdf)
    link = {"t": "Link", "c": [["", [], []], [{"t": "Str", "c": "proof"}], [uri, ""]]}
    blocks = [{"t": "Para", "c": [{"t": "Str", "c": "("}, link, {"t": "Str", "c": ")."}]}]
    ast = json.dumps({"pandoc-api-version": [1, 23], "blocks": blocks}).encode()
    plan = compile_pdf_semantic_plan("manuscript:pdf", (("actual.md", b"([proof](https://example.org/proof))."),), ast)
    witness = inspect_pdf_source_witness(
        pdf,
        rasters,
        plan,
        assets={},
        deadline=time.monotonic() + 60,
        full_source_reference={"pdf": pdf, "rasters": rasters, "source_plan_digest": plan.digest},
    )
    if cut:
        assert any(row["code"] == "pdf.link.target" for row in witness["findings"])
    else:
        assert not witness["findings"]
        word = witness["literal_roles"]["observations"][0]["words"][0]
        assert word["box_pt"][0] == pytest.approx(left)
        assert word["box_pt"][2] == pytest.approx(right)


def test_image_caption_page_prevents_an_identical_title_from_stealing_its_position(tmp_path: Path) -> None:
    pdf = _pdf()
    caption = ContentBlock("blocks/1/c/1/1/0/c/text/0", "caption", 0, ("Alpha",))
    plan = PDFSemanticPlan("manuscript:pdf", "a" * 64, (), (caption,), (), (), (), ())
    literal = inspect_pdf_content(
        pdf,
        _raster(tmp_path, "caption", pdf),
        plan.text_contract(),
        deadline=time.monotonic() + 60,
        caption_pages={caption.id: 2},
    )
    assert not literal["findings"]
    assert literal["matches"][0]["word_indices"] == [4]


def test_axis_join_refuses_omitted_controls_and_mismatched_native_bytes() -> None:
    from infrastructure.core.pipeline.fingerprints import canonical_digest

    assert manuscript_control_residuals({}, {}, current=True)
    plan = {"artifact_id": "manuscript:pdf", "source_ast_sha256": "a" * 64, "sources": [["chapter.md", "b" * 64]]}
    preliminary = {"source_plan_digest": canonical_digest(plan), "pdf_sha256": "c" * 64, "raster_sha256": ["d" * 64]}
    scientific = {"semantic_plan": plan, "assets": {}}
    predicates = {"source_plan": plan, "assets": {}, "witness": {**preliminary, "pdf_sha256": "e" * 64}}
    with pytest.raises(ValueError, match="another Source"):
        check_pdf_source_join(scientific, preliminary, predicates)
