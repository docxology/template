"""Independent equation layout controls on real 150 dpi image data."""

from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw

from infrastructure.reporting.native_pdf_equation_ink import equation_ink, equation_runs


def _glyph(text: str, x: float, y: float = 0.0) -> dict[str, Any]:
    return {"text": text, "x0": x, "x1": x + 6, "top": y, "bottom": y + 12, "size": 12.0}


def test_only_inline_operator_spacing_moves_rigid_runs() -> None:
    source = [_glyph("x", 0), _glyph("=", 9), _glyph("1", 18), _glyph("0", 24)]
    native = [_glyph("x", 20), _glyph("=", 31), _glyph("1", 42), _glyph("0", 48)]
    assert equation_runs(native, source, 1, inline=True) == (0, [(0, 1), (1, 2), (2, 4)])
    assert equation_runs(native, source, 1, inline=False)[0] > 0.6
    for index, bad in ((1, _glyph("=", 23)), (1, _glyph("=", 32)), (2, _glyph("1", 42, 2)), (3, _glyph("0", 52))):
        altered = native.copy()
        altered[index] = bad
        assert equation_runs(altered, source, 1, inline=True)[0] > 0.6


def test_inline_spacing_requires_a_source_space_or_an_operator_at_the_boundary() -> None:
    spaced = [_glyph("2", 0), _glyph("m", 10)]
    moved = [_glyph("2", 20), _glyph("m", 32)]
    assert equation_runs(moved, spaced, 1, inline=True, tex=r"2\ \mathrm{m}")[0] == 0
    assert equation_runs(moved, spaced, 1, inline=True, tex=r"2\mathrm{m}")[0] > 0.6
    assert equation_runs(moved, spaced, 1, inline=False, tex=r"2\ \mathrm{m}")[0] > 0.6
    relation = [_glyph(">", 0), _glyph("2", 9)]
    assert equation_runs([_glyph(">", 10), _glyph("2", 22)], relation, 1, inline=True)[0] == 0
    assert equation_runs([_glyph(">", 10), _glyph("2", 42)], relation, 1, inline=True)[0] > 0.6
    assert equation_runs([_glyph(">", 10), _glyph("2", 14)], relation, 1, inline=True)[0] > 0.6


def test_inline_return_requires_an_operator_and_preserves_the_next_baseline() -> None:
    source = [_glyph("n", 0), _glyph("=", 9), _glyph("6", 18), _glyph("0", 24)]
    wrapped = [_glyph("n", 80), _glyph("=", 90), _glyph("6", 0, 14), _glyph("0", 6, 14)]
    assert equation_runs(wrapped, source, 1, inline=True) == (0, [(0, 1), (1, 2), (2, 4)])
    assert equation_runs(wrapped, source, 1, inline=False)[0] > 0.6
    for y in (0, 4, 30):
        bad = [*wrapped[:2], _glyph("6", 0, y), _glyph("0", 6, y)]
        assert equation_runs(bad, source, 1, inline=True)[0] > 0.6
    assert equation_runs([*wrapped[:3], _glyph("0", 6, 15)], source, 1, inline=True)[0] > 0.6
    for glyphs in (source, wrapped):
        glyphs[1]["text"] = "1"
    assert equation_runs(wrapped, source, 1, inline=True)[0] > 0.6


def test_equation_ink_rejects_a_changed_sign_in_both_directions() -> None:
    glyphs = [_glyph("+", 0)]
    minus = Image.new("L", (13, 25), 255)
    ImageDraw.Draw(minus).rectangle((1, 11, 11, 13), fill=0)
    plus = minus.copy()
    ImageDraw.Draw(plus).rectangle((5, 5, 7, 19), fill=0)
    translated = Image.new("L", minus.size, 255)
    translated.paste(plus, (1, 0))
    assert equation_ink(plus, translated, glyphs, glyphs) == (True, 0)
    for native, expected in ((plus, minus), (minus, plus)):
        visible, error = equation_ink(native, expected, glyphs, glyphs)
        assert visible and error > 12
    assert not equation_ink(Image.new("L", minus.size, 255), minus, glyphs, glyphs)[0]
