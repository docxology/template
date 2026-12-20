"""Observe actual Textbook gallery and glossary roles in independent XeLaTeX renders."""

from __future__ import annotations

import shutil
import subprocess
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, NumberObject, TextStringObject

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
    result = subprocess.run(
        [binary, *args],
        input=content,
        cwd=tmp_path,
        env=build_bounded_env(),
        capture_output=True,
        timeout=30,
    )
    if result.returncode:
        print(result.stderr[-1800:].decode(errors="replace"))
        if command == "xelatex":
            log = tmp_path / Path(args[-1]).with_suffix(".log")
            if log.is_file():
                print(log.read_bytes()[-1800:].decode(errors="replace"))
        result.check_returncode()
    return result.stdout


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


@pytest.mark.timeout(60)
def test_textbook_glossary_internal_links(tmp_path: Path) -> None:
    deadline = time.monotonic() + 90
    glossary = "projects/templates/template_textbook/manuscript/glossary.md"
    source = (
        b"# Intro\n\nParameter\n:   A [**parameter**](#gl:parameter).\n\n"
        b"Model\n:   A [**model**](#gl:model) and "
        b"[**variables**](#gl:variable).\n\n" + (ROOT / glossary).read_bytes()
    )
    ast = _run(tmp_path, "pandoc", source, READER, "--to=json")

    def render(name: str) -> tuple[bytes, tuple[bytes, ...], bytes, bytes]:
        tex = _run(
            tmp_path,
            "pandoc",
            source,
            READER,
            "--to=latex",
            "--standalone",
            "--number-sections",
            "--variable=geometry:margin=1in",
        )
        (tmp_path / (name + ".tex")).write_bytes(tex)
        for _ in range(2):
            _run(tmp_path, "xelatex", b"", "-interaction=batchmode", "-halt-on-error", name + ".tex")
        pdf = (tmp_path / (name + ".pdf")).read_bytes()
        return pdf, _raster(tmp_path, pdf, name), tex, (tmp_path / (name + ".aux")).read_bytes()

    pdf, pixels, _, _ = render("native")
    independent, rasters, tex, aux = render("independent")

    def compile_plan(operands: tuple[bytes, bytes] | None) -> Any:
        return compile_pdf_semantic_plan("manuscript:pdf", ((glossary, source),), ast, glossary_inputs=operands)

    plan = compile_plan((tex, aux))
    links = [row["glossary"] for row in plan.occurrences if row["kind"] == "Link"]
    assert [row["word"] for row in links] == ["parameter", "model", "variables"]
    for old, new in (
        (b"#gl:parameter", b"#gl:model"),
        (b"**parameter**", b"*parameter*"),
        (b"## Parameter {#gl:parameter}", b"## Model {#gl:parameter}"),
    ):
        wrong = source.replace(old, new, 1)
        assert wrong != source
        other_ast = _run(tmp_path, "pandoc", wrong, READER, "--to=json")
        other = compile_pdf_semantic_plan("manuscript:pdf", ((glossary, wrong),), other_ast, glossary_inputs=(tex, aux))
        assert not any("glossary" in row for row in other.occurrences)
    label = next(line for line in aux.splitlines() if line.startswith(rb"\newlabel{gl:parameter}"))
    for changed in (
        None,
        (tex.replace(rb"\hyperref[gl:parameter]", rb"\hyperref[gl:model]"), aux),
        (tex.replace(rb"\textbf{parameter}", rb"\textbf{model}"), aux),
        (tex.replace(rb"\label{gl:model}", rb"\label{gl:variable}"), aux),
        (tex, aux.replace(label, b"")),
        (tex, aux + b"\n" + label),
        (tex, aux.replace(label, label.replace(b"{Parameter}", b"{Model}"))),
        (tex, aux.replace(label, label.replace(b"subsection.", b"section."))),
    ):
        assert not any("glossary" in row for row in compile_plan(changed).occurrences)

    def observe(native: bytes, images: tuple[bytes, ...], selected: Any) -> dict[str, Any]:
        return inspect_pdf_source_witness(
            native,
            images,
            selected,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": independent, "rasters": rasters, "source_plan_digest": selected.digest},
        )

    observed = observe(pdf, pixels, plan)
    assert observed["status"] == "pass", (observed["findings"], observed["blockers"])
    roles = observed["literal_roles"]["observations"]
    assert len(roles) == 3
    assert [row["glossary_target"]["heading"] for row in roles] == [label["heading"] for label in links]
    assert [row["annotations"][0]["uri"] for row in roles] == ["#" + label["destination"] for label in links]
    controls = compile_whole_pdf_control_requirements(plan, observed, deadline=deadline)
    assert not any(row["unsupported"] for row in controls["controls"])
    assert observe(pdf, pixels, compile_plan(None))["status"] == "blocked"

    # A false page in a syntactically complete AUX entry cannot borrow
    # another page's numbered heading, even with perfect native parity.
    wrong_page = label.replace(b"}{" + links[0]["folio"].encode() + b"}{Parameter}", b"}{99}{Parameter}")
    assert wrong_page != label
    invalid = observe(pdf, pixels, compile_plan((tex, aux.replace(label, wrong_page))))
    assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])

    # Repoint a real link to another valid heading, changing no paint.
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf), strict=True))
    annotation = writer.pages[0]["/Annots"][0].get_object()
    assert annotation["/A"]["/D"] == links[0]["destination"]
    annotation["/A"][NameObject("/D")] = TextStringObject(links[1]["destination"])
    output = BytesIO()
    writer.write(output)
    bad = output.getvalue()
    invalid = observe(bad, _raster(tmp_path, bad, "redirected"), plan)
    assert invalid["whole_page_parity"]["status"] == "pass"
    assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])

    # Keep both documents' internal URIs and positions identical but move
    # the named destination itself off the printed heading in both catalogs.
    def move_anchor(original: bytes) -> bytes:
        writer = PdfWriter(clone_from=PdfReader(BytesIO(original), strict=True))
        pending = [writer.root_object["/Names"]["/Dests"]]
        moved = 0
        while pending:
            node = pending.pop()
            pending.extend(item.get_object() for item in node.get("/Kids", []))
            names = node.get("/Names", [])
            for index in range(0, len(names), 2):
                if names[index] != links[0]["destination"]:
                    continue
                item = names[index + 1].get_object()
                anchor = item["/D"] if isinstance(item, dict) else item
                assert anchor[1] == "/XYZ" and anchor[2] > 0
                anchor[2] = NumberObject(0)
                moved += 1
        assert moved == 1
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    moved, counterpart = move_anchor(pdf), move_anchor(independent)
    invalid = inspect_pdf_source_witness(
        moved,
        _raster(tmp_path, moved, "shifted"),
        plan,
        assets={},
        deadline=deadline,
        full_source_reference={
            "pdf": counterpart,
            "rasters": _raster(tmp_path, counterpart, "shifted-source"),
            "source_plan_digest": plan.digest,
        },
    )
    assert invalid["whole_page_parity"]["status"] == "pass"
    assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])
