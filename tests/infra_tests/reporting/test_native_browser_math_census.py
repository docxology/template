"""Math-owned text rows never satisfy literal text or character-census obligations."""

from __future__ import annotations

import io

import pytest

from infrastructure.reporting.native_format_browser_oracles import inspect_browser_dom
from infrastructure.reporting.native_format_content_contracts import (
    ContentBlock,
    NativeContentContract,
    text_tokens,
)
from infrastructure.reporting.native_format_html_local_paint import inspect_local_paint


def _row(text: str, *, math_owner: bool, characters: list[dict[str, object]] | None) -> dict[str, object]:
    return {
        "text": text,
        "math_owner": math_owner,
        "characters": characters,
        "footnote_id": None,
        "hidden": False,
        "clipped": False,
        "overflow": False,
        "boxes": [[1.0, 1.0, 10.0, 10.0]],
        "font_px": 14.4,
    }


def _dom() -> dict[str, object]:
    return {
        "ready": "complete",
        "width": 390,
        "text": [
            # A rendered math decimal point; the capture script deliberately
            # leaves its character census empty.
            _row("0.02", math_owner=True, characters=[]),
            _row(
                ".",
                math_owner=False,
                characters=[{"character": ".", "offset_utf16": 0, "boxes": [[1.0, 1.0, 5.0, 5.0]]}],
            ),
        ],
        "images": [],
        "math": [],
        "math_leaf_census": [],
    }


def _pixels() -> bytes:
    from PIL import Image, ImageDraw

    image = Image.new("L", (20, 20), 255)
    # A glyph mark inside the box: visibility needs contrast in the ROI, not a
    # uniformly white or uniformly black crop.
    ImageDraw.Draw(image).rectangle([2, 2, 4, 4], fill=0)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _punctuation_contract() -> NativeContentContract:
    # The semantic AST compiler flushes at every Math node, so a trailing
    # sentence period becomes this punctuation-only literal block.
    return NativeContentContract(
        "invented:math-boundary",
        (("invented.md", "0" * 64),),
        (ContentBlock("ast:blocks/30/c:text:6", "body", 6, text_tokens(".")),),
        (),
    )


def test_math_rows_cannot_satisfy_a_punctuation_only_literal_block() -> None:
    observation = inspect_browser_dom(_dom(), _punctuation_contract())
    assert observation["findings"] == []
    assert observation["source_text_indices"] == [1]


def test_required_math_index_does_not_raise_the_character_census() -> None:
    observation = inspect_local_paint(_dom(), _pixels(), [0, 1])
    assert observation["findings"] == []
    assert [region["text_index"] for region in observation["regions"]] == [1]


def test_non_math_rows_still_require_their_complete_character_census() -> None:
    dom = _dom()
    dom["text"][1]["characters"] = None  # type: ignore[index]
    with pytest.raises(ValueError, match="complete native character census"):
        inspect_local_paint(dom, _pixels(), [1])


def test_fraction_rule_needs_continuous_contrast_on_both_sides() -> None:
    from PIL import Image

    leaf = {"tag": "mjx-line", "box": [2.25, 4.625, 8.0, 1.0]}
    dom = {"math": [{}], "math_leaf_census": [[leaf]]}
    page = Image.new("L", (14, 12), 255)

    def inspect() -> dict:
        buffer = io.BytesIO()
        page.save(buffer, format="PNG")
        return inspect_local_paint(dom, buffer.getvalue(), [])

    assert inspect()["findings"][0]["code"] == "html.math.leaf-invisible"
    page.paste(0, (2, 5, 10, 6))
    result = inspect()
    assert not result["findings"] and not result["blockers"]
    assert result["regions"][0]["minimum_rule_contrast"] == 255
    page.putpixel((7, 5), 255)
    assert inspect()["findings"][0]["code"] == "html.math.leaf-invisible"
    page.putpixel((7, 5), 0)
    page.paste(0, (2, 6, 10, 7))
    assert inspect()["findings"][0]["code"] == "html.math.leaf-invisible"
    leaf["tag"] = "mjx-c"
    assert "subpixel math leaf" in inspect()["blockers"][0]
