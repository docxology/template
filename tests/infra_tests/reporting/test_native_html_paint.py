"""Exact codepoint attribution and native pixel error thresholds."""

from __future__ import annotations

from io import BytesIO
import json
import time
from typing import Any

from PIL import Image
import pytest

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_browser_figures import _premultiplied
from infrastructure.reporting.native_format_html_column_allocation import (
    compile_column_allocation,
    inspect_column_allocation,
)
from infrastructure.reporting.native_format_html_responsive import compare_paint
from infrastructure.reporting.native_format_html_table_witness import inspect_table_columns
from infrastructure.reporting.native_format_html_glyph_contours import (
    compile_source_character_runs,
    map_source_character_runs,
)
from infrastructure.reporting.native_format_html_shaped_scene import inspect_source_shaped_ink


def _source(text: list[str]) -> dict[str, Any]:
    paragraph = {"t": "Para", "c": [{"t": "Str", "c": word} for word in text]}
    return compile_source_character_runs(json.dumps({"blocks": [paragraph], "meta": {}}).encode())


def _dom(text: str) -> dict[str, Any]:
    characters = [{"character": ch, "boxes": [[i, 2, 1, 3]]} for i, ch in enumerate(text)]
    return {"text": [{"text": text, "characters": characters}]}


def test_character_offsets_are_exact_across_repeated_mixed_unicode_runs() -> None:
    source = _source(["−2", "e\u0301", "🗺", "−2"])
    dom = _dom("−2 e\u0301 🗺 −2")
    result = map_source_character_runs(source, dom)
    assert not result["findings"]
    assert [row["character_index"] for row in result["characters"]] == [0, 1, 3, 4, 6, 8, 9]
    assert not any("lack original" in reason for reason in result["blockers"])
    wrong = map_source_character_runs(source, _dom("+2 e\u0301 🗺 −2"))
    assert wrong["findings"] and any("lack original" in reason for reason in wrong["blockers"])
    dom["text"][0]["characters"] = [{"character": dom["text"][0]["text"], "boxes": []}]
    with pytest.raises(ValueError, match="one codepoint"):
        map_source_character_runs(source, dom)


def _png(rgb: tuple[int, int, int]) -> bytes:
    page = Image.new("RGB", (24, 16), "white")
    page.putpixel((7, 7), rgb)
    stream = BytesIO()
    page.save(stream, format="PNG")
    return stream.getvalue()


def test_outline_regions_count_each_channel_and_reject_changed_or_duplicate_faces() -> None:
    font = "TestFace"
    outlines = [{"glyph_id": 1, "bounds_units": [0, 0, 4, 4]}]
    glyph = {"glyph_id": 1, "x_offset_units": 0, "y_offset_units": 0, "x_advance_units": 1, "y_advance_units": 0}
    box = [6, 6, 4, 4]
    run = {
        "source_id": "word",
        "character": "x",
        "font_sha256": "f" * 64,
        "postscript_name": font,
        "box": box,
        "font_px": 10,
        "shaped_run": {"units_per_em": 10, "glyphs": [glyph]},
        "source_background": "#ffffff",
    }
    face = {"postscript_name": font, "glyphs": outlines}
    scene: dict[str, Any] = {
        "width": 24,
        "height": 16,
        "glyphs": [run],
        "findings": [],
        "blockers": [],
        "font_buffers": [],
        "complete_outlines": [face],
    }
    row = {
        "source_id": "word",
        "text": "x",
        "platform_fonts": [{"postScriptName": font}],
        "box": box,
        "baseline": [6, 10],
    }
    dom = {"source_font_buffers": [], "ready": "complete", "width": 24, "text": [row]}
    deadline = time.monotonic() + 5

    def inspect(image: bytes) -> dict[str, Any]:
        bound = {**scene, "digest": canonical_digest(scene)}
        return inspect_source_shaped_ink(bound, dom, _png((20, 0, 42)), image, deadline=deadline)

    passed = inspect(_png((18, 2, 44)))
    assert passed["status"] == "pass"
    observation = passed["glyphs"][0]
    assert observation["complete_shaped_outlines_digest"] == canonical_digest(outlines)
    assert observation["pixels_compared"] == 64
    assert observation["source_reference_ink_pixels"] == 1
    for color in ((17, 0, 42), (20, 3, 42), (20, 0, 45)):
        failed = inspect(_png(color))
        assert failed["status"] == "fail"
        assert failed["glyphs"][0]["pixels_over_error_2"] == 1
    scene["complete_outlines"].append(face)
    with pytest.raises(ValueError, match="ambiguous"):
        inspect(_png((20, 0, 42)))


def test_all_byte_alpha_pairs_preserve_rounding_and_pixel_order() -> None:
    pixel_data = bytearray()
    expected = bytearray()
    for alpha in range(256):
        for sample in range(256):
            colors = (sample, 255 - sample, sample // 2)
            pixel_data.extend((*colors, alpha))
            expected.extend(round(channel * alpha / 255) for channel in colors)
            expected.append(alpha)
    source = Image.frombytes("RGBA", (256, 256), bytes(pixel_data))
    assert _premultiplied(source) == expected


@pytest.mark.parametrize("implicit", [True, False])
def test_fixed_columns_replay_declarations_and_check_every_cell(implicit: bool) -> None:
    widths = [None, None] if implicit else [0.5651, 0.4349]
    source = {
        "source_id": "table1",
        "column_specs": [{"width": width} for width in widths],
        "rows": [{"cells": [{"row_span": 1, "col_span": 1}] * 2}],
    }
    edges = {
        "display": "table",
        "min_width": "0px",
        "max_width": "none",
        "borders": [0] * 4,
        "padding": [0] * 4,
        "box_sizing": "border-box",
        "direction": "ltr",
        "writing_mode": "horizontal-tb",
        "transform": "none",
    }
    cell = {**edges, "display": "table-cell", "padding": [8] * 4}
    columns = [
        {"style_width": "56%", "box": [0, 0, 112, 30]},
        {"style_width": "43%", "box": [112, 0, 86, 30]},
    ]
    boxes = [[0, 0, 99, 30], [99, 0, 99, 30]] if implicit else [c["box"] for c in columns]
    cells = [{"allocation": cell, "box": list(box), "row_span": 1, "col_span": 1} for box in boxes]
    actual = {
        "box": [0, 0, 198, 30],
        "colgroup": [] if implicit else columns,
        "rows": [{"cells": cells}],
        "allocation": {**edges, "table_layout": "fixed", "border_collapse": "separate", "border_spacing": "0px"},
    }
    deadline = time.monotonic() + 5
    plan = compile_column_allocation(source, source, deadline=deadline)
    assert inspect_column_allocation(plan, actual, deadline=deadline)["status"] == "pass"
    assert not inspect_table_columns(source, actual)["findings"]
    if not implicit:
        columns[0]["style_width"] = "57%"
        assert inspect_table_columns(source, actual)["findings"][0]["code"] == "html.table.column-width"
    cells[1]["box"][0] += 1
    assert inspect_column_allocation(plan, actual, deadline=deadline)["status"] == "fail"
    cell["padding"] = [0, 30, 0, 0]
    assert inspect_column_allocation(plan, actual, deadline=deadline)["blockers"]


def test_responsive_reference_requires_every_placement_and_detects_one_changed_sample() -> None:
    # Two occurrences of a single original file must each survive comparison.
    rows = [{"index": i, "box": [i * 12, 0, 12, 16], "natural": [24, 32], "complete": True} for i in range(2)]
    placements = {
        i: {"source_id": f"figure:{i}", "box": row["box"], "natural": row["natural"]} for i, row in enumerate(rows)
    }
    deadline = time.monotonic() + 5
    ref = _png((0, 0, 0))
    results = compare_paint(placements, {"responsive_images": rows}, ref, _png((3, 0, 0)), deadline=deadline)
    assert results[0]["kernel"]["pixels_over_error_2"] == 1
    assert results[0]["kernel"]["findings"][0]["code"] == "html.figure.localized-paint"
    assert results[1]["kernel"]["pixels_over_error_2"] == 0
    for wrong in (rows[:1], rows[::-1], rows * 2):
        with pytest.raises(ValueError, match="census"):
            compare_paint(placements, {"responsive_images": wrong}, ref, ref, deadline=deadline)
    rows[1]["natural"] = [12, 16]
    with pytest.raises(ValueError, match="decode"):
        compare_paint(placements, {"responsive_images": rows}, ref, ref, deadline=deadline)
