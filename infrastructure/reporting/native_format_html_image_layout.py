"""Declared Pandoc sizing and the published web stylesheet's figure geometry."""

from __future__ import annotations

import math
import re
from typing import Any

from infrastructure.reporting.native_format_html_image_alt import (
    MERMAID_ATTRIBUTES,
    MERMAID_STYLE,
    image_sizing_attributes,
)

# One original RGBA frame up to 64 MB, compared in strips of at most 4 MB each.
MAX_RASTER_PIXELS = 16_000_000
STRIP_PIXELS = 1_000_000
_CSS_UNIT = 1 / 64
_MAX_HEIGHT = 4.2 * 96


def natural_aspect(
    width: float, height: float, natural_width: int, natural_height: int, *, auto_limit: int | None
) -> bool:
    """Check the natural ratio, including Blink's constrained auto-size round trip."""
    if auto_limit is None:
        return abs(width * natural_height / natural_width - height) <= _CSS_UNIT
    nominal = min(auto_limit, natural_width)
    projected_height = nominal * natural_height / natural_width
    if width == nominal:
        return abs(projected_height - height) <= _CSS_UNIT
    # A max-width constraint can size the height first and derive the final
    # width from that height. Each conversion truncates to a CSS layout unit.
    snapped_height = math.floor(projected_height / _CSS_UNIT) * _CSS_UNIT
    snapped_width = math.floor(snapped_height * natural_width / natural_height / _CSS_UNIT) * _CSS_UNIT
    return (width, height) == (snapped_width, snapped_height)


def _declaration(source: dict[str, Any]) -> tuple[int | None, str | None] | None:
    styles = image_sizing_attributes(source)
    if not styles:
        return None, None
    if source.get("mermaid_caption") and styles == MERMAID_ATTRIBUTES:
        return 82, MERMAID_STYLE + ";width:82.0%"
    if styles == [["height", "210mm"], ["style", "height: auto !important;"]]:
        return None, "height: auto !important;;height:210mm"
    if len(styles) == 1 and styles[0][0] == "width" and re.fullmatch(r"(?:[1-9][0-9]?|100)%", styles[0][1]):
        percent = int(styles[0][1][:-1])
        return percent, f"width:{percent}.0%"
    if (
        len(styles) == 1
        and styles[0][0] == "width"
        and re.fullmatch(r"(?:0\.[0-9]+|1(?:\.0+)?)\\(?:textwidth|linewidth|columnwidth)", styles[0][1])
    ):
        # Pandoc's HTML5 writer drops LaTeX relative-width attributes instead
        # of emitting a style or dimension attribute. The admitted browser
        # then applies the published auto/max-width figure rules.
        return None, None
    return None


def responsive_layout(
    source: dict[str, Any], native: dict[str, Any], viewport: int, *, web_comparison: bool
) -> dict[str, Any] | None:
    """Validate both the preserved declaration and its effective browser placement."""
    declaration = _declaration(source)
    if declaration is None:
        return None
    percent, style = declaration
    contained = bool(source.get("mermaid_caption"))
    if contained and not web_comparison:
        return None
    layout = native["layout"]
    x, y, width, height = native["box"]
    natural_width, natural_height = native["width"], native["height"]
    left, top, available, depth = layout["parent_box"]
    if (
        not all(type(v) in (int, float) and math.isfinite(v) for v in (left, top, available, depth))
        or min(available, depth, natural_width, natural_height) < 1
        or layout["style"] != style
        or layout["dimension_attributes"]
        or layout["max_height_attribute"] != ("4.2in" if contained else None)
        or layout["max_height"] != ("403.2px" if contained else "none")
        or layout["object_position"] != "50% 50%"
        or native["presentation"]["object_fit"] != ("contain" if contained else "fill")
        or layout["parent_link"] != layout["figure"]
        or (contained and not layout["figure"])
        or top > y + _CSS_UNIT
        or y + height > top + depth + _CSS_UNIT
    ):
        return None
    # ide_style.css expands full-resolution links on desktop and all Figure
    # images at mobile widths. A decorative reuse in a paragraph stays sized.
    if layout["parent_link"] and viewport >= 1000:
        column = min(1080, viewport - 3 * 16)
    else:
        column = min(800, viewport) - (32 if viewport <= 600 else 40)
    if (
        abs(available - column) > _CSS_UNIT
        or abs(left - (viewport - column) / 2) > _CSS_UNIT
        or abs(x - (left + (available - width) / 2)) > _CSS_UNIT
    ):
        return None
    effective_percent = 100 if viewport <= 600 and layout["figure"] else percent
    auto_limit = column if effective_percent is None else None
    if effective_percent is not None and abs(width - column * effective_percent / 100) > _CSS_UNIT:
        return None
    content = [x, y, width, height]
    if contained:
        if abs(height - min(_MAX_HEIGHT, width * natural_height / natural_width)) > _CSS_UNIT:
            return None
        scale = min(width / natural_width, height / natural_height)
        w, h = natural_width * scale, natural_height * scale
        content = [x + (width - w) / 2, y + (height - h) / 2, w, h]
    elif not natural_aspect(width, height, natural_width, natural_height, auto_limit=auto_limit):
        return None
    return {"declared_percent": percent, "auto_limit": auto_limit, "contained": contained, "content_box": content}
