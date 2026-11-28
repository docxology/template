"""Tests for the shared combined-edition pandoc argument assembly.

The DOCX, EPUB, and ebook lanes must hand one manuscript to pandoc under the
same resource-path, filter, crossref, and citation contract. These tests pin
the builder's contract order and prove the combined export lanes carry the
full resource-path triple (a missing leg silently drops images). Renderer
and ``which`` interception ride the same dependency-injection seams the
production code exposes (``docx_renderer=``/``epub_renderer=``/``which=``);
no module state is patched.
"""

from __future__ import annotations

import posixpath
import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from infrastructure.core.logging.diagnostic import DiagnosticReporter
from infrastructure.rendering import RenderManager
from infrastructure.rendering._combined_exports import render_combined_docx, render_combined_epub
from infrastructure.rendering._pandoc_args import combined_pandoc_args
from infrastructure.rendering.config import RenderingConfig
from infrastructure.rendering.office_native_projection import W

pytestmark = pytest.mark.timeout(120)

_CROSSREF_STUB = "/usr/bin/pandoc-crossref"


def _resource_paths(args: list[str]) -> list[str]:
    """Return the values of every ``--resource-path=`` argument, in order."""
    return [arg.removeprefix("--resource-path=") for arg in args if arg.startswith("--resource-path=")]


def _make_manager(tmp_path: Path) -> RenderManager:
    """Create a RenderManager with all output dirs under tmp_path."""
    cfg = RenderingConfig(
        pdf_dir=str(tmp_path / "output/pdf"),
        docx_dir=str(tmp_path / "output/docx"),
        epub_dir=str(tmp_path / "output/epub"),
        figures_dir=str(tmp_path / "output/figures"),
        web_dir=str(tmp_path / "output/web"),
        output_dir=str(tmp_path / "output"),
    )
    return RenderManager(config=cfg)


def _combined_md_fixture(project_root: Path, text: str) -> None:
    """Place a combined markdown where resolve_combined_markdown finds it."""
    pdf_dir = project_root / "output" / "pdf"
    pdf_dir.mkdir(parents=True)
    (pdf_dir / "_combined_manuscript.md").write_text(text, encoding="utf-8")


def test_combined_pandoc_args_emits_contract_order(tmp_path: Path) -> None:
    """Resource paths, formalism filter, crossref, then citeproc + bibliographies."""
    manuscript_dir = tmp_path / "manuscript"
    figures_dir = tmp_path / "output" / "figures"
    bib = manuscript_dir / "references.bib"
    bib.parent.mkdir(parents=True)
    bib.write_text("@article{test, title={Test}}\n", encoding="utf-8")

    # Pin the crossref-present branch: CI installs pandoc but not
    # pandoc-crossref, so the real resolver is environment-dependent.
    args = combined_pandoc_args(
        [manuscript_dir, figures_dir, figures_dir.parent],
        [bib],
        edition="DOCX",
        which=lambda _name: _CROSSREF_STUB,
    )

    assert _resource_paths(args) == [str(manuscript_dir), str(figures_dir), str(figures_dir.parent)]
    formalism = [i for i, arg in enumerate(args) if arg.startswith("--lua-filter")]
    crossref = [i for i, arg in enumerate(args) if arg == "--filter"]
    citeproc = args.index("--citeproc")
    assert formalism and crossref and formalism[0] < crossref[0] < citeproc
    assert args[citeproc + 1 :] == [f"--bibliography={bib}"]


def test_combined_pandoc_args_without_bibliographies_omits_citeproc(tmp_path: Path) -> None:
    """No resolved bibliography means no citeproc machinery is appended."""
    args = combined_pandoc_args(
        [tmp_path], [], edition="ebook", which=lambda _name: _CROSSREF_STUB, link_references=False
    )
    assert "--metadata=linkReferences:true" not in args

    assert "--citeproc" not in args
    assert not [arg for arg in args if arg.startswith("--bibliography=")]
    assert "--filter" in args


def test_combined_pandoc_args_warns_by_edition_without_crossref(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A missing pandoc-crossref degrades to an edition-named warning."""
    import infrastructure.rendering._pandoc_args as module

    with caplog.at_level("WARNING", logger=module.logger.name):
        combined_pandoc_args([tmp_path], [], edition="EPUB", which=lambda _name: None)

    assert any("EPUB @fig:/@sec:/@tbl:/@eq:" in record.message for record in caplog.records)


def _fake_renderer(output_name: str) -> Any:
    """Return a renderer double recording kwargs, resolving to a real result."""

    def renderer(*args: object, **kwargs: object) -> SimpleNamespace:
        renderer.captured = kwargs
        return SimpleNamespace(output_path=Path(output_name), size_bytes=1024)

    renderer.captured = {}
    return renderer


@pytest.mark.parametrize("render_lane", ["docx", "epub"])
def test_combined_lanes_carry_full_resource_path_triple(
    tmp_path: Path,
    render_lane: str,
) -> None:
    """Every combined edition passes manuscript, figures, and figures-parent legs."""
    manuscript_dir = tmp_path / "manuscript"
    manuscript_dir.mkdir()
    _combined_md_fixture(tmp_path, "# Combined\n\nContent.\n")
    manager = _make_manager(tmp_path)
    reporter = DiagnosticReporter("test_project")
    fake = _fake_renderer(f"test.{render_lane}")

    if render_lane == "docx":
        render_combined_docx(manager, manuscript_dir, "myproject", reporter, docx_renderer=fake)
    else:
        render_combined_epub(manager, manuscript_dir, "myproject", reporter, epub_renderer=fake)

    extra_args = fake.captured["extra_args"]
    assert isinstance(extra_args, list)
    resource_values = _resource_paths(extra_args)
    assert len(resource_values) == 3, f"resource-path triple incomplete: {resource_values}"
    assert str(manuscript_dir) in resource_values
    assert any(value.endswith("/figures") for value in resource_values), f"figures leg missing from {resource_values}"
    assert any(value.endswith("/output") for value in resource_values), (
        f"figures-parent leg missing from {resource_values}"
    )


def test_portable_equation_references_link_to_numbered_target(tmp_path: Path) -> None:
    """The default native writers link an earlier reference to its numbered equation."""
    if not shutil.which("pandoc") or not shutil.which("pandoc-crossref"):
        pytest.skip("Pandoc and pandoc-crossref are required for native equation references")

    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    label = "eq:portable-model"
    _combined_md_fixture(
        tmp_path,
        f"# Introduction\n\nSee [@{label}].\n\n# Model\n\n$$\ny = x + 1\n$$ {{#{label}}}\n",
    )
    manager = _make_manager(tmp_path)
    reporter = DiagnosticReporter("equation_fixture")
    render_combined_docx(manager, manuscript, "equation_fixture", reporter)
    render_combined_epub(manager, manuscript, "equation_fixture", reporter)

    with ZipFile(tmp_path / "output/docx/equation_fixture_combined.docx") as package:
        document = ElementTree.fromstring(package.read("word/document.xml"))
    linked_numbers = [
        link
        for link in document.iter(W + "hyperlink")
        if link.get(W + "anchor") and "".join(link.itertext()).strip() == "1"
    ]
    assert len(linked_numbers) == 1, "DOCX must link the numbered equation reference"
    anchor = linked_numbers[0].attrib[W + "anchor"]
    [start] = [node for node in document.iter(W + "bookmarkStart") if node.get(W + "name") == anchor]
    [end] = [node for node in document.iter(W + "bookmarkEnd") if node.get(W + "id") == start.get(W + "id")]
    math = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    elements = list(document.iter())
    assert any(node.tag == math + "oMath" for node in elements[elements.index(start) : elements.index(end)])
    assert "(1)" in "".join(document.itertext())

    with ZipFile(tmp_path / "output/epub/equation_fixture_combined.epub") as package:
        sections = {
            name: ElementTree.fromstring(package.read(name)) for name in package.namelist() if name.endswith(".xhtml")
        }
    xhtml = "{http://www.w3.org/1999/xhtml}"
    references = []
    for origin, chapter in sections.items():
        for link in chapter.iter(xhtml + "a"):
            href = urlsplit(link.get("href", ""))
            if unquote(href.fragment) == label:
                references.append((origin, link, href))
    assert len(references) == 1, "EPUB must link the numbered equation reference"
    origin, link, href = references[0]
    target = posixpath.normpath(posixpath.join(posixpath.dirname(origin), unquote(href.path)))
    assert not href.scheme and not href.netloc and target in sections and target != origin
    [equation] = [node for node in sections[target].iter() if node.get("id") == label]
    assert "".join(link.itertext()).strip() == "1"
    assert "(1)" in "".join(equation.itertext())
    mathml = "{http://www.w3.org/1998/Math/MathML}"
    assert list(equation.iter(mathml + "math"))
