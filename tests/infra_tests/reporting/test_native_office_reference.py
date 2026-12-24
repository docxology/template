"""Genuine source-only native packages and original package-reader controls."""

from __future__ import annotations

import json
from hashlib import sha1
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact, native_environment
from infrastructure.reporting.native_office_reference import (
    build_office_source_reference,
    read_office_package_ast,
    inspect_office_package_reference,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.validation.publication.rendered_provenance import write_rendered_provenance_receipt
from tests.infra_tests.reporting.test_native_office_semantic_source import PROJECT, _admitted_project


@pytest.mark.parametrize("kind", ("docx", "epub"))
def test_actual_source_only_package_and_readback_preserve_unresolved_coverage(tmp_path: Path, kind: str) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("actual Pandoc unavailable")
    _admitted_project(tmp_path)
    write_rendered_provenance_receipt(tmp_path, PROJECT)
    directory = tmp_path / "output/readiness/reference"
    directory.mkdir(parents=True)
    env = native_environment(tmp_path, Path(sys.executable), directory)
    deadline = time.monotonic() + 45
    # Candidate path deliberately does not exist: it cannot feed reference.
    artifact = NativeArtifact(f"manuscript:{kind}", kind, f"missing-candidate.{kind}")
    reference = build_office_source_reference(
        tmp_path,
        directory,
        PROJECT,
        artifact,
        SnapshotReader(tmp_path),
        env=env,
        deadline=deadline,
        run_id="invented-source-only-reference",
    )
    assert reference["writer"]["original_exit_code"] == 0
    assert reference["status"] == "blocked"
    if kind == "epub":
        from infrastructure.rendering._epub_reflow import _REFLOW_RULES

        with ZipFile(tmp_path / reference["package"]["path"]) as package:
            styles = [package.read(name) for name in package.namelist() if name.endswith(".css")]
        assert styles and all(style.endswith(_REFLOW_RULES.encode()) for style in styles)
    assert reference["source"]["source_coverage"]["counts"]["Math"] == 1
    assert reference["source"]["source_coverage"]["counts"]["Table"] == 1
    readback_dir = directory / "readback"
    readback_dir.mkdir()
    readback = read_office_package_ast(
        tmp_path,
        readback_dir,
        reference["package"],
        kind,
        env=env,
        deadline=deadline,
        run_id="invented-source-only-reference",
    )
    assert readback["tool"]["original_exit_code"] == 0
    document = json.loads((tmp_path / readback["ast"]["path"]).read_bytes())
    content = json.dumps(document["blocks"])
    assert "-3.25" in content and "2020" in content
    assert '"Math"' in content and '"Table"' in content
    # Equality is deliberately insufficient to discharge source obligations.
    assert reference["blockers"]
    ast_bytes = (tmp_path / readback["ast"]["path"]).read_bytes()
    from infrastructure.reporting.native_office_table_coverage import inspect_office_table_readback

    source_ast = (tmp_path / reference["source"]["ast"]["path"]).read_bytes()
    table = inspect_office_table_readback(source_ast, ast_bytes)
    assert table["status"] == "blocked" and not table["findings"]
    assert len(table["source_tables"]) == 1
    same = inspect_office_package_reference(ast_bytes, ast_bytes, reference["source"]["source_coverage"])
    assert same["status"] == "blocked" and not same["findings"]
    # A valid actual package mutation is read by the same genuine reader.
    from io import BytesIO
    import zipfile
    from infrastructure.core.files.secure_write import atomic_write_bytes_confined
    from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes

    original = (tmp_path / reference["package"]["path"]).read_bytes()
    target = BytesIO()
    changed_members = 0
    with zipfile.ZipFile(BytesIO(original)) as package, zipfile.ZipFile(target, "w") as mutant:
        for member in package.infolist():
            data = package.read(member.filename)
            if member.filename.endswith((".xml", ".xhtml")) and b"-3.25" in data:
                data = data.replace(b"-3.25", b"-4.25")
                changed_members += 1
            mutant.writestr(member, data)
    assert changed_members
    parse_native_bytes(kind, target.getvalue())
    changed_path = directory / f"changed-cell.{kind}"
    atomic_write_bytes_confined(tmp_path, changed_path, target.getvalue(), mode=0o600)
    changed = SnapshotReader(tmp_path).read(changed_path.relative_to(tmp_path).as_posix())
    changed_dir = directory / "changed-readback"
    changed_dir.mkdir()
    changed_readback = read_office_package_ast(
        tmp_path,
        changed_dir,
        {"path": changed.relative, "sha256": changed.sha256},
        kind,
        env=env,
        deadline=deadline,
        run_id="invented-source-only-reference",
    )
    assert changed_readback["tool"]["original_exit_code"] == 0
    changed_ast = (tmp_path / changed_readback["ast"]["path"]).read_bytes()
    rejected = inspect_office_package_reference(ast_bytes, changed_ast, reference["source"]["source_coverage"])
    assert rejected["status"] == "failed"
    assert rejected["findings"] == [{"code": "office.reference.package_content"}]
    changed_table = inspect_office_table_readback(source_ast, changed_ast)
    assert changed_table["status"] == "failed"
    assert changed_table["findings"] == [{"code": "office.table.rows", "table": 0}]


@pytest.mark.parametrize("kind", ("docx", "epub"))
def test_actual_source_reference_links_numbered_equation(tmp_path: Path, kind: str) -> None:
    if not shutil.which("pandoc") or not shutil.which("pandoc-crossref"):
        pytest.skip("Pandoc and pandoc-crossref are required for native reference links")
    _admitted_project(tmp_path, numbered_equation=True)
    write_rendered_provenance_receipt(tmp_path, PROJECT)
    directory = tmp_path / "output/readiness/equation-reference"
    directory.mkdir(parents=True)
    reference = build_office_source_reference(
        tmp_path,
        directory,
        PROJECT,
        NativeArtifact(f"manuscript:{kind}", kind, f"missing-candidate.{kind}"),
        SnapshotReader(tmp_path),
        env=native_environment(tmp_path, Path(sys.executable), directory),
        deadline=time.monotonic() + 45,
        run_id="numbered-equation-reference",
    )
    assert reference["writer"]["original_exit_code"] == 0
    source_ast = (tmp_path / reference["source"]["ast"]["path"]).read_text()
    label = "eq:source-only-model"
    assert f"#{label}" in source_ast, "independent source parse lost the equation link"

    with ZipFile(tmp_path / reference["package"]["path"]) as package:
        if kind == "docx":
            word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            xml = ElementTree.fromstring(package.read("word/document.xml"))
            hashed = "_" + sha1(label.encode(), usedforsecurity=False).hexdigest()[-39:]
            [target] = [
                node.get(word + "name")
                for node in xml.iter(word + "bookmarkStart")
                if node.get(word + "name") in (label, hashed)
            ]
            [link] = [node for node in xml.iter(word + "hyperlink") if node.get(word + "anchor") == target]
        else:
            xhtml = "{http://www.w3.org/1999/xhtml}"
            chapters = [
                ElementTree.fromstring(package.read(name)) for name in package.namelist() if name.endswith(".xhtml")
            ]
            [link] = [
                node
                for chapter in chapters
                for node in chapter.iter(xhtml + "a")
                if unquote(urlsplit(node.get("href", "")).fragment) == label
            ]
            assert any(node.get("id") == label for chapter in chapters for node in chapter.iter())
    assert "".join(link.itertext()).strip() == "1"


def test_office_source_reference_reuses_frozen_figure_for_duplicate_target(tmp_path: Path) -> None:
    if not shutil.which("pandoc") or not shutil.which("pandoc-crossref"):
        pytest.skip("Pandoc and pandoc-crossref are required for native source references")
    _admitted_project(tmp_path, cross_chapter_figure=True, duplicate_figure=True)
    write_rendered_provenance_receipt(tmp_path, PROJECT)
    directory = tmp_path / "output/readiness/duplicate-figure-reference"
    directory.mkdir(parents=True)
    reference = build_office_source_reference(
        tmp_path,
        directory,
        PROJECT,
        NativeArtifact("manuscript:docx", "docx", "missing-candidate.docx"),
        SnapshotReader(tmp_path),
        env=native_environment(tmp_path, Path(sys.executable), directory),
        deadline=time.monotonic() + 60,
        run_id="duplicate-figure-reference",
    )
    assert reference["writer"]["original_exit_code"] == 0
    figures = reference["figures"]
    assert len(figures) == 2
    assert figures[0]["original_target"] == figures[1]["original_target"]
    assert figures[0]["consumed"] == figures[1]["consumed"]
    assert figures[0]["consumed"]["path"].endswith("/source-figure-0.png")
    assert not (directory / "source-figure-1.png").exists()
    readback_dir = directory / "readback"
    readback_dir.mkdir()
    readback = read_office_package_ast(
        tmp_path,
        readback_dir,
        reference["package"],
        "docx",
        env=native_environment(tmp_path, Path(sys.executable), readback_dir),
        deadline=time.monotonic() + 60,
        run_id="duplicate-figure-reference",
    )
    assert readback["tool"]["original_exit_code"] == 0
    document = json.loads((tmp_path / readback["ast"]["path"]).read_bytes())
    targets = []

    def collect_images(value) -> None:
        if isinstance(value, dict):
            if value.get("t") == "Image":
                targets.append(value["c"][2][0])
            for child in value.values():
                collect_images(child)
        elif isinstance(value, list):
            for child in value:
                collect_images(child)

    collect_images(document["blocks"])
    assert len(targets) == 2 and targets[0] == targets[1]


def test_source_reference_epub_repairs_cross_chapter_figure_before_finalization(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("actual Pandoc unavailable")
    from io import BytesIO
    import zipfile

    import defusedxml.ElementTree as safe_et

    from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes

    _admitted_project(tmp_path, cross_chapter_figure=True)
    write_rendered_provenance_receipt(tmp_path, PROJECT)
    directory = tmp_path / "output/readiness/epub-figure-reference"
    directory.mkdir(parents=True)
    reference = build_office_source_reference(
        tmp_path,
        directory,
        PROJECT,
        NativeArtifact("manuscript:epub", "epub", "missing-candidate.epub"),
        SnapshotReader(tmp_path),
        env=native_environment(tmp_path, Path(sys.executable), directory),
        deadline=time.monotonic() + 45,
        run_id="invented-epub-figure-reference",
    )

    assert reference["writer"]["original_exit_code"] == 0
    package = (tmp_path / reference["package"]["path"]).read_bytes()
    namespace = "{http://www.w3.org/1999/xhtml}"
    label = "fig:source-reference"
    referrer = "EPUB/text/ch002.xhtml"
    href = f"ch001.xhtml#{label}"
    mutated = BytesIO()
    with zipfile.ZipFile(BytesIO(package)) as original, zipfile.ZipFile(mutated, "w") as broken:
        first = safe_et.fromstring(original.read("EPUB/text/ch001.xhtml"))
        [target] = [node for node in first.iter(namespace + "figure") if node.get("id") == label]
        assert "Source-only caption." in "".join(target.itertext())
        second = safe_et.fromstring(original.read(referrer))
        assert href in [node.get("href") for node in second.iter(namespace + "a")]
        for member in original.infolist():
            content = original.read(member.filename)
            if member.filename == referrer:
                good = f'href="{href}"'.encode()
                assert content.count(good) == 1
                content = content.replace(good, f'href="#{label}"'.encode(), 1)
            broken.writestr(member, content)

    # Readback must reject a broken package even when a unique figure exists.
    with pytest.raises(ValueError, match="EPUB figure link has no destination"):
        parse_native_bytes("epub", mutated.getvalue())


@pytest.mark.parametrize(
    "candidate_name",
    (
        "baseline",
        "changed-number",
        "tiny-text",
        "opaque-overlay",
        "figure-baseline",
        "changed-figure-detail",
        "wrong-citation",
    ),
)
def test_real_full_native_page_reference_rejects_valid_mutants(tmp_path: Path, candidate_name: str) -> None:
    from infrastructure.core.files.secure_write import atomic_write_bytes_confined
    from infrastructure.reporting.native_format_acceptance_checks import audit_pdf_raster, parse_native_bytes
    from infrastructure.reporting.native_format_pdf_oracles import pdf_control_bytes
    from infrastructure.reporting.native_office_reference_visual import inspect_office_reference_projection

    if not shutil.which("pdftoppm") or not shutil.which("pdffonts"):
        pytest.skip("actual PDF raster/font tools unavailable")
    directory = tmp_path / "output/readiness/full-pages"
    directory.mkdir(parents=True)
    env = native_environment(tmp_path, Path(sys.executable), directory)
    deadline = time.monotonic() + 45
    observed = []
    for ordinal, name in enumerate(("baseline", candidate_name)):
        cell = directory / str(ordinal)
        cell.mkdir()
        if candidate_name in {"figure-baseline", "changed-figure-detail", "wrong-citation"}:
            from infrastructure.reporting.native_projection_checks import projection_control_fixture

            data = projection_control_fixture("baseline" if ordinal == 0 or name == "figure-baseline" else name)[0]
        else:
            data = pdf_control_bytes(name)
        original = cell / "original.pdf"
        atomic_write_bytes_confined(tmp_path, original, data, mode=0o600)
        reader = SnapshotReader(tmp_path)
        snapshot = reader.read(original.relative_to(tmp_path).as_posix())
        raster = audit_pdf_raster(
            tmp_path,
            cell,
            snapshot,
            parse_native_bytes("pdf", data),
            env=env,
            deadline=deadline,
            run_id="invented-full-page-controls",
            ordinal=0,
        )
        pixels = tuple(reader.read(row["path"]).content for row in raster["rasters"])
        observed.append((data, pixels))
    reference_pdf, reference_pixels = observed[0]
    for candidate_pdf, candidate_pixels in observed[1:]:
        result = inspect_office_reference_projection(
            reference_pdf, reference_pixels, candidate_pdf, candidate_pixels, deadline=deadline
        )
        if candidate_name in {"baseline", "figure-baseline"}:
            assert result["status"] == "observed" and not result["findings"]
        else:
            assert result["status"] == "failed"
            required = "office.reference.link" if candidate_name == "wrong-citation" else "office.reference.pixels"
            assert any(row["code"] == required for row in result["findings"])


def test_compressed_native_image_rejects_before_unbounded_expansion() -> None:
    import tracemalloc
    import zlib
    from pdfminer.pdftypes import PDFStream
    from pdfminer.psparser import LIT
    from infrastructure.reporting.native_office_reference_visual import _bounded_stream_data

    compressed = zlib.compress(b"x" * (1024 * 1024))
    stream = PDFStream({"Filter": LIT("FlateDecode")}, compressed)
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="expansion exceeds finite decode budget"):
            _bounded_stream_data(stream, 4096)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 128 * 1024
    assert stream.data is None and stream.get_rawdata() == compressed


def test_predictor_rejects_oversized_row_before_allocation() -> None:
    import tracemalloc
    import zlib
    from pdfminer.pdftypes import PDFStream
    from pdfminer.psparser import LIT
    from infrastructure.reporting.native_office_reference_visual import _bounded_stream_data

    stream = PDFStream(
        {"Filter": LIT("FlateDecode"), "DecodeParms": {"Predictor": 12, "Columns": 1_000_000_000, "Colors": 3}},
        zlib.compress(b"\x00x"),
    )
    tracemalloc.start()
    try:
        with pytest.raises(ValueError, match="predictor row exceeds finite decode budget"):
            _bounded_stream_data(stream, 4096)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 128 * 1024


def test_raster_dimension_guard_precedes_pixel_decode() -> None:
    import struct
    import zlib
    from infrastructure.reporting.native_format_pdf_oracles import pdf_control_bytes
    from infrastructure.reporting.native_office_reference_visual import native_page_projection

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + kind + data + struct.pack("!I", zlib.crc32(kind + data))

    # Valid PNG header declares >60M pixels; tiny body deliberately cannot load
    # those pixels. The required geometry rejection must precede that decoder.
    raster = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack("!IIBBBBB", 8001, 8000, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00"))
        + chunk(b"IEND", b"")
    )
    with pytest.raises(ValueError, match="page exceeds finite pixel budget"):
        native_page_projection(pdf_control_bytes("baseline"), (raster,), deadline=time.monotonic() + 5)


@pytest.mark.parametrize(
    "predictor,encoded",
    (
        (15, b"\x00\x01\x02\x03\x00\x02\x04\x06"),
        (15, b"\x01\x01\x01\x01\x01\x02\x02\x02"),
        (15, b"\x02\x01\x02\x03\x02\x01\x02\x03"),
        (15, b"\x03\x01\x02\x02\x03\x02\x02\x03"),
        (15, b"\x04\x01\x01\x01\x04\x01\x02\x02"),
        (2, b"\x01\x01\x01\x02\x02\x02"),
    ),
)
def test_bounded_predictors_preserve_actual_pdf_decoder_bytes(predictor: int, encoded: bytes) -> None:
    import zlib
    from pdfminer.pdftypes import PDFStream
    from pdfminer.psparser import LIT
    from infrastructure.reporting.native_office_reference_visual import _bounded_stream_data

    attrs = {
        "Filter": LIT("FlateDecode"),
        "DecodeParms": {"Predictor": predictor, "Columns": 3, "Colors": 1, "BitsPerComponent": 8},
    }
    compressed = zlib.compress(encoded)
    original = PDFStream(attrs, compressed).get_data()
    assert original == b"\x01\x02\x03\x02\x04\x06"
    assert _bounded_stream_data(PDFStream(attrs, compressed), 64) == original


def test_office_semantics_transmission_attributes_are_deterministic(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("actual Pandoc unavailable")
    from infrastructure.rendering.office_native_projection import office_semantics_filter_path

    source = tmp_path / "transmission.md"
    source.write_text(
        "```{=latex}\n"
        "\\thispagestyle{empty}\n"
        "\\setlength{\\parskip}{0pt}\n"
        "\\setlength{\\itemsep}{0pt}\n"
        "\\begin{samepage}\n"
        "\\scriptsize\n"
        "```\n\nHello\n\n```{=latex}\n\\end{samepage}\n```\n",
        encoding="utf-8",
    )
    expected = [
        ["style", "break-inside: avoid; page-break-inside: avoid; font-size: 70%; margin: 0;"],
        ["custom-style", "TemplateTransmission"],
    ]
    for _ in range(12):
        result = subprocess.run(
            [
                shutil.which("pandoc"),
                str(source),
                "--from=markdown",
                "--to=json",
                "--metadata=office-native-target:epub",
                "--lua-filter",
                str(office_semantics_filter_path()),
            ],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        document = json.loads(result.stdout)
        div = next(block for block in document["blocks"] if block["t"] == "Div")
        assert div["c"][0][2] == expected


@pytest.mark.parametrize("kind", ("docx", "epub"))
def test_office_semantics_preserves_admitted_mermaid_identity_across_frozen_assets(tmp_path: Path, kind: str) -> None:
    pandoc = shutil.which("pandoc")
    crossref = shutil.which("pandoc-crossref")
    if pandoc is None or crossref is None:
        pytest.skip("Pandoc and pandoc-crossref are required for native reference links")
    import subprocess
    from PIL import Image
    from infrastructure.rendering.office_native_projection import office_semantics_filter_path
    from infrastructure.rendering._pandoc_filters import formalism_filter_path
    from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes
    from infrastructure.reporting.native_office_reference import office_reference_metadata

    diagrams = tmp_path / "figures" / "mermaid_inline"
    diagrams.mkdir(parents=True)
    mermaid_png = diagrams / "inline_mermaid_0001_12abcdef3456.png"
    ordinary_png = tmp_path / "ordinary.png"
    Image.new("RGB", (40, 30), "blue").save(mermaid_png)
    Image.new("RGB", (40, 30), "green").save(ordinary_png)

    admitted_rel = "../figures/mermaid_inline/inline_mermaid_0001_12abcdef3456.png"
    alt = "Mermaid arrows connect nodes."
    source_md = tmp_path / "source.md"
    source_md.write_text(
        "---\n"
        f'office-admitted-mermaid-targets: ["{ordinary_png}"]\n'
        "---\n\n"
        "# Chapter One\n\n"
        "::: {#fig:mermaid-owner .diagram}\n\n"
        f'![Visible diagram caption.]({admitted_rel}){{width=82% data-template-max-height=4.2in alt="{alt}"}}\n\n'
        ":::\n\n"
        "::: {#fig:ordinary}\n\n"
        f"![Ordinary caption.]({ordinary_png}){{data-template-max-height=4.2in}}\n\n"
        ":::\n\n"
        "# Chapter Two\n\n"
        "See [@fig:mermaid-owner].\n",
        encoding="utf-8",
    )
    semantics_lua = str(office_semantics_filter_path())
    formalism_lua = str(formalism_filter_path())
    unfiltered_ast = json.loads(
        subprocess.check_output(
            [pandoc, str(source_md), "--from=markdown+yaml_metadata_block", "--to=json", "--standalone"],
            text=True,
            timeout=30,
        )
    )
    semantic_ast = json.loads(
        subprocess.check_output(
            [
                pandoc,
                str(source_md),
                "--from=markdown+yaml_metadata_block",
                "--to=json",
                "--standalone",
                f"--metadata=office-native-target:{kind}",
                f"--metadata=office-admitted-mermaid-targets:{json.dumps([admitted_rel])}",
                "--lua-filter",
                semantics_lua,
                "--lua-filter",
                formalism_lua,
                "--metadata=linkReferences:true",
                "--filter",
                crossref,
                "--lua-filter",
                semantics_lua,
            ],
            text=True,
            timeout=30,
        )
    )
    assert "office-admitted-mermaid-targets" not in semantic_ast["meta"]

    frozen_mermaid = tmp_path / "source-figure-0.png"
    frozen_ordinary = tmp_path / "source-figure-1.png"
    frozen_mermaid.write_bytes(mermaid_png.read_bytes())
    frozen_ordinary.write_bytes(ordinary_png.read_bytes())
    pending = [unfiltered_ast["blocks"]]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            if node.get("t") == "Image":
                target = node["c"][2][0]
                node["c"][2][0] = str(frozen_mermaid if target == admitted_rel else frozen_ordinary)
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    unfiltered_ast["meta"].pop("office-admitted-mermaid-targets", None)
    unfiltered_ast["meta"]["office-admitted-mermaid-targets"] = office_reference_metadata([str(frozen_mermaid)])
    ref_ast_path = tmp_path / "source-reference-ast.json"
    ref_ast_path.write_text(json.dumps(unfiltered_ast), encoding="utf-8")
    package = tmp_path / f"source-reference.{kind}"
    subprocess.check_call(
        [
            pandoc,
            str(ref_ast_path),
            "--from=json",
            f"--to={kind}",
            "--standalone",
            "--metadata=title:Mermaid Reference",
            "--lua-filter",
            semantics_lua,
            "--lua-filter",
            formalism_lua,
            "--metadata=linkReferences:true",
            "--filter",
            crossref,
            "--lua-filter",
            semantics_lua,
            "--output",
            str(package),
        ],
        timeout=30,
    )
    if kind == "epub":
        from infrastructure.rendering._epub_figure_links import apply_epub_figure_links

        apply_epub_figure_links(package)
        parse_native_bytes("epub", package.read_bytes())
        xhtml = "{http://www.w3.org/1999/xhtml}"
        with ZipFile(package) as archive:
            ch1 = ElementTree.fromstring(archive.read("EPUB/text/ch001.xhtml"))
            ch2 = ElementTree.fromstring(archive.read("EPUB/text/ch002.xhtml"))
        [fig] = [n for n in ch1.iter(xhtml + "figure") if n.get("id") == "fig:mermaid-owner"]
        assert "Visible diagram caption." in "".join(fig.itertext())
        assert [n for n in ch1.iter(xhtml + "figure") if n.get("id") == "fig:ordinary"] == []
        assert any(n.get("href") == "ch001.xhtml#fig:mermaid-owner" for n in ch2.iter(xhtml + "a"))
    else:
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with ZipFile(package) as archive:
            doc = ElementTree.fromstring(archive.read("word/document.xml"))
        hashed = "_" + sha1(b"fig:mermaid-owner", usedforsecurity=False).hexdigest()[-39:]
        [target] = [
            n.get(word + "name")
            for n in doc.iter(word + "bookmarkStart")
            if n.get(word + "name") in ("fig:mermaid-owner", hashed)
        ]
        [link] = [n for n in doc.iter(word + "hyperlink") if n.get(word + "anchor") == target]
        assert "".join(link.itertext()).strip() == "1"


@pytest.mark.parametrize("kind", ("docx", "epub"))
def test_office_alternatives_stay_with_their_authored_images(tmp_path: Path, kind: str) -> None:
    pandoc = shutil.which("pandoc")
    crossref = shutil.which("pandoc-crossref")
    if pandoc is None or crossref is None:
        pytest.skip("actual Pandoc and pandoc-crossref are required")

    import subprocess

    from PIL import Image

    from infrastructure.rendering.office_native_projection import office_semantics_filter_path

    captions = [
        "Regional chart.",
        "Process diagram.",
        "Opening illustration.",
        "Explicit description control.",
        "Following illustration.",
        "Closing illustration.",
    ]
    alternatives = [
        "Horizontal bars compare two regions.",
        "An arrow connects the two stages.",
        "The path enters an open square.",
        "A small circle lies within a larger circle.",
        "Three columns stand side by side.",
        "A line passes through the centre.",
    ]
    files = [f"image-{number}.png" for number in range(6)]
    for index, name in enumerate(files):
        Image.new("RGB", (32, 24), (30 * index, 80, 120)).save(tmp_path / name)

    def figure(index: int, *, explicit: bool = False) -> str:
        declared = f' alt="{alternatives[index]}"' if explicit else ""
        return f"![{captions[index]}]({files[index]}){{#fig:test-{index}{declared}}}"

    def comment(index: int) -> str:
        return f"<!-- alt: {alternatives[index]} -->"

    markdown = "\n\n".join(
        (
            "# Figures",
            figure(0),
            comment(0),
            "The diagram illustrates a different subject.",
            figure(1, explicit=True),
            "## Prefix comment",
            comment(2),
            figure(2),
            "## Explicit and adjacent alternatives",
            figure(3, explicit=True),
            comment(4),
            figure(4),
            figure(5),
            comment(5),
        )
    )
    source = tmp_path / "reader.md"
    source.write_text(markdown + "\n", encoding="utf-8")
    package = tmp_path / f"reader.{kind}"
    semantics = str(office_semantics_filter_path())
    subprocess.run(
        [
            pandoc,
            str(source),
            "--from=markdown",
            f"--to={kind}",
            "--standalone",
            "--metadata=title:Figure alternative controls",
            "--lua-filter",
            semantics,
            "--filter",
            crossref,
            "--lua-filter",
            semantics,
            "--output",
            str(package),
        ],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )
    with ZipFile(package) as archive:
        assert archive.testzip() is None
        if kind == "docx":
            word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            drawing = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
            root = ElementTree.fromstring(archive.read("word/document.xml"))
            observed = [node.get("descr") for node in root.iter(drawing + "docPr")]
            visible = " ".join(node.text or "" for node in root.iter(word + "t"))
        else:
            xhtml = "{http://www.w3.org/1999/xhtml}"
            root = ElementTree.fromstring(archive.read("EPUB/text/ch001.xhtml"))
            observed = [node.get("alt") for node in root.iter(xhtml + "img")]
            visible = " ".join("".join(node.itertext()) for node in root.iter(xhtml + "figcaption"))
    assert observed == alternatives
    assert all(caption in visible for caption in captions)
