"""Real Beamer, Pandoc and native PDF controls. These do not grant release admission."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any

import pytest
import yaml
from reportlab.pdfgen.canvas import Canvas

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.rendering._bibliography import pandoc_bibliography_args, resolve_bibliography
from infrastructure.rendering._slides_beamer import beamer_command, transform_beamer_latex
from infrastructure.rendering._slides_framebreaks import split_long_slide_frames
from infrastructure.rendering.config import RenderingConfig
from infrastructure.reporting.native_slide_checks import inspect_manuscript_slide_reference
from infrastructure.reporting.native_slide_layout import align_archive_markers
from infrastructure.reporting.native_slide_source import compile_slide_source_contract, instrument_slide_source
from infrastructure.reporting.native_slide_tex_source import (
    _declared_numbers,
    archive_source_section_labels,
    reference_slide_numbers,
    source_slide_level,
    source_slide_reference_displays,
    source_writer_document,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.validation.output.render_formats import render_config_manuscript_dir


def _run(directory: Path, command: list[str]) -> None:
    executable = shutil.which(command[0])
    assert executable
    result = run_bounded_subprocess([executable, *command[1:]], cwd=directory, env=build_bounded_env(), timeout=45)
    assert result.original_returncode == result.returncode == 0, result.stderr
    assert not result.timed_out and not result.custody_refused


def _parse(directory: Path, source: bytes, bibliographies: tuple[Path, ...] = ()) -> bytes:
    path, output = directory / "source.md", directory / "parsed.json"
    path.write_bytes(source)
    options = (
        ["--citeproc", *pandoc_bibliography_args(bibliographies), "--metadata", "suppress-bibliography=true"]
        if bibliographies
        else []
    )
    _run(directory, ["pandoc", str(path), "--to=json", "-o", str(output), *options])
    document = json.loads(output.read_bytes())
    for name in ("bibliography", "suppress-bibliography"):
        document["meta"].pop(name, None)
    return (json.dumps(document, sort_keys=True, ensure_ascii=False) + "\n").encode()


@pytest.mark.parametrize(
    "slug,section",
    [
        ("code_project", "01_introduction"),
        ("code_project", "03_results"),
        ("formal", "05_results_discussion"),
        ("autoresearch_project", "02_methodology"),
    ],
)
def test_archive_markers_preserve_actual_sdk_writer(tmp_path: Path, slug: str, section: str) -> None:
    project = Path.cwd() / "projects" / "templates" / f"template_{slug}"
    manuscript, figures = render_config_manuscript_dir(project), project / "output/figures"
    path = manuscript / f"{section}.md"
    body = path.read_bytes()
    config = RenderingConfig.from_project_config(
        yaml.safe_load((project / "manuscript/config.yaml").read_bytes()), env={}
    )
    assert config.slides_profile == "archive" and shutil.which("pandoc-crossref")
    ast = _parse(tmp_path, body, tuple(resolve_bibliography(manuscript)))
    contract = compile_slide_source_contract(
        f"section:{path.name}:slides", ((path.name, body),), ast, profile="archive"
    )
    assert all("independent source reference display required" in item for item in contract.blockers)
    if section == "05_results_discussion":
        wrappers = [row.source.strip() for row in contract.occurrences if row.kind == "layout"]
        assert wrappers.count(r"\begin{samepage}") == wrappers.count(r"\end{samepage}") == 2
    if section == "01_introduction":
        assert any("eq:scalar_linear_update" in item for item in contract.blockers)
    marked, bindings = instrument_slide_source(ast, contract, target="beamer")

    def write(label: str, document: bytes | None) -> str:
        directory = tmp_path / label
        directory.mkdir()
        source = path
        if document is not None:
            source = directory / "source.json"
            source.write_bytes(source_writer_document(document))
        tex = directory / "oracle.tex"
        cmd = beamer_command(
            config,
            source,
            tex,
            manuscript,
            figures,
            slide_level=source_slide_level(body, "archive"),
            accessible_resource_roots=(manuscript, figures),
        )
        if document is not None:
            cmd = [v for v in cmd if v != "--citeproc"] + ["--from", "json"]
        if label == "marked":
            cmd.append("--variable=template-native-markers:mcid")
        _run(directory, cmd)
        return tex.read_text(encoding="utf-8")

    raw = write("raw", None)
    assert write("source", ast) == raw
    plain = transform_beamer_latex(raw, config, require_seqsplit=lambda: None, paginate=False)
    tagged = transform_beamer_latex(write("marked", marked), config, require_seqsplit=lambda: None, paginate=False)
    result = align_archive_markers(plain, tagged, bindings)
    stripped = re.sub(r"(?:\\leavevmode)?\\special\{pdf:code (?:/Span <</MCID [0-9]+>> BDC|EMC)\}", "", result)
    assert stripped == split_long_slide_frames(plain)[0]
    assert set(map(int, re.findall(r"/MCID (\d+)>> BDC", result))) == {row["mcid"] for row in bindings}
    with pytest.raises(ValueError, match="changed content"):
        align_archive_markers(plain, "X" + tagged, bindings)


@pytest.mark.parametrize("kind", ["balanced", "open", "close", "nested", "inline", "empty", "unknown"])
def test_samepage_requires_standalone_balanced_shell(tmp_path: Path, kind: str) -> None:
    start = "~~~{=latex}\n\\begin{samepage}\n~~~\n\n"
    end = "\n\n~~~{=latex}\n\\end{samepage}\n~~~"
    prose = "Result -17.\n\n1. Independent\n2. Evidence"
    body = {
        "balanced": start + prose + end,
        "open": start + prose,
        "close": prose + end,
        "nested": start + start + prose + end + end,
        "inline": start.replace("{samepage}", "{samepage}hidden") + prose + end,
        "empty": start + end,
        "unknown": start + prose + "\n\n~~~{=latex}\n\\input{foreign}\n~~~" + end,
    }[kind].encode()
    ast = _parse(tmp_path, body)
    contract = compile_slide_source_contract("section:x.md:slides", (("x.md", body),), ast, profile="archive")
    if kind == "balanced":
        assert not contract.blockers
        _, rows = instrument_slide_source(ast, contract, target="beamer")
        assert [row["source"] for row in rows] == ["Result", "-17.", "Independent", "Evidence"]
    else:
        assert contract.blockers


def test_foreign_numbers_need_an_exact_independent_source_pair(tmp_path: Path) -> None:
    body = b"Local @eq:here. Foreign @eq:there."
    ast = _parse(tmp_path, body)
    original = compile_slide_source_contract("section:x.md:slides", (("x.md", body),), ast, profile="archive")
    assert len(original.blockers) == 2

    directory = tmp_path / "output/readiness"

    def bound(path: Path) -> dict[str, str]:
        return {"path": path.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    def compile_source(file: Path, labels: tuple[str, ...]) -> bytes:
        equations = "\n".join(
            rf"\begin{{equation}}\label{{eq:{label}}}x={i}\end{{equation}}" for i, label in enumerate(labels)
        )
        tex = (r"\documentclass{article}\usepackage{hyperref}\begin{document}" + equations + r"\end{document}").encode()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(tex)
        _run(file.parent, ["xelatex", "-no-pdf", "-no-shell-escape", "-halt-on-error", file.name])
        return tex

    oracle = directory / "uninstrumented/oracle.tex"
    tex = compile_source(oracle, ("first", "there", "here"))
    projection = directory / "projection/source-reference.tex"
    projection.parent.mkdir()
    projection.write_bytes(tex)
    whole = oracle.with_suffix(".aux")
    body_aux = whole.read_bytes()
    first = next(row for row in body_aux.splitlines() if row.startswith(rb"\newlabel{eq:here}"))
    record: dict[str, Any] = {
        "schema_version": "template-native-whole-source-pdf-reference-v3",
        "source_scope": "chapter",
        "run_id": "run",
        "component_status": "pass",
        "projection": {"source_tex": bound(projection), "source_scope": "chapter", "cover_input": None},
        "figure_inputs": [],
        "references": {"uninstrumented": {"tex": bound(oracle), "aux": bound(whole), "graphic_artifacts": []}},
    }
    reference = directory / "reference.json"
    reference.write_bytes(json.dumps(record).encode())
    binding = bound(reference)

    def numbers(run: str = "run") -> dict[str, str]:
        return reference_slide_numbers(
            binding, SnapshotReader(tmp_path), scope="chapter", run_id=run, deadline=time.monotonic() + 30
        )

    local = tmp_path / "local.tex"
    section_tex = compile_source(local, ("here",))
    args = (section_tex.decode(), local.with_suffix(".aux"), original)
    displays = source_slide_reference_displays(
        *args, numbers(), None, archive_section_labels=archive_source_section_labels(ast)
    )
    assert numbers()["eq:here"] == "3"
    assert displays == {"eq:here": "1", "eq:there": "2"}
    final = compile_slide_source_contract(
        "section:x.md:slides", (("x.md", body),), ast, profile="archive", reference_displays=displays
    )
    assert not final.blockers and original.blockers
    assert [row.tokens for row in final.occurrences if row.kind == "reference"] == [("1",), ("2",)]
    with pytest.raises(ValueError, match="number required"):
        source_slide_reference_displays(*args, {}, None)
    with pytest.raises(ValueError, match="completed Source"):
        numbers("other")
    for invalid in (
        body_aux + b"\n" + first,
        body_aux.replace(b"there", b"foreign"),
        body_aux.replace(b"{{2}", rb"{{\ref{x}}"),
        body_aux.replace(first, b""),
    ):
        with pytest.raises(ValueError):
            _declared_numbers(tex.decode(), invalid, local=False)
    whole.write_bytes(body_aux.replace(b"{{2}", b"{{8}"))
    with pytest.raises(ValueError, match="binding"):
        numbers()

    # Even a fresh digest for identical AUX bytes cannot move them to another job.
    whole.write_bytes(body_aux)
    misplaced = directory / "source.aux"
    misplaced.write_bytes(body_aux)
    record["references"]["uninstrumented"]["aux"] = bound(misplaced)
    reference.write_bytes(json.dumps(record).encode())
    binding = bound(reference)
    with pytest.raises(ValueError, match="one complete uninstrumented manuscript job"):
        numbers()


def test_source_only_probe_does_not_allow_candidate_mutations(tmp_path: Path) -> None:
    # Real native glyphs, image objects and independently rasterized page bytes.
    from PIL import Image, ImageDraw

    image = tmp_path / "chart.png"
    chart = Image.new("RGB", (50, 40), "white")
    ImageDraw.Draw(chart).rectangle((5, 5, 42, 25), fill="navy")
    chart.save(image)
    body = b"Alpha -17 Beta\n\n![](chart.png)\n"
    ast = _parse(tmp_path, body)
    contract = compile_slide_source_contract("section:x.md:slides", (("x.md", body),), ast, profile="archive")
    _, bindings = instrument_slide_source(ast, contract, target="beamer")
    assert len(bindings) == 4
    targets = {"chart.png": image.read_bytes()}

    def render(label: str) -> tuple[bytes, tuple[bytes, ...]]:
        out = tmp_path / f"{label}.pdf"
        canvas = Canvas(str(out), pagesize=(280, 150), invariant=1)
        canvas.setFont("Helvetica", 12)
        if label == "fit":
            canvas.bookmarkPage("chart", fit="Fit")
        else:
            canvas.bookmarkPage("chart", fit="XYZ", left=40, top=80 if label == "target" else 65, zoom=1)
        canvas.linkAbsolute("Chart", "chart", Rect=(20, 100, 54, 117), F=32 if label == "no-view" else 0)
        tagged = label.startswith("probe")
        for i, word in enumerate(["Alpha", "-17", "Beta"]):
            if tagged:
                canvas.addLiteral(f"/Span <</MCID {bindings[i]['mcid']}>> BDC")
            if label == "reordered":
                word = ["Beta", "-17", "Alpha"][i]
            if label in {"sign", "probe-sign"} and i == 1:
                word = "17"
            if label == "hidden" and i == 1:
                canvas.setFillColorRGB(1, 1, 1)
            x = 20 + i * 70 + (0.38 if tagged else 0) + (2 if label == "moved" else 0)
            if label != "removed" or i != 2:
                canvas.drawString(x, 105, word)
            canvas.setFillColorRGB(0, 0, 0)
            if tagged:
                canvas.addLiteral("EMC")
        if tagged:
            canvas.addLiteral(f"/Span <</MCID {bindings[3]['mcid']}>> BDC")
        if label != "missing-chart":
            canvas.drawImage(str(image), 80 if label == "moved-chart" else 40, 25, 50, 40)
        if tagged:
            canvas.addLiteral("EMC")
        canvas.save()
        _run(tmp_path, ["pdftoppm", "-r", "150", "-png", "-singlefile", str(out), str(tmp_path / label)])
        return out.read_bytes(), (out.with_suffix(".png").read_bytes(),)

    reference, probe = render("reference"), render("probe")

    def inspect(label: str, trace: tuple[bytes, tuple[bytes, ...]] = probe) -> dict[str, Any]:
        return inspect_manuscript_slide_reference(
            *render(label),
            *reference,
            *trace,
            contract,
            bindings,
            deadline=time.monotonic() + 45,
            source_images=targets,
        )

    assert inspect("valid")["status"] == "pass"
    for change in ("reordered", "moved", "removed", "hidden", "sign", "moved-chart", "missing-chart"):
        result = inspect(change)
        assert result["status"] == "fail" and result["native_parity"]["findings"], change
    for change in ("target", "fit", "no-view"):
        result = inspect(change)
        assert result["status"] == "fail" and result["findings"] == [
            {"code": "slides.reference.internal_link", "page": 1}
        ], change
    with pytest.raises(ValueError, match="ordered source glyph"):
        inspect("valid", render("probe-sign"))


def test_reference_rasters_reopen_both_actual_poppler_records(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_acceptance_checks import audit_pdf_raster, parse_native_bytes
    from infrastructure.reporting.native_format_acceptance_evidence import _file, _reference_rasters
    from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
    from infrastructure.reporting.native_projection_source_replay import _original_tools
    from infrastructure.reporting.native_tool_replay import validate_native_tool_data

    directory = tmp_path / "output/readiness/reference/source"
    directory.mkdir(mode=0o700, parents=True)
    path = directory / "oracle.pdf"
    canvas = Canvas(str(path), pagesize=(280, 150), invariant=1)
    canvas.drawString(20, 100, "Result -17")
    canvas.save()
    reader = SnapshotReader(tmp_path)
    pdf = reader.read(path.relative_to(tmp_path).as_posix())
    run_id = "e" * 32
    deadline = time.monotonic() + 60
    raster = audit_pdf_raster(
        tmp_path,
        directory,
        pdf,
        parse_native_bytes("pdf", pdf.content),
        env=build_bounded_env(),
        deadline=deadline,
        run_id=run_id,
        ordinal=0,
    )
    completed = time.monotonic()
    checked: list[tuple[str, str]] = []

    def read(binding: dict[str, str]) -> bytes:
        return _file(binding, reader).content

    def verify(tool: dict[str, Any]) -> None:
        validate_native_tool_data(tool, reader, original_deadline=deadline, original_completion=completed)
        checked.append((tool["tool"], tool["purpose"]))

    pixels = _reference_rasters(raster, read, verify)
    assert pixels == ((directory / "raster-0000-1.png").read_bytes(),)
    assert checked == [("pdftoppm", "raster-0000"), ("pdffonts", "fonts-0000")]
    image, fonts = raster["tool_artifacts"]
    with pytest.raises(ValueError, match="not both executed"):
        _reference_rasters({**raster, "tool_artifacts": [image]}, read, verify)
    with pytest.raises(ValueError, match="ordered role"):
        _reference_rasters({**raster, "tool_artifacts": [fonts, image]}, read, verify)
    with pytest.raises(ValueError, match="exact artifact binding"):
        _reference_rasters({**raster, "tool_artifacts": [{"artifact": image}, fonts]}, read, verify)
    with pytest.raises(ValueError, match="bytes differ"):
        _reference_rasters({**raster, "tool_artifacts": [{**image, "sha256": fonts["sha256"]}, fonts]}, read, verify)
    # Actual process records alone cannot grant the installed reader's launch authority.
    with pytest.raises(ProjectionSourceUnsupported, match="externally admitted"):
        _original_tools(reader, run_id, {}, {"root": str(tmp_path)}, references=[({"raster": raster}, pdf, directory)])
    assert reader.unchanged()


def test_beamer_link_requires_the_actual_named_target_page(tmp_path: Path) -> None:
    body = b"Origin Result"
    ast = _parse(tmp_path, body)
    contract = compile_slide_source_contract("section:x.md:slides", (("x.md", body),), ast, profile="archive")
    _, bindings = instrument_slide_source(ast, contract, target="beamer")

    def render(label: str) -> tuple[bytes, tuple[bytes, ...]]:
        # Keep the GoTo name and link rectangle fixed. Only the placement of
        # the two invisible named anchors changes in the redirected variant.
        targets = ("result", "origin") if label == "redirected" else ("origin", "result")
        words = ["Origin", "Result"]
        if label == "probe":
            words = [
                rf"\special{{pdf:code /Span <</MCID {row['mcid']}>> BDC}}{word}\special{{pdf:code EMC}}"
                for row, word in zip(bindings, words, strict=True)
            ]
        directory = tmp_path / label
        directory.mkdir()
        source = directory / "deck.tex"
        source.write_text(
            r"\documentclass{beamer}\setbeamertemplate{navigation symbols}{}\begin{document}"
            rf"\begin{{frame}}\hypertarget{{{targets[0]}}}{{}}\hyperlink{{result}}{{{words[0]}}}\end{{frame}}"
            rf"\begin{{frame}}\hypertarget{{{targets[1]}}}{{}}{words[1]}\end{{frame}}"
            r"\end{document}",
            encoding="utf-8",
        )
        _run(directory, ["xelatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", source.name])
        _run(directory, ["pdftoppm", "-r", "150", "-png", "deck.pdf", "page"])
        pages = tuple(p.read_bytes() for p in sorted(directory.glob("page-*.png")))
        return (directory / "deck.pdf").read_bytes(), pages

    reference, probe = render("reference"), render("probe")

    def check(candidate: tuple[bytes, tuple[bytes, ...]]) -> dict[str, Any]:
        return inspect_manuscript_slide_reference(
            *candidate, *reference, *probe, contract, bindings, deadline=time.monotonic() + 45
        )

    valid = check(reference)
    assert valid["status"] == "pass"
    assert valid["native_parity"]["reference_pages"][0]["internal_links"]["count"] == 1
    changed = render("redirected")
    assert changed[1] == reference[1]
    rejected = check(changed)
    assert rejected["status"] == "fail"
    assert rejected["findings"] == [{"code": "slides.reference.internal_link", "page": 1}]
