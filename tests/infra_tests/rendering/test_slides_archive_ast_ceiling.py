"""Archive slide decks keep a finite node ceiling sized for book-scale chapters.

The accessible composer walks the Pandoc tree recursively and projects writer
fallbacks, so it keeps the tighter 100,000-node ceiling. The archive route hands
one whole manuscript section to Pandoc's Beamer writer; a valid IMRaD methods
chapter measured ~130,000 nodes there, which the shared accessible ceiling
refused. These tests pin the archive ceiling, its upper bound, and that the
accessible boundary is unchanged.
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil

import pytest

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._slides_accessibility_limits import (
    MAX_ACCESSIBLE_PANDOC_AST_NODES,
    MAX_ACCESSIBLE_PANDOC_JSON_BYTES,
    MAX_ARCHIVE_PANDOC_AST_NODES,
    validate_accessible_ast_limits,
)
from infrastructure.rendering._pdf_mermaid import SlideRasters, slide_raster_name, slide_rasters
from infrastructure.rendering._slides_archive_source import _project_archive_blocks, prepare_archive_source
from infrastructure.rendering.config import RenderingConfig


def _node_count(document: object) -> int:
    count = 0
    stack = [document]
    while stack:
        value = stack.pop()
        count += 1
        if isinstance(value, dict):
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return count


def _chapter(path: Path, *, words: int) -> Path:
    """Write a plain prose chapter; ~5 Pandoc JSON nodes per word."""
    paragraphs = "\n\n".join(" ".join(["evidence"] * 100) for _ in range(words // 100))
    path.write_text(f"## Methods\n\n{paragraphs}\n", encoding="utf-8")
    return path


def test_archive_ceiling_is_finite_and_above_the_accessible_ceiling() -> None:
    assert MAX_ACCESSIBLE_PANDOC_AST_NODES < MAX_ARCHIVE_PANDOC_AST_NODES
    # The byte bound stays the binding allocation guard at either ceiling.
    assert MAX_ARCHIVE_PANDOC_AST_NODES < MAX_ACCESSIBLE_PANDOC_JSON_BYTES


def test_archive_ceiling_admits_a_tree_the_accessible_ceiling_refuses() -> None:
    document = {"blocks": [None] * MAX_ACCESSIBLE_PANDOC_AST_NODES}

    with pytest.raises(RenderingError, match=r"\[slides\.schema\.pandoc-limits\]"):
        validate_accessible_ast_limits(document, source="manuscript/03_methods.md")
    validate_accessible_ast_limits(
        document, source="manuscript/03_methods.md", maximum_nodes=MAX_ARCHIVE_PANDOC_AST_NODES
    )


def test_archive_ceiling_still_refuses_beyond_its_bound() -> None:
    document = {"blocks": [None] * MAX_ARCHIVE_PANDOC_AST_NODES}

    with pytest.raises(RenderingError, match=r"\[slides\.schema\.pandoc-limits\]") as exc_info:
        validate_accessible_ast_limits(
            document, source="manuscript/huge.md", maximum_nodes=MAX_ARCHIVE_PANDOC_AST_NODES
        )

    assert exc_info.value.context["maximum_nodes"] == MAX_ARCHIVE_PANDOC_AST_NODES
    assert exc_info.value.context["observed_nodes"] == MAX_ARCHIVE_PANDOC_AST_NODES + 1


@pytest.mark.parametrize("maximum", (0, -1, MAX_ARCHIVE_PANDOC_AST_NODES + 1, True, 1.5, None))
def test_node_ceiling_cannot_be_disabled_or_raised_past_the_archive_bound(maximum: object) -> None:
    with pytest.raises(ValueError, match="maximum_nodes"):
        validate_accessible_ast_limits({"blocks": []}, source="manuscript/x.md", maximum_nodes=maximum)  # type: ignore[arg-type]


@pytest.mark.slow
def test_real_pandoc_archive_source_admits_a_book_scale_chapter(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("Pandoc not installed")
    source = _chapter(tmp_path / "03_methods.md", words=24_000)
    output = tmp_path / "slides"
    output.mkdir()

    selected, temporaries = prepare_archive_source(
        RenderingConfig(slides_profile="archive", output_dir=str(output), slides_dir=str(output)),  # type: ignore[arg-type]
        source,
        output,
        manuscript_dir=None,
        figures_dir=None,
    )

    assert temporaries == (selected,)
    observed = _node_count(json.loads(selected.read_text(encoding="utf-8")))
    assert MAX_ACCESSIBLE_PANDOC_AST_NODES < observed <= MAX_ARCHIVE_PANDOC_AST_NODES


@pytest.mark.slow
def test_real_pandoc_archive_source_refuses_beyond_the_archive_ceiling_and_cleans_up(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("Pandoc not installed")
    source = _chapter(tmp_path / "huge.md", words=52_000)
    output = tmp_path / "slides"
    output.mkdir()

    with pytest.raises(RenderingError, match=r"\[slides\.schema\.pandoc-limits\]") as exc_info:
        prepare_archive_source(
            RenderingConfig(slides_profile="archive", output_dir=str(output), slides_dir=str(output)),  # type: ignore[arg-type]
            source,
            output,
            manuscript_dir=None,
            figures_dir=None,
        )

    assert exc_info.value.context["maximum_nodes"] == MAX_ARCHIVE_PANDOC_AST_NODES
    assert list(output.iterdir()) == []


def test_archive_removes_only_an_opening_print_break_before_a_heading(tmp_path: Path) -> None:
    opening = {"t": "RawBlock", "c": ["tex", r"\newpage"]}
    heading = {"t": "Header", "c": [1, ["", [], []], [{"t": "Str", "c": "Methods"}]]}
    literal = {"t": "CodeBlock", "c": [["", [], []], r"\newpage"]}
    blocks = [opening, heading, literal, opening, heading]
    _project_archive_blocks(blocks, None, tmp_path)
    assert blocks == [heading, literal, opening, heading]
    for content in ([opening], [opening, literal], [literal, heading], [opening, opening, heading]):
        expected = list(content)
        _project_archive_blocks(content, None, tmp_path)
        assert content == expected


def _current_raster(tmp_path: Path) -> tuple[Path, str, SlideRasters]:
    figures = tmp_path / "figures"
    output = figures / "mermaid_inline"
    output.mkdir(parents=True)
    source = "graph LR\n A-->B"
    key = hashlib.sha256(source.encode()).hexdigest()
    png = output / f"inline_mermaid_0003_{key[:12]}.png"
    png.write_bytes(
        base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
    )
    return png, source, {key: (png, hashlib.sha256(png.read_bytes()).hexdigest())}


def test_archive_receipts_are_local_to_one_export_and_bind_full_source(tmp_path: Path) -> None:
    png, source, images = _current_raster(tmp_path)
    figures = png.parent.parent
    assert slide_raster_name(source, figures) is None
    with slide_rasters(images):
        assert slide_raster_name(source, figures) == png.name
        assert slide_raster_name(source + "\n B-->C", figures) is None
        with slide_rasters({}):
            assert slide_raster_name(source, figures) is None
        with ThreadPoolExecutor(max_workers=1) as worker:
            assert worker.submit(slide_raster_name, source, figures).result() is None
        assert slide_raster_name(source, figures) == png.name
    assert slide_raster_name(source, figures) is None


@pytest.mark.parametrize("damage", ["missing", "changed", "linked", "elsewhere", "invalid_png"])
def test_archive_rejects_changed_or_unconfined_mermaid_bytes(tmp_path: Path, damage: str) -> None:
    png, source, images = _current_raster(tmp_path)
    figures = png.parent.parent
    if damage == "missing":
        png.unlink()
    elif damage == "changed":
        png.write_bytes(png.read_bytes() + b"moved")
    elif damage == "linked":
        copy = png.rename(tmp_path / "image.png")
        png.symlink_to(copy)
    elif damage == "elsewhere":
        figures = tmp_path
    elif damage == "invalid_png":
        png.write_bytes(b"not a png")
    with pytest.raises(RenderingError, match="Mermaid slide figure"), slide_rasters(images):
        slide_raster_name(source, figures)
    assert slide_raster_name(source, figures) is None


@pytest.mark.slow
def test_real_pandoc_archive_replaces_a_diagram_and_preserves_literal_examples(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("Pandoc not installed")
    png, source, images = _current_raster(tmp_path)
    output = tmp_path / "slides"
    output.mkdir()
    manuscript = tmp_path / "05_section.md"
    diagram = f"```mermaid\n{source}\n```"
    text = f"\\newpage\n\n# Methods\n\n{diagram}\n\n````markdown\n{diagram}\n````\n\n\\newpage\n\n# Next\n"
    manuscript.write_text(text, encoding="utf-8")
    with slide_rasters(images):
        selected, temporaries = prepare_archive_source(
            RenderingConfig(slides_profile="archive", output_dir=str(output), slides_dir=str(output)),  # type: ignore[arg-type]
            manuscript,
            output,
            manuscript_dir=tmp_path,
            figures_dir=png.parent.parent,
        )
    assert temporaries == (selected,)
    blocks = json.loads(selected.read_bytes())["blocks"]
    assert [block["t"] for block in blocks] == ["Header", "Figure", "CodeBlock", "RawBlock", "Header"]
    image = blocks[1]["c"][2][0]["c"][0]
    assert image["t"] == "Image" and image["c"][2] == [f"../figures/mermaid_inline/{png.name}", ""]
    assert blocks[2]["c"][1] == diagram
    assert manuscript.read_text(encoding="utf-8") == text


@pytest.mark.slow
def test_real_pandoc_mermaid_preserves_tab_identity(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("Pandoc not installed")
    png, source, _ = _current_raster(tmp_path)
    output = tmp_path / "slides"
    output.mkdir()
    manuscript = tmp_path / "05_section.md"
    tabbed = source.replace("\n ", "\n\t")
    spaced = tabbed.expandtabs(4)
    key = hashlib.sha256(tabbed.encode()).hexdigest()
    selected_png = png.rename(png.with_name(f"inline_mermaid_0001_{key[:12]}.png"))
    diagrams = "\n\n".join(f"```mermaid\n{body}\n```" for body in (spaced, tabbed))
    manuscript.write_text(f"# Diagram\n\n{diagrams}\n", encoding="utf-8")
    with slide_rasters({key: (selected_png, hashlib.sha256(selected_png.read_bytes()).hexdigest())}):
        selected, _ = prepare_archive_source(
            RenderingConfig(slides_profile="archive", output_dir=str(output), slides_dir=str(output)),  # type: ignore[arg-type]
            manuscript,
            output,
            manuscript_dir=tmp_path,
            figures_dir=png.parent.parent,
        )
    blocks = json.loads(selected.read_bytes())["blocks"]
    assert [block["t"] for block in blocks] == ["Header", "CodeBlock", "Figure"]
    assert blocks[1]["c"][1] == spaced
    assert blocks[2]["c"][2][0]["c"][0]["c"][2] == [f"../figures/mermaid_inline/{selected_png.name}", ""]


@pytest.mark.slow
def test_real_pandoc_mermaid_refuses_stale_sibling_figure(tmp_path: Path) -> None:
    if not shutil.which("pandoc"):
        pytest.skip("Pandoc not installed")
    png, source, images = _current_raster(tmp_path)
    output = tmp_path / "other" / "slides"
    output.mkdir(parents=True)
    stale = output.parent / "figures" / "mermaid_inline" / png.name
    stale.parent.mkdir(parents=True)
    stale.write_bytes(png.read_bytes() + b"stale")
    manuscript = tmp_path / "05_section.md"
    manuscript.write_text(f"# Diagram\n\n```mermaid\n{source}\n```\n", encoding="utf-8")
    with slide_rasters(images), pytest.raises(RenderingError, match="beside the slides"):
        prepare_archive_source(
            RenderingConfig(slides_profile="archive", output_dir=str(output), slides_dir=str(output)),  # type: ignore[arg-type]
            manuscript,
            output,
            manuscript_dir=tmp_path,
            figures_dir=png.parent.parent,
        )
    assert not list(output.iterdir())
