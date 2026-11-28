"""Verify EPUB figure destinations in real package bytes."""

from __future__ import annotations

import shutil
import zipfile
from html import escape
from pathlib import Path

import defusedxml.ElementTree as safe_et
import pytest
from PIL import Image

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._epub_figure_links import apply_epub_figure_links
from infrastructure.rendering._epub_package_validation import validate_epub_package
from infrastructure.rendering._pandoc_args import combined_pandoc_args
from infrastructure.rendering.epub_renderer import render_epub

_XHTML = "http://www.w3.org/1999/xhtml"
_TARGET = "EPUB/front/A figure.xhtml"
_SOURCE = "EPUB/text/ch02.xhtml"
_DECOY = "EPUB/unused.xhtml"


def _package(path: Path, *, front: str, second: str, decoy: str = "") -> None:
    container = (
        '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles>'
        '<rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/>'
        "</rootfiles></container>"
    )
    package = (
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest>'
        '<item id="front" href="front/A%20figure.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="text" href="text/ch02.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="notes" href="assets/notes.txt" media-type="text/plain"/>'
        '</manifest><spine><itemref idref="front"/><itemref idref="text"/></spine></package>'
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.comment = b"retain this package comment"
        archive.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)
        archive.writestr("META-INF/container.xml", container)
        archive.writestr("EPUB/package.opf", package)
        archive.writestr("EPUB/assets/notes.txt", "Ordinary publisher notes.")
        for member, content in ((_TARGET, front), (_SOURCE, second), (_DECOY, decoy)):
            archive.writestr(
                member, f'<html xmlns="{_XHTML}"><head><title>Figures</title></head><body>{content}</body></html>'
            )


def test_package_rewrites_only_live_bare_links_to_the_unique_figure(tmp_path: Path) -> None:
    path = tmp_path / "reader.epub"
    target = '<figure id="fig:café"><figcaption>Original figure.</figcaption></figure>'
    existing = {
        "same-chapter": "#fig:local",
        "legacy": "#fig:old-name",
        "qualified": "../front/A%20figure.xhtml#fig:caf%C3%A9",
        "inert": "#fig:caf%C3%A9",
        "external": "https://example.org/#fig:remote",
        "asset": "../assets/notes.txt#fig:notes",
        "ordinary": "#arbitrary-publisher-anchor",
        "top": "#top",
        "xml-base": "#fig:remote",
    }
    body = (
        '<template><a id="inert" href="#fig:caf%C3%A9">Example only</a></template>'
        '<figure id="fig:local"><figcaption>Local.</figcaption></figure>'
        '<a name="fig:old-name"/>'
        '<a id="xml-base" xml:base="https://example.org/" href="#fig:remote">Remote base</a>'
        '<a id="relocate" href="#fig:caf%C3%A9">Chapter reference</a>'
        + "".join(
            f'<a id="{identifier}" href="{href}">Existing link</a>'
            for identifier, href in existing.items()
            if identifier not in {"inert", "xml-base"}
        )
    )
    _package(path, front=target + '<figure id="fig:old-name"/>', second=body, decoy=target)
    with zipfile.ZipFile(path) as archive:
        with pytest.raises(ValueError, match="EPUB figure link has no destination"):
            validate_epub_package(archive)
        original = {name: archive.read(name) for name in archive.namelist()}
        layout = [(info.filename, info.compress_type) for info in archive.infolist()]
        comment = archive.comment

    apply_epub_figure_links(path)

    with zipfile.ZipFile(path) as archive:
        validate_epub_package(archive)
        assert [(info.filename, info.compress_type) for info in archive.infolist()] == layout
        assert archive.comment == comment
        assert all(archive.read(name) == payload for name, payload in original.items() if name != _SOURCE)
        chapter = safe_et.fromstring(archive.read(_SOURCE))
        links = {node.get("id"): node.get("href") for node in chapter.iter(f"{{{_XHTML}}}a") if node.get("href")}
        assert links == {**existing, "relocate": "../front/A%20figure.xhtml#fig:caf%C3%A9"}
    effective = path.read_bytes()
    apply_epub_figure_links(path)
    assert path.read_bytes() == effective


@pytest.mark.parametrize(
    ("front", "href"),
    [
        ("", "#fig:missing"),
        ('<figure id="ordinary"/><span id="ordinary"/>', "#ordinary"),
        ('<figure id="fig:figure"/>', "ch02.xhtml#fig:figure"),
        ('<figure id="fig:figure"/>', "absent.xhtml#fig:figure"),
        ('<template><figure id="fig:inert"/></template>', "#fig:inert"),
        ('<div id="fig:figure"/>', "#fig:figure"),
    ],
    ids=["missing", "ambiguous", "wrong-chapter", "missing-chapter", "inert", "other-element"],
)
def test_package_rejects_unresolved_figure_links_without_guessing(tmp_path: Path, front: str, href: str) -> None:
    path = tmp_path / "reader.epub"
    _package(path, front=front, second=f'<a href="{escape(href, quote=True)}">Reference</a>')
    original = path.read_bytes()

    with zipfile.ZipFile(path) as archive, pytest.raises(ValueError, match="EPUB figure link has no destination"):
        validate_epub_package(archive)
    with pytest.raises(ValueError, match="EPUB figure link has no destination"):
        apply_epub_figure_links(path)

    assert path.read_bytes() == original


@pytest.mark.parametrize("numbered", [False, True], ids=["plain", "numbered"])
def test_render_epub_links_to_native_figures_across_chapters(tmp_path: Path, numbered: bool) -> None:
    pandoc = shutil.which("pandoc")
    if pandoc is None or (numbered and shutil.which("pandoc-crossref") is None):
        pytest.skip("native Pandoc and its matching crossref filter are required")
    label = "fig:ordinary" if numbered else "ordinary-figure"
    reference = f"@{label}" if numbered else f"[target](#{label})"
    Image.new("RGB", (40, 30), "blue").save(tmp_path / "actual.png")
    src = tmp_path / "reader.md"
    src.write_text(
        "---\nlinkReferences: true\n---\n\n"
        f'# Introduction\n\n![Visible **figure** caption.](actual.png){{#{label} alt="A separate description."}}\n\n'
        f"Read {reference}.\n\n# Results\n\nSee {reference}.\n",
        encoding="utf-8",
    )
    args = combined_pandoc_args([tmp_path], [], edition="EPUB")
    output = tmp_path / "reader.epub"
    render_epub(src, output, title="Figure example", pandoc_path=pandoc, extra_args=args)
    original = output.read_bytes()
    render_epub(src, output, title="Figure example", pandoc_path=pandoc, extra_args=args)
    assert output.read_bytes() == original

    with zipfile.ZipFile(output) as archive:
        validate_epub_package(archive)
        first = safe_et.fromstring(archive.read("EPUB/text/ch001.xhtml"))
        second = safe_et.fromstring(archive.read("EPUB/text/ch002.xhtml"))
        [figure] = [node for node in first.iter(f"{{{_XHTML}}}figure") if node.get("id") == label]
        assert "Visible figure caption." in "".join(figure.itertext())
        assert [node.get("alt") for node in figure.iter(f"{{{_XHTML}}}img")] == ["A separate description."]
        assert f"#{label}" in [node.get("href") for node in first.iter(f"{{{_XHTML}}}a")]
        hrefs = [node.get("href") for node in second.iter(f"{{{_XHTML}}}a")]
        assert f"ch001.xhtml#{label}" in hrefs
        assert f"#{label}" not in hrefs


def test_render_epub_keeps_prior_output_when_a_figure_target_is_missing(tmp_path: Path) -> None:
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("native Pandoc is required")
    source = tmp_path / "reader.md"
    output = tmp_path / "reader.epub"
    source.write_text("# Introduction\n\nOriginal chapter.\n", encoding="utf-8")
    render_epub(source, output, title="Original", pandoc_path=pandoc)
    original = output.read_bytes()
    source.write_text("# Introduction\n\nA [missing figure](#fig:missing).\n", encoding="utf-8")

    with pytest.raises(RenderingError, match="EPUB figure link has no destination"):
        render_epub(source, output, title="Changed", pandoc_path=pandoc)

    assert output.read_bytes() == original
    assert not list(tmp_path.glob(".reader.epub.*"))
