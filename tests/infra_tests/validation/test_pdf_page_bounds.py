"""Real-PDF tests for visible-page-bounds validation (#394)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from infrastructure.validation.content.pdf_page_bounds import (
    _collect_text_findings_pypdf,
    check_pdf_page_bounds,
    format_page_bounds_findings,
)
from infrastructure.validation.output.pdf_checks import validate_pdfs


def _write_reportlab_pdf(path: Path, draw_fn) -> None:  # noqa: ANN001
    doc = canvas.Canvas(str(path), pagesize=letter)
    draw_fn(doc)
    doc.save()


def test_clean_pdf_passes_page_bounds(tmp_path: Path) -> None:
    pdf = tmp_path / "clean.pdf"
    _write_reportlab_pdf(
        pdf,
        lambda c: (
            c.drawString(72, 720, "Clean title inside margins"),
            c.drawCentredString(306, 24, "1"),
            c.showPage(),
        ),
    )
    report = check_pdf_page_bounds(pdf)
    assert report.passed
    assert report.pages_checked == 1
    assert report.findings == ()


def test_detects_off_bottom_clipped_body_line(tmp_path: Path) -> None:
    pdf = tmp_path / "off_bottom.pdf"

    def draw(c: canvas.Canvas) -> None:
        c.drawString(72, 720, "Page 1 ok")
        c.showPage()
        c.drawString(72, -18, "Clipped body line below crop")
        c.showPage()

    _write_reportlab_pdf(pdf, draw)
    report = check_pdf_page_bounds(pdf)
    assert not report.passed
    assert any(f.kind == "clipped_text" and f.page == 2 and "Clipped" in f.snippet for f in report.findings)
    formatted = format_page_bounds_findings(report)
    assert any("Page 2 [clipped_text]" in line for line in formatted)


def test_detects_right_edge_clipped_table_text(tmp_path: Path) -> None:
    pdf = tmp_path / "clipped_right.pdf"
    _write_reportlab_pdf(
        pdf,
        lambda c: (
            c.drawString(540, 680, "projects/templates/unbreakable_long_source_path"),
            c.showPage(),
        ),
    )
    report = check_pdf_page_bounds(pdf)
    assert not report.passed
    assert any(f.kind == "clipped_text" and f.page == 1 for f in report.findings)


def test_table_text_extent_respects_crop_and_transform(tmp_path: Path) -> None:
    source = tmp_path / "table.pdf"

    def draw(doc: canvas.Canvas) -> None:
        doc.translate(452, 680)
        doc.scale(1.25, 1)
        doc.drawString(0, 0, "Table text across crop")
        doc.showPage()

    _write_reportlab_pdf(source, draw)
    assert check_pdf_page_bounds(source).passed

    reader = PdfReader(source)
    assert _collect_text_findings_pypdf(reader, [(0, 0, *letter)], is_beamer=False, tolerance_pt=1.5) == []
    reader.pages[0].cropbox.lower_left = (36, 20)
    reader.pages[0].cropbox.upper_right = (566, 772)
    cropped = tmp_path / "cropped.pdf"
    writer = PdfWriter()
    writer.append_pages_from_reader(reader)
    writer.write(cropped)

    report = check_pdf_page_bounds(cropped)
    assert not report.passed
    assert [(finding.page, finding.kind) for finding in report.findings] == [(1, "clipped_text")]
    findings = _collect_text_findings_pypdf(PdfReader(cropped), [(36, 20, 566, 772)], is_beamer=False, tolerance_pt=1.5)
    assert [(finding.page, finding.kind) for finding in findings] == [(1, "clipped_text")]


def test_detects_off_page_equation_destination_and_accepts_in_bounds(tmp_path: Path) -> None:
    base = tmp_path / "base.pdf"
    _write_reportlab_pdf(
        base,
        lambda c: (
            c.drawString(72, 650, "Equation (1) inside page"),
            c.showPage(),
        ),
    )
    reader = PdfReader(str(base))
    writer = PdfWriter()
    writer.append_pages_from_reader(reader)
    page_ref = writer.pages[0].indirect_reference

    dests = DictionaryObject(
        {
            NameObject("/eq:offpage"): ArrayObject(
                [page_ref, NameObject("/XYZ"), FloatObject(72.0), FloatObject(-117.0), NumberObject(0)]
            ),
            NameObject("/eq:valid"): ArrayObject(
                [page_ref, NameObject("/XYZ"), FloatObject(72.0), FloatObject(650.0), NumberObject(0)]
            ),
        }
    )
    dests_ref = writer._add_object(dests)
    writer._root_object[NameObject("/Dests")] = dests_ref
    bad_pdf = tmp_path / "bad_dest.pdf"
    with bad_pdf.open("wb") as handle:
        writer.write(handle)

    report = check_pdf_page_bounds(bad_pdf)
    assert not report.passed
    assert [f.snippet for f in report.findings if f.kind == "off_page_equation_destination"] == ["eq:offpage"]
    assert report.findings[0].page == 1


def test_preserves_beamer_first_page_navigation_and_catches_overflow(tmp_path: Path) -> None:
    good_slide = tmp_path / "intro_slides.pdf"
    doc = canvas.Canvas(str(good_slide), pagesize=(362.835, 272.126))
    doc.setCreator("LaTeX with hyperref / Beamer")
    doc.drawString(36, 220, "Title slide")
    # Standard Beamer navigation strip on page 1 bottom-right edge.
    doc.setFont("Helvetica", 6)
    doc.drawString(290, 0.5, "NavIcons")
    doc.showPage()
    doc.save()

    good_report = check_pdf_page_bounds(good_slide)
    assert good_report.is_beamer
    assert good_report.passed

    bad_slide = tmp_path / "overflow_slides.pdf"
    doc2 = canvas.Canvas(str(bad_slide), pagesize=(362.835, 272.126))
    doc2.setCreator("LaTeX with hyperref / Beamer")
    doc2.drawString(36, 220, "Slide 1")
    doc2.showPage()
    doc2.drawString(36, -16, "Slide body text overflowing bottom")
    doc2.showPage()
    doc2.save()

    bad_report = check_pdf_page_bounds(bad_slide)
    assert bad_report.is_beamer
    assert not bad_report.passed
    assert any(f.page == 2 and f.kind == "clipped_text" for f in bad_report.findings)


def test_stage04_validate_pdfs_rejects_out_of_bounds_manuscript_pdf(tmp_path: Path) -> None:
    pdf_dir = tmp_path / "output" / "pdf"
    pdf_dir.mkdir(parents=True)
    pdf = pdf_dir / "demo_combined.pdf"
    _write_reportlab_pdf(
        pdf,
        lambda c: (
            c.drawString(72, -12, "99"),
            c.showPage(),
        ),
    )
    assert validate_pdfs(tmp_path) is False


def test_xelatex_includefoot_fixes_off_crop_running_page_number(tmp_path: Path) -> None:
    xelatex = shutil.which("xelatex")
    if not xelatex:
        pytest.skip("xelatex unavailable")

    def compile_tex(name: str, geometry_opts: str) -> Path:
        tex = tmp_path / f"{name}.tex"
        tex.write_text(
            "\\documentclass{article}\n"
            f"\\usepackage[{geometry_opts}]{{geometry}}\n"
            "\\begin{document}\n"
            "First page text.\\clearpage\n"
            "Second page text.\n"
            "\\end{document}\n",
            encoding="utf-8",
        )
        subprocess.run(
            [xelatex, "-interaction=nonstopmode", "-output-directory", str(tmp_path), str(tex)],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return tmp_path / f"{name}.pdf"

    bad_pdf = compile_tex("bad_folio", "letterpaper,margin=0.25in")
    bad_report = check_pdf_page_bounds(bad_pdf)
    assert not bad_report.passed
    assert any(f.kind == "clipped_text" and f.page in {1, 2} for f in bad_report.findings)

    good_pdf = compile_tex("good_folio", "letterpaper,margin=0.25in,includefoot")
    good_report = check_pdf_page_bounds(good_pdf)
    assert good_report.passed
