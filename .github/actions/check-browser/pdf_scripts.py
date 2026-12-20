"""Observe the actual Textbook gallery paragraph in two independent XeLaTeX renders."""

from __future__ import annotations

import shutil
import subprocess
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, TextStringObject

from infrastructure.core.execution_boundary import build_bounded_env
from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity
from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan
from infrastructure.reporting.native_format_pdf_source_witness import inspect_pdf_source_witness
from infrastructure.reporting.native_pdf_whole_batches import batch_members, batch_outcomes
from infrastructure.reporting.native_pdf_whole_control_effect import inspect_whole_pdf_native_effect
from infrastructure.reporting.native_pdf_whole_controls import (
    compile_whole_pdf_control_requirements,
    mutate_whole_pdf_native,
)

ROOT = Path(__file__).resolve().parents[3]
GALLERY = "projects/templates/template_textbook/manuscript/appendices/appendix_format_gallery.md"
READER = "--from=markdown+tex_math_dollars+raw_tex+header_attributes"


def _run(tmp_path: Path, command: str, content: bytes, *args: str) -> bytes:
    binary = shutil.which(command)
    assert binary, command
    return subprocess.run(
        [binary, *args],
        input=content,
        cwd=tmp_path,
        env=build_bounded_env(),
        check=True,
        capture_output=True,
        timeout=30,
    ).stdout


def _raster(tmp_path: Path, pdf: bytes, name: str) -> tuple[bytes, ...]:
    _run(tmp_path, "pdftoppm", pdf, "-r", "150", "-png", "-", name)
    return tuple(path.read_bytes() for path in sorted(tmp_path.glob(name + "-*.png")))


@pytest.mark.timeout(60)
def test_textbook_scripts_and_both_footnote_markers(tmp_path: Path) -> None:
    deadline = time.monotonic() + 90
    source = (
        (ROOT / GALLERY)
        .read_bytes()
        .split(b"## 1. Text and inline formatting\n", 1)[1]
        .split(b"You can hard-break", 1)[0]
    )
    assert b"H~2~O" in source and b"mc^2^" in source and source.count(b"[^demo]") == 2
    ast = _run(tmp_path, "pandoc", source, READER, "--to=json")
    plan = compile_pdf_semantic_plan("manuscript:pdf", ((GALLERY, source),), ast)

    def render(name: str) -> tuple[bytes, tuple[bytes, ...]]:
        target = tmp_path / (name + ".pdf")
        _run(
            tmp_path,
            "pandoc",
            source,
            READER,
            "--pdf-engine=xelatex",
            "--variable=geometry:margin=1in",
            "-o",
            str(target),
        )
        pdf = target.read_bytes()
        return pdf, _raster(tmp_path, pdf, name)

    pdf, pixels = render("native")
    independent, rasters = render("independent")

    def inspect(native: bytes, images: tuple[bytes, ...], reference: bool = True) -> dict[str, Any]:
        return inspect_pdf_source_witness(
            native,
            images,
            plan,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": independent, "rasters": rasters, "source_plan_digest": plan.digest}
            if reference
            else None,
        )

    observed = inspect(pdf, pixels)
    assert observed["status"] == "pass", (observed["findings"], observed["blockers"])
    roles = {row["role"]: row for row in observed["layout_positions"]}
    assert set(roles) == {"Superscript", "Subscript", "footnote-callout-and-label"}
    note = roles["footnote-callout-and-label"]
    assert note["annotation"]["uri"] == "#Hfootnote.1" and note["annotation"]["target_page"] == 1
    assert len(note["targets"]) == 2 and note["note_block"] == plan.notes[0].id
    assert note["note_words"] == observed["notes"]["matches"][0]["word_indices"]
    plain = inspect(pdf, pixels, False)
    assert plain["status"] == "blocked" and not plain["layout_positions"]
    # Match both native rasters, then require real changed pixels at every
    # individual number and at every body word after its disjoint mutation.
    requirements = compile_whole_pdf_control_requirements(plan, observed, deadline=deadline)
    assert not any(row["unsupported"] for row in requirements["controls"])
    for batch in requirements["batches"][2:]:
        members = batch_members(requirements, batch)
        mutant = mutate_whole_pdf_native(pdf, requirements, batch["identity"], deadline=deadline)
        altered = _raster(tmp_path, mutant, batch["identity"])
        effect = inspect_whole_pdf_native_effect(
            pdf, mutant, pixels, altered, batch, members=members, deadline=deadline
        )
        parity = inspect_pdf_reference_parity(mutant, pdf, altered, pixels, deadline=deadline)
        assert len(batch_outcomes(members, effect, parity)) == len(members)
    # A wrong authored role has the same visible digits in both PDFs. Even
    # exact byte-for-byte pixel parity cannot discharge it.
    for before, after in ((b"H~2~O", b"H^2^O"), (b"mc^2^", b"mc~2~"), (b"document", b"journal")):
        mutated = source.replace(before, after, 1)
        assert mutated != source
        altered_ast = _run(tmp_path, "pandoc", mutated, READER, "--to=json")
        wrong = compile_pdf_semantic_plan("manuscript:pdf", ((GALLERY, mutated),), altered_ast)
        invalid = inspect_pdf_source_witness(
            pdf,
            pixels,
            wrong,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": independent, "rasters": rasters, "source_plan_digest": wrong.digest},
        )
        assert invalid["status"] != "pass" and invalid["whole_page_parity"]["status"] == "pass"

    # Preserve every glyph and pixel, but redirect the actual footnote link.
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf), strict=True))
    annotation = writer.pages[0]["/Annots"][0].get_object()
    annotation["/A"][NameObject("/D")] = TextStringObject("not-the-footnote")
    output = BytesIO()
    writer.write(output)
    invalid = inspect(output.getvalue(), _raster(tmp_path, output.getvalue(), "redirected"))
    assert invalid["status"] != "pass"
    assert all(row["role"] != "footnote-callout-and-label" for row in invalid["layout_positions"])
