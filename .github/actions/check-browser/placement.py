"""Check occurrence matching against genuine published diagram bytes."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from PIL import Image

from infrastructure.reporting.native_mermaid_placement import consumers_match, production_obligations
from infrastructure.reporting.native_mermaid_production_tool import RUNTIME_ADMISSION


def _asset(file: Path) -> tuple[str, str]:
    return file.as_posix(), hashlib.sha256(file.read_bytes()).hexdigest()


def test_web_print_and_portable_images_stay_with_their_consumer() -> None:
    folder = Path("projects/templates/template_formal/output/figures/mermaid_inline")
    pdf = [_asset(file) for file in sorted(folder.glob("*.png"))]
    web = [_asset(file) for file in sorted((folder / "web").glob("*.png"))]
    portable = []
    for file in sorted(folder.glob("*.png")):
        with Image.open(file) as image:
            rgb = hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()
        portable.append((_asset(file.with_suffix(".mmd"))[1], rgb))
    assert len(pdf) == len(web) == len(portable) == 2
    groups = {"pdf": pdf, "web": web, "portable": portable, "standalone": []}
    pages = {
        "manuscript:pdf": pdf,
        "manuscript:html": web,
        "manuscript:docx": portable,
        "manuscript:epub": portable,
    }
    required = set(pages)
    assert consumers_match(groups, pages, required)
    for key, rows in pages.items():
        assert not consumers_match(groups, {k: v for k, v in pages.items() if k != key}, required)
        for changed in (rows[:-1], rows[::-1], rows + rows[:1], [rows[0], (rows[1][0], rows[0][1])]):
            assert not consumers_match(groups, {**pages, key: changed}, required)
    assert not consumers_match(groups, {**pages, "manuscript:html": pdf}, required)


def test_visible_pitch_occurrences_are_required_in_each_medium() -> None:
    folder = Path("projects/templates/template_pitch_deck/output/figures")
    diagrams = [
        _asset(folder / (name + ".png")) for name in ("two_layer_architecture", "pipeline_stages", "integrity_stack")
    ]
    groups = {"pdf": [], "web": [], "portable": [], "standalone": diagrams}
    pages = {
        f"pitch:{length}:{kind}": diagrams[:1] if length == "short" else diagrams
        for length in ("short", "medium", "long")
        for kind in ("pdf", "pptx")
    }
    assert consumers_match(groups, pages, set(pages))
    for key in pages:
        assert not consumers_match(groups, {k: v for k, v in pages.items() if k != key}, set(pages))
    for kind in ("pdf", "pptx"):
        missing = {key: rows[:1] if key.endswith(kind) else rows for key, rows in pages.items()}
        assert not consumers_match(groups, missing, set(pages))


def test_missing_production_runtime_cannot_resolve_placement() -> None:
    assert production_obligations({}) == list(RUNTIME_ADMISSION)
    assert production_obligations({"paint_runtime": {"unavailable": "no process"}}) == list(RUNTIME_ADMISSION)
    with pytest.raises(ValueError, match="runtime identity"):
        production_obligations({"paint_runtime": {"application": "stale"}})
