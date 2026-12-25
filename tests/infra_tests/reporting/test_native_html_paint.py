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
from infrastructure.reporting.native_format_browser_runtime import validate_capture_layout
from infrastructure.reporting.native_format_browser_oracles import _browser_tokens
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


def test_runtime_requires_consistent_browser_and_renderer_code_on_both_sides_of_paint() -> None:
    from infrastructure.reporting.native_format_browser_runtime import checked_paint_images

    binary = "/opt/google/chrome/chrome"
    library = "/usr/lib/libfontconfig.so.1"
    runtime = {"executable": binary, "digest": "1" * 64}
    digest = "2" * 64
    snapshot = {
        "schema_version": "template-linux-browser-images-v1",
        "application": runtime["digest"],
        "executable": binary,
        "roles": {"browser": [binary], "renderer": [binary, library]},
        "modules": {binary: {"sha256": digest, "bytes": 59}, library: {"sha256": "3" * 64, "bytes": 17}},
    }
    pair = {"before": snapshot, "after": snapshot}
    assert checked_paint_images(pair, runtime, digest)["browser"] == digest
    for field in ("before", "after"):
        absent = {**pair, field: {"unavailable": "missing consumer"}}
        assert "unavailable" in checked_paint_images(absent, runtime, digest)
        changed = {**pair, field: {**snapshot, "modules": {}}}
        assert "unavailable" in checked_paint_images(changed, runtime, digest)
    with pytest.raises(ValueError, match="selected browser"):
        checked_paint_images(pair, runtime, "4" * 64)
    altered = {**snapshot, "roles": {"browser": [binary, library]}}
    with pytest.raises(ValueError, match="selected browser"):
        checked_paint_images({"before": altered, "after": altered}, runtime, digest)


def _source(text: list[str]) -> dict[str, Any]:
    paragraph = {"t": "Para", "c": [{"t": "Str", "c": word} for word in text]}
    return compile_source_character_runs(json.dumps({"blocks": [paragraph], "meta": {}}).encode())


def _dom(text: str) -> dict[str, Any]:
    characters = [{"character": ch, "boxes": [[i, 2, 1, 3]]} for i, ch in enumerate(text)]
    return {"text": [{"text": text, "characters": characters}]}


def test_numbered_edition_separates_navigation_and_retains_global_section_ordinals() -> None:
    from infrastructure.rendering._web_source_context import project_source_context_ast, source_context_tokens
    from infrastructure.reporting.native_format_html_text_edition import resolve_text_edition

    bodies = (b"# First", b"# Second")
    blocks: list[dict[str, Any]] = []
    for label, (start, end) in zip(("First", "Second"), source_context_tokens(bodies), strict=True):
        blocks.extend(
            [
                {"t": "RawBlock", "c": ["html", f"<!--{start}-->"]},
                {"t": "Header", "c": [1, [label.lower(), [], []], [{"t": "Str", "c": label}]]},
                {"t": "RawBlock", "c": ["html", f"<!--{end}-->"]},
            ]
        )
    raw = json.dumps({"blocks": blocks, "meta": {}}).encode()
    index = project_source_context_ast(raw, bodies)
    section = project_source_context_ast(raw, bodies, 1)
    edition = resolve_text_edition(raw, bodies, None, index)
    source = compile_source_character_runs(index, edition=edition)
    other = compile_source_character_runs(section, edition=resolve_text_edition(raw, bodies, 1, section))
    assert [row["text"] for row in other["runs"]] == ["2", "Second"]
    with pytest.raises(ValueError, match="different source page"):
        resolve_text_edition(raw, bodies, 1, index)
    with pytest.raises(ValueError, match="selected semantic edition"):
        compile_source_character_runs(section, edition=edition)
    skip = dict(
        _dom("Skip to main content")["text"][0], glyph_flow="skip-link", hidden=False, boxes=[[2, -40, 120, 16]]
    )
    contents = dict(_dom("1 First 2 Second")["text"][0], glyph_flow="contents")
    body = _dom("1 First 2 Second")["text"][0]
    dom = {
        "text": [skip, contents, body],
        "skip_link": {"target": "main-content", "keyboard": True, "unique": True},
    }
    result = map_source_character_runs(source, dom)
    assert not result["findings"] and not result["blockers"]
    assert result["navigation"]["index"] == 0
    body.update(_dom("1 First 3 Second")["text"][0])
    assert map_source_character_runs(source, dom)["findings"]
    skip.update(_dom("Unrelated title")["text"][0])
    with pytest.raises(ValueError, match="skip link"):
        map_source_character_runs(source, dom)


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


def test_contextual_space_retains_collapsed_line_end_kerning_context() -> None:
    from infrastructure.reporting.native_format_html_contextual_request import _inline_space

    run = {"following_space": True, "text": "YAML"}
    last = {
        "source_character_offset": 3,
        "text_index": 0,
        "character_index": 3,
        "boxes": [[10, 20, 44.75, 16]],
    }
    characters = [{"character": ch, "boxes": [[10, 20, 1, 16]]} for ch in "YAM"]
    characters += [
        {"character": "L", "boxes": [[43.75, 20, 9.1875, 16]]},
        {"character": " ", "boxes": [[54.75, 20, 0, 16]]},
    ]
    dom = {"text": [{"characters": characters}]}
    assert _inline_space(run, last, dom) == " "
    characters[-1]["boxes"] = [[54.75, 20, 0, 16], [10, 44, 0, 16]]
    assert not _inline_space(run, last, dom)
    characters[-1]["boxes"] = [[54.75, 40, 0, 16]]
    assert not _inline_space(run, last, dom)


def test_contextual_character_context_keeps_cross_node_kerning_without_painting_it() -> None:
    from infrastructure.reporting.native_format_html_contextual_request import _inline_space
    from infrastructure.reporting.native_format_html_reference_lines import line_markup

    style = {
        "font_family": "Liberation Serif",
        "font_size": "16px",
        "font_weight": "400",
        "font_style": "normal",
    }
    dom = {
        "text": [
            {
                "characters": [{"character": "y", "boxes": [[369.5, 10, 6.5, 16]]}],
                "glyph_style": style,
            },
            {
                "characters": [{"character": ".", "boxes": [[376, 10, 4, 16]]}],
                "glyph_style": {**style, "color": "rgb(0, 0, 0)"},
            },
        ]
    }
    run = {"text": "repository"}
    last = {
        "source_character_offset": len("repository") - 1,
        "text_index": 0,
        "character_index": len("repository") - 1,
        "boxes": [[369.5, 10, 6.5, 16]],
    }
    assert _inline_space(run, last, dom) == "."
    dom["text"][1]["glyph_style"] = {**style, "font_weight": "700"}
    assert _inline_space(run, last, dom) == ""
    dom["text"][1]["glyph_style"] = style
    word = {
        "source_id": "word",
        "character": "repository.",
        "reference_line": 0,
        "reference_css": "font-size:16px",
        "box": [369.5, 10, 64, 16],
        "font_px": 16,
        "shaped_run": {
            "glyphs": [{"glyph_id": 1, "source_cluster": index, "x_advance_units": 1024} for index in range(10)]
            + [{"glyph_id": 2, "source_cluster": 10, "x_advance_units": 512}],
            "units_per_em": 2048,
            "trailing_context": ".",
        },
    }
    markup = line_markup([word], target=[369.5, 10])
    assert "&quot;.&quot;" in markup
    assert "<span>repository</span>" in markup
    assert '<span style="color:transparent;text-decoration:none">.</span>' in markup
    assert "clip-path:" not in markup
    space_word = {
        **word,
        "character": "repository ",
        "shaped_run": {**word["shaped_run"], "trailing_context": " "},
    }
    space_markup = line_markup([space_word], target=[369.5, 10])
    assert '<span style="color:transparent;text-decoration:none"> </span>' in space_markup
    assert "clip-path:" not in space_markup
    painted = {
        **word,
        "reference_css": (
            "font-size:16px;color:#b91c1c;background:#ecf0f1;text-decoration:underline;"
            "padding:2px 4px;border-radius:3px;white-space:pre-wrap;width:max-content;"
        ),
    }
    painted_markup = line_markup([painted], target=[369.5, 10])
    outer = painted_markup.split(">", 1)[0]
    inner = painted_markup.split('<span style="', 1)[1].split('"', 1)[0]
    assert "font-size:16px;" in outer and "white-space:pre-wrap;" in outer and "width:max-content;" in outer
    assert "background:" not in outer and "text-decoration:" not in outer and "padding:" not in outer
    assert "background:#ecf0f1;" in inner
    assert "text-decoration:underline;" in inner
    assert "padding:2px 4px;" in inner and "border-radius:3px;" in inner


def test_glyph_reference_script_aligns_the_rendered_line_origin() -> None:
    from infrastructure.reporting.native_format_html_glyph_reference import GLYPH_REFERENCE_SCRIPT

    assert "r=range(0,1);" in GLYPH_REFERENCE_SCRIPT
    assert "r=range(linePrefix,linePrefix+1);" not in GLYPH_REFERENCE_SCRIPT
    assert "const b=r.getBoundingClientRect();" in GLYPH_REFERENCE_SCRIPT
    assert "e.style.left=(target[0]-b.x)+'px'" in GLYPH_REFERENCE_SCRIPT
    assert "nodes.push(e);" in GLYPH_REFERENCE_SCRIPT


def test_leading_space_context_keeps_painted_prefix_and_drops_collapsed_space() -> None:
    from infrastructure.reporting.native_format_html_shaped_scene import _leading_space_context

    assert _leading_space_context([{"character": " ", "boxes": [[10, 20, 5.5, 16]]}]) == (" ", [10, 20])
    assert _leading_space_context([{"character": " ", "boxes": [[16, 20, 0, 16]]}]) == ("", None)
    assert _leading_space_context([{"character": "x", "boxes": [[1, 2, 3, 4]]}]) == ("", None)
    assert _leading_space_context([]) == ("", None)


def test_soft_wrap_context_stays_transparent_and_never_paints_the_collapsed_space() -> None:
    from infrastructure.reporting.native_format_html_shaped_scene import _adjust_soft_wrap_shaped_run
    from infrastructure.reporting.native_format_html_reference_lines import line_markup

    shaped = {
        "text": "al. ",
        "trailing_context": " ",
        "soft_wrap_context": True,
        "units_per_em": 10,
        "glyphs": [
            {"glyph_id": 1, "source_cluster": 0, "x_advance_units": 5, "x_offset_units": 0},
            {"glyph_id": 2, "source_cluster": 1, "x_advance_units": 5, "x_offset_units": 0},
            {"glyph_id": 3, "source_cluster": 2, "x_advance_units": 4, "x_offset_units": 0},
            {"glyph_id": 3, "source_cluster": 3, "x_advance_units": 3, "x_offset_units": 0},
        ],
    }
    kept = _adjust_soft_wrap_shaped_run(shaped, [0, 0, 14.0, 16], 10)
    assert kept is shaped and "paint_context" not in kept
    word = {
        "source_id": "word",
        "character": "al. ",
        "reference_line": 0,
        "reference_css": "font-size:16px",
        "box": [0, 0, 14, 16],
        "shaped_run": kept,
    }
    markup = line_markup([word], target=[0, 0])
    assert '<span style="color:transparent;text-decoration:none"> </span>' in markup
    assert ">al. </span>" not in markup
    narrowed = _adjust_soft_wrap_shaped_run(shaped, [0, 0, 13.0, 16], 10)
    assert "trailing_context" not in narrowed and "soft_wrap_context" not in narrowed
    assert narrowed["text"] == "al."
    assert narrowed["glyphs"][-1]["x_advance_units"] == 3


def test_line_markup_preserves_native_leading_space_context() -> None:
    from infrastructure.reporting.native_format_html_reference_lines import line_markup, observed_segments

    word = {
        "source_id": "word",
        "character": "Word",
        "reference_line": 0,
        "reference_css": "font-size:16px",
        "box": [10, 5, 40, 16],
        "shaped_run": {"glyphs": [{"glyph_id": index} for index in range(1, 5)]},
    }
    markup = line_markup([word], prefix=" ", target=[6, 5])
    assert 'data-source-prefix="1"' in markup
    assert 'data-target="[6, 5]"' in markup
    assert "> <span>Word</span><i></i></span>" in markup
    row: dict[str, Any] = {
        "text": " Word",
        "platform_fonts": [{"postScriptName": "TestFace", "glyphCount": 5, "isCustomFont": True}],
        "segments": [{"source_id": "word", "text": "Word", "box": [10, 5, 40, 16], "baseline": [10, 20]}],
        "prefix": 1,
    }
    observed = list(observed_segments([word], [row]))
    assert len(observed) == 1
    source, actual, fonts, count = observed[0]
    assert source is word and actual is row["segments"][0] and fonts is row["platform_fonts"]
    assert count == 5
    with pytest.raises(ValueError, match="leading context"):
        line_markup([word], prefix="x")
    with pytest.raises(ValueError, match="lost a complete Source line"):
        list(observed_segments([word], [{**row, "text": "Word"}]))


def _png(rgb: tuple[int, int, int]) -> bytes:
    page = Image.new("RGB", (24, 16), "white")
    page.putpixel((7, 7), rgb)
    stream = BytesIO()
    page.save(stream, format="PNG")
    return stream.getvalue()


def test_outline_regions_count_each_channel_and_reject_changed_or_duplicate_faces() -> None:
    font = "TestFace"
    outlines = [{"glyph_id": 1, "bounds_units": [0, 0, 4, 4]}]
    glyph = {"glyph_id": 1, "x_offset_units": 0, "y_offset_units": 0, "x_advance_units": 4, "y_advance_units": 0}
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
    runtime = {"browser": "a" * 64, "application": "b" * 64, "image_digest": "c" * 64}
    scene: dict[str, Any] = {
        "paint_runtime": runtime,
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
        "platform_fonts": [{"postScriptName": font, "glyphCount": 1, "isCustomFont": True}],
        "box": box,
        "baseline": [6, 10],
    }
    dom: dict[str, Any] = {
        "source_font_buffers": [],
        "ready": "complete",
        "width": 24,
        "text": [row],
        "paint_runtime": runtime,
    }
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
    dom["paint_runtime"] = {**runtime, "image_digest": "d" * 64}
    assert inspect(_png((20, 0, 42)))["status"] == "blocked"
    dom["paint_runtime"] = runtime
    row["platform_fonts"][0]["glyphCount"] = 2
    assert inspect(_png((20, 0, 42)))["status"] == "fail"
    row["platform_fonts"][0]["glyphCount"] = 1
    glyph["x_advance_units"] = 3
    assert inspect(_png((20, 0, 42)))["status"] == "fail"
    glyph["x_advance_units"] = 4
    for color in ((17, 0, 42), (20, 3, 42), (20, 0, 45)):
        failed = inspect(_png(color))
        assert failed["status"] == "fail"
        assert failed["glyphs"][0]["pixels_over_error_2"] == 1
    scene["complete_outlines"].append(face)
    with pytest.raises(ValueError, match="ambiguous"):
        inspect(_png((20, 0, 42)))


def test_source_equation_requires_ordered_tex_matching_glyphs_and_visible_sign() -> None:
    from infrastructure.reporting.native_format_html_math_paint import compare_equations

    deadline = time.monotonic() + 5
    box = [0, 0, 14, 12]
    minus = Image.new("RGB", (14, 12), "white")
    minus.paste("black", (1, 5, 13, 7))
    plus = minus.copy()
    plus.paste("black", (6, 1, 8, 11))
    row = {"box": box, "display": False, "glyphs": [["mjx-c", "mjx-c2212", "−", box]]}
    plan = [{"source_id": "ordinal-0", "tex": "-", "placement": row}]
    reference = {"inputs": ["-"], "rows": [row], "errors": 0}
    good, failures = compare_equations(plan, reference, minus, minus, deadline=deadline)
    assert not failures and good[0]["max_error"] == 0
    assert compare_equations(plan, reference, minus, plus, deadline=deadline)[1][0]["code"] == "html.math.source-ink"
    wrong = {**reference, "rows": [{**row, "glyphs": [["mjx-c", "mjx-c2B", "+", box]]}]}
    assert compare_equations(plan, wrong, minus, minus, deadline=deadline)[1][0]["code"] == "html.math.source-outlines"
    with pytest.raises(ValueError, match="ordered equation"):
        compare_equations(plan, {**reference, "inputs": ["+"]}, minus, minus, deadline=deadline)


def test_source_equation_comparison_ignores_adjacent_fractional_boundary_glyphs() -> None:
    from PIL import ImageDraw

    from infrastructure.reporting.native_format_html_math_paint import compare_equations

    box = [0.25, 0.5, 19.5, 15.0]
    reference = Image.new("RGB", (24, 20), "white")
    ImageDraw.Draw(reference).rectangle((4, 6, 12, 8), fill="black")
    candidate = reference.copy()
    # Ink belonging to adjacent line text starts outside the formula box but
    # touches the fractional boundary pixel row/column included by floor/ceil.
    ImageDraw.Draw(candidate).rectangle((19, 0, 19, 19), fill="black")
    ImageDraw.Draw(candidate).rectangle((0, 15, 23, 15), fill="black")
    row = {"box": box, "display": False, "glyphs": [["mjx-c", "mjx-c2212", "−", box]]}
    plan = [{"source_id": "ordinal-0", "tex": "-", "placement": row}]
    observation = {"inputs": ["-"], "rows": [row], "errors": 0}
    deadline = time.monotonic() + 5
    good, failures = compare_equations(plan, observation, reference, candidate, deadline=deadline)
    assert not failures
    assert good[0]["box_px"] == [1, 1, 19, 15]
    changed = reference.copy()
    ImageDraw.Draw(changed).rectangle((6, 7, 8, 7), fill="white")
    assert compare_equations(plan, observation, reference, changed, deadline=deadline)[1][0]["code"] == (
        "html.math.source-ink"
    )


def test_responsive_source_pixels_allow_lossless_reencoding_only() -> None:
    from types import SimpleNamespace

    from infrastructure.reporting.native_format_html_responsive import require_same_source_pixels

    original = _png((20, 0, 42))
    page = Image.open(BytesIO(original)).convert("RGBA")
    stream = BytesIO()
    page.save(stream, format="PNG", optimize=True)
    admitted = SimpleNamespace(content=original)
    require_same_source_pixels(SimpleNamespace(content=stream.getvalue()), admitted, relative="figure.png")
    altered = page.copy()
    altered.putpixel((7, 7), (21, 0, 42))
    changed = BytesIO()
    altered.save(changed, format="PNG")
    with pytest.raises(ValueError, match="admitted source pixels"):
        require_same_source_pixels(SimpleNamespace(content=changed.getvalue()), admitted, relative="figure.png")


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


def test_fixed_columns_quantize_non_final_widths_to_layout_units() -> None:
    count = 6
    source = {
        "source_id": "table1",
        "column_specs": [{"width": None}] * count,
        "rows": [{"cells": [{"row_span": 1, "col_span": 1}] * count}],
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
    x = 16.0
    widths = [57.15625] * 5 + [57.21875]
    cursor = x
    cells = []
    for width in widths:
        cells.append({"allocation": cell, "box": [cursor, 0, width, 30], "row_span": 1, "col_span": 1})
        cursor += width
    actual = {
        "box": [x, 0, 343, 30],
        "colgroup": [],
        "rows": [{"cells": cells}],
        "allocation": {**edges, "table_layout": "fixed", "border_collapse": "separate", "border_spacing": "0px"},
    }
    deadline = time.monotonic() + 5
    plan = compile_column_allocation(source, source, deadline=deadline)
    result = inspect_column_allocation(plan, actual, deadline=deadline)
    assert result["status"] == "pass"
    assert [row["width_px"] for row in result["expected_columns"]] == widths
    cells[-1]["box"][2] = 57.171875
    assert inspect_column_allocation(plan, actual, deadline=deadline)["status"] == "fail"


def test_dropped_latex_width_figure_calibrates_with_auto_max_width() -> None:
    from infrastructure.reporting.native_format_html_image_layout import responsive_layout

    source = {
        "attributes": ["", [], [["width", "0.78\\textwidth"]]],
        "native_target": "../figures/plot.png",
    }
    presentation = {"object_fit": "fill"}
    mobile = {
        "box": [16, 11278.453125, 358, 160.15625],
        "width": 1216,
        "height": 544,
        "layout": {
            "parent_box": [16, 11278.453125, 358, 193.734375],
            "style": None,
            "dimension_attributes": False,
            "max_height_attribute": None,
            "max_height": "none",
            "object_position": "50% 50%",
            "figure": True,
            "parent_link": True,
        },
        "presentation": presentation,
    }
    desktop = {
        "box": [100, 8723.53125, 1079.984375, 483.15625],
        "width": 1216,
        "height": 544,
        "layout": {
            "parent_box": [100, 8723.53125, 1080, 518.734375],
            "style": None,
            "dimension_attributes": False,
            "max_height_attribute": None,
            "max_height": "none",
            "object_position": "50% 50%",
            "figure": True,
            "parent_link": True,
        },
        "presentation": presentation,
    }
    assert responsive_layout(source, mobile, 390, web_comparison=True)["declared_percent"] is None
    desktop_layout = responsive_layout(source, desktop, 1280, web_comparison=True)
    assert desktop_layout["declared_percent"] is None
    assert desktop_layout["auto_limit"] == 1080
    source["attributes"][2] = [["width", "0.78in"]]
    assert responsive_layout(source, mobile, 390, web_comparison=True) is None


def test_browser_pixel_visibility_skips_whitespace_only_line_fragment() -> None:
    from PIL import ImageDraw

    from infrastructure.reporting.native_format_browser_oracles import inspect_browser_pixels

    page = Image.new("L", (80, 40), 255)
    ImageDraw.Draw(page).rectangle((4, 4, 8, 10), fill=0)
    ImageDraw.Draw(page).rectangle((18, 4, 22, 10), fill=0)
    stream = BytesIO()
    page.save(stream, format="PNG")
    row = {
        "text": "ab ",
        "boxes": [[2, 2, 28, 10], [30, 2, 8, 10]],
        "characters": [
            {"character": "a", "offset_utf16": 0, "boxes": [[2, 2, 14, 10]]},
            {"character": "b", "offset_utf16": 1, "boxes": [[16, 2, 14, 10]]},
            {"character": " ", "offset_utf16": 2, "boxes": [[30, 2, 8, 10]]},
        ],
        "math_owner": False,
    }
    dom = {"width": 80, "height": 40, "text": [row], "math": [], "math_leaf_census": []}
    result = inspect_browser_pixels(dom, stream.getvalue(), [0])
    assert not any(item["code"] == "html.visual.invisible" for item in result["findings"])
    assert len(result["regions"]) == 1
    blank = BytesIO()
    Image.new("L", (80, 40), 255).save(blank, format="PNG")
    invisible = inspect_browser_pixels(dom, blank.getvalue(), [0])
    assert [item for item in invisible["findings"] if item["code"] == "html.visual.invisible"] == [
        {"code": "html.visual.invisible", "text_index": 0}
    ]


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


def test_inline_suffix_retains_both_native_owners_and_signs() -> None:
    rows: list[dict[str, Any]] = [
        {"text": "Step"},
        {"text": "s: −", "joined": True},
        {"text": "2", "joined": True},
        {"text": "mV", "joined": False},
        {"text": "3", "math_owner": True},
        {"text": "x", "joined": True},
    ]
    assert _browser_tokens(rows) == (["Steps", ":", "−", "2", "mV", "x"], [[0, 1], [1], [1], [2], [3], [5]])
    for field, value in (("joined", False), ("text", " s: −"), ("footnote_id", "fn1")):
        split = [rows[0], {**rows[1], field: value}]
        assert _browser_tokens(split)[0][0] == "Step"


@pytest.mark.parametrize("width", [390, 1280])
def test_layout_matches_full_width_pixels_before_and_after_capture(width: int) -> None:
    def metrics(w: int, h: int) -> dict[str, Any]:
        return {
            "cssLayoutViewport": {"pageX": 0, "pageY": 0, "clientWidth": w, "clientHeight": 900},
            "cssContentSize": {"width": w, "height": h},
        }

    current = metrics(width, 2357)
    validate_capture_layout({"before": current, "after": current}, width, 2357)
    for wrong in (metrics(width - 15, 2357), metrics(width, 2356), metrics(width, 2305), {}):
        for original, final in ((wrong, current), (current, wrong)):
            with pytest.raises(ValueError, match="layout"):
                validate_capture_layout({"before": original, "after": final}, width, 2357)
    with pytest.raises(ValueError, match="layout"):
        validate_capture_layout({"before": current}, width, 2357)
