"""Keep image census, caption aliases and registry walks inside one finite traversal."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from infrastructure.reporting.native_format_html_image_alt import _images, figure_caption_image_aliases
from infrastructure.reporting.native_format_pdf_semantic_plan import is_pandoc_text_leaf
from infrastructure.reporting.native_format_semantic_ast import compile_semantic_ast
from infrastructure.reporting.native_html_registry import held_registry, registered_images
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

SCOPE = "templates/template_textbook"
CAPTION = [{"t": "Str", "c": "Trajectory"}]
TARGET = ["../figures/trajectory.png", ""]
IMAGE = {"t": "Image", "c": [["", [], []], CAPTION, TARGET]}
FIGURE = {
    "t": "Figure",
    "c": [
        ["fig:trajectory", [], []],
        [None, [{"t": "Plain", "c": CAPTION}]],
        [{"t": "Plain", "c": [IMAGE]}],
    ],
}


def _ast(blocks: list[Any]) -> bytes:
    return json.dumps({"pandoc-api-version": [1, 23], "meta": {}, "blocks": blocks}, separators=(",", ":")).encode()


def _registry(root: Path) -> ArtifactSnapshot:
    path = root / "projects" / SCOPE / "output/figures/figure_registry.json"
    path.parent.mkdir(parents=True)
    path.write_text('[{"label":"fig:trajectory","filename":"trajectory.png","alt_text":"Rising values"}]')
    snapshot = held_registry(SnapshotReader(root), SCOPE)
    assert snapshot is not None
    return snapshot


def test_long_prose_keeps_every_typed_occurrence_and_late_image(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    # 27,000 pairs formerly cost 135,000 recursive visits to inline nodes alone.
    paragraph = {"t": "Para", "c": [{"t": "Str", "c": "word"}, {"t": "Space"}] * 135}
    decorative = {"t": "Image", "c": [["", [], []], [], TARGET]}
    note = {"t": "Note", "c": [{"t": "Para", "c": [decorative]}]}
    ast = _ast([{"t": "Para", "c": [note]}, *([paragraph] * 200), FIGURE])
    figure_path = "blocks/201/c/2/0/c/0"
    note_path = "blocks/0/c/0/c/0/c/0"
    assert [row["source_id"] for row in _images(ast)] == ["image-alt:" + figure_path, "image-alt:" + note_path]
    assert figure_caption_image_aliases(ast)[figure_path]["expected_alt"] == "Trajectory"
    rows = registered_images(ast, registry)
    assert rows[figure_path]["expected_alt"] == "Rising values"
    assert rows[note_path]["role"] == "decorative-reuse"
    result = compile_semantic_ast((("source.md", b"word " * 27000),), ast, html_registry=registry)
    assert sum(row["tag"] == "Space" for row in result["occurrences"]) == 27000
    assert [row[0] for row in result["images"]] == ["ast:" + figure_path, "ast:" + note_path]


def test_unrecognized_fields_and_nested_content_are_never_skipped(tmp_path: Path) -> None:
    extended = {"t": "Str", "c": "word", "other": FIGURE}
    malformed = {"t": "Space", "c": [IMAGE]}
    assert not any(is_pandoc_text_leaf(node) for node in (extended, malformed, {"t": "Str", "c": [IMAGE]}))
    ast = _ast([extended, malformed])
    assert len(_images(ast)) == 2
    assert "blocks/0/other/c/2/0/c/0" in figure_caption_image_aliases(ast)
    with pytest.raises(ValueError, match="exact parent Figure label"):
        registered_images(ast, _registry(tmp_path))


def test_original_recursive_visit_and_depth_limits_remain_enforced(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    ast = _ast([{"t": "Para", "c": [{"t": "Space"}] * 100_000}])
    with pytest.raises(ValueError, match="finite source AST bound"):
        _images(ast)
    with pytest.raises(ValueError, match="finite Source AST bound"):
        figure_caption_image_aliases(ast)
    with pytest.raises(ValueError, match="finite source AST bound"):
        registered_images(ast, registry)
    nested: Any = {"t": "Str", "c": "word"}
    for depth in range(1, 257):
        nested = [nested]
        if depth == 64:
            with pytest.raises(ValueError, match="finite source AST bound"):
                _images(_ast(nested))
    with pytest.raises(ValueError, match="finite Source AST bound"):
        figure_caption_image_aliases(_ast(nested))
    with pytest.raises(ValueError, match="finite source AST bound"):
        registered_images(_ast(nested), registry)
