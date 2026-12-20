"""Independent finite original SVG primitive/stroke/marker enclosures.

Only original SVG geometry and its genuine Source-only computed styles are
consumed. No target/native candidate pixels select a font, geometry or margin.
Held shaped labels can extend the geometry. Unsupported effects, whole-document
positions and native operating-system loader custody remain separate checks.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_mermaid_svg_geometry import SvgGeometry, numbers, point
from infrastructure.reporting.native_mermaid_source_path_ink import source_path_ink
from infrastructure.reporting.native_mermaid_source_effect_ink import source_effect_containment
from infrastructure.reporting.native_mermaid_source_marker_ink import source_marker_ink
from infrastructure.reporting.native_mermaid_svg_paint import preflight_original_mermaid_svg

SCHEMA = "template-native-independent-original-svg-ink-enclosures-v2"
PRIMITIVES = {"rect", "circle", "ellipse", "polygon", "polyline", "line", "path"}
REMAINING = (
    "genuine Source-only browser/process/style provenance and complete native loaded-provider custody",
    "independent font-body glyph selection/shaping/outlines and exact complete glyph ink",
    "unsupported SVG effects/stroke profiles and any enclosure intersecting original declared clipping",
    "genuine whole-document source occurrence/native page positions and complete native ink visibility",
)


def _number(value: object) -> float:
    if not isinstance(value, str) or not re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?:px)?", value):
        raise ValueError("original Source SVG computed geometric scalar requires independent interpretation")
    result = float(value.removesuffix("px"))
    if not math.isfinite(result) or abs(result) > 1_000_000:
        raise ValueError("original Source SVG computed geometric scalar exceeds finite bounds")
    return result


def _box(svg: SvgGeometry, element: Any, matrix: tuple[float, ...] | None = None) -> list[float] | None:
    local = svg.local(element)
    matrix = svg.world(element) if matrix is None else matrix
    if local == "path":
        path = element.get("d", "")
        return source_path_ink(path, matrix).bounds()
    if local in {"polygon", "polyline"}:
        coords = numbers(element.get("points", ""))
        if len(coords) < 4 or len(coords) % 2:
            raise ValueError("original Source SVG point primitive differs")
        points = list(zip(coords[::2], coords[1::2], strict=True))
    elif local == "line":
        points = [
            (float(element.get("x1", "0")), float(element.get("y1", "0"))),
            (float(element.get("x2", "0")), float(element.get("y2", "0"))),
        ]
    else:
        shape = svg.shape(element)
        if shape is None:
            return None
        if matrix == svg.world(element):
            return list(shape["box"])
        if local == "rect":
            x, y = _number(element.get("x", "0")), _number(element.get("y", "0"))
            w, h = _number(element.get("width", "0")), _number(element.get("height", "0"))
            points = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        elif local in {"circle", "ellipse"}:
            x, y = _number(element.get("cx", "0")), _number(element.get("cy", "0"))
            rx = _number(element.get("r", "0")) if local == "circle" else _number(element.get("rx", "0"))
            ry = rx if local == "circle" else _number(element.get("ry", "0"))
            a, b, c, d, _, _ = matrix
            centre = point(matrix, (x, y))
            dx, dy = math.hypot(a * rx, c * ry), math.hypot(b * rx, d * ry)
            return [centre[0] - dx, centre[1] - dy, centre[0] + dx, centre[1] + dy]
        else:
            raise ValueError("original Source marker primitive needs independent affine interpretation")
    projected = [point(matrix, item) for item in points]
    values = [coordinate for item in projected for coordinate in item]
    if any(not math.isfinite(value) or abs(value) > 1_000_000 for value in values):
        raise ValueError("original Source SVG point primitive exceeds finite coordinates")
    return [
        min(item[0] for item in projected),
        min(item[1] for item in projected),
        max(item[0] for item in projected),
        max(item[1] for item in projected),
    ]


def _enclosure(
    svg: SvgGeometry,
    element: Any,
    style: dict[str, Any],
    matrix: tuple[float, ...] | None = None,
) -> list[float] | None:
    box = _box(svg, element, matrix)
    if box is None:
        return None
    if style.get("vectorEffect") not in {"none", ""}:
        raise ValueError("original Source SVG non-scaling stroke requires independent interpretation")
    if style.get("stroke", "none") == "none" or _number(style["strokeOpacity"]) == 0:
        return box if style.get("fill", "none") != "none" and _number(style["fillOpacity"]) > 0 else None
    width = _number(style["strokeWidth"])
    if width < 0 or width > 1000 or style.get("strokeLinecap") not in {"butt", "round", "square"}:
        raise ValueError("original Source SVG stroke width/cap requires independent interpretation")
    join = style.get("strokeLinejoin")
    if join not in {"miter", "round", "bevel"}:
        raise ValueError("original Source SVG stroke join requires independent interpretation")
    miter = _number(style["strokeMiterlimit"]) if join == "miter" else 1.0
    if not 1 <= miter <= 1000:
        raise ValueError("original Source SVG miter expansion is outside finite profile")
    # Conservative containment is sufficient only when the entire envelope is
    # inside every admitted clip. It never approves intersections or guesses a
    # smaller actual stroke from raster pixels. Curve geometry uses exact pen
    # extrema; affine expansion uses a finite matrix norm upper bound.
    a, b, c, d, _, _ = svg.world(element) if matrix is None else matrix
    scale_bound = math.sqrt(a * a + b * b + c * c + d * d)
    radius = width * max(miter, math.sqrt(2) if style["strokeLinecap"] == "square" else 1) * scale_bound / 2
    return [box[0] - radius, box[1] - radius, box[2] + radius, box[3] + radius]


def inspect_original_svg_ink_enclosures(
    svg_bytes: bytes, dom: dict[str, Any], *, paint: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Recompute finite Source envelopes, optionally including independently shaped labels."""
    preflight_original_mermaid_svg(svg_bytes)
    svg = SvgGeometry(svg_bytes)
    elements = svg.elements[1:]
    rows = dom.get("rows")
    if not isinstance(rows, list) or len(rows) != len(elements) or len(rows) > 20_000:
        raise ValueError("actual original Source computed-style/XML element census differs")
    styles = {}
    for index, (element, row) in enumerate(zip(elements, rows, strict=True)):
        if row.get("index") != index or row.get("tag") != svg.local(element) or row.get("id") != element.get("id", ""):
            raise ValueError("actual original Source computed-style row identity differs from original XML")
        attrs = row.get("attributes")
        if not isinstance(attrs, dict) or any(
            attrs.get(key) != value for key, value in element.attrib.items() if "}" not in key
        ):
            raise ValueError("actual original Source computed-style row altered source XML attributes")
        style = row.get("style")
        if not isinstance(style, dict):
            raise ValueError("actual original Source computed styles are absent")
        styles[element] = {**style, "_actual_visible": row.get("visible")}
    x, y, width, height = svg.viewbox
    viewport = [x, y, x + width, y + height]
    primitive_rows = []
    effects = []
    markers = []
    glyphs = []
    blockers: list[dict[str, Any]] = []
    root_style = dom.get("root_style")
    root_attributes = dom.get("root_attributes")
    if (
        not isinstance(root_style, dict)
        or not isinstance(root_attributes, dict)
        or {key: value for key, value in root_attributes.items() if key not in {"xmlns", "xmlns:xlink"}}
        != dict(svg.root.attrib)
    ):
        raise ValueError("actual original Source root computed-style/XML attributes differ")
    styles[svg.root] = root_style
    if re.search(rb"(?:[;{]\s*|style=[\"']\s*)transform\s*:", svg_bytes, re.I):
        blockers.append(
            {"reason": "Source CSS transform override requires its independently resolved transform-box/origin profile"}
        )
    for effect in ("clipPath", "mask", "filter"):
        if root_style.get(effect) not in {"none", ""}:
            effects.append({"index": "root", "property": effect, "value": root_style.get(effect)})
    for index, element in enumerate(elements):
        local = svg.local(element)
        style = styles[element]
        if local in {"text", "tspan", "foreignObject"}:
            glyphs.append({"index": index, "tag": local, "id": element.get("id", "")})
        for effect in ("clipPath", "mask", "filter"):
            if style.get(effect) not in {"none", ""}:
                effects.append({"index": index, "property": effect, "value": style.get(effect)})
        if local not in PRIMITIVES:
            continue
        ancestor = element
        definition = False
        while ancestor is not None:
            if svg.local(ancestor) in {"defs", "marker", "clipPath", "mask", "filter"}:
                definition = True
                break
            ancestor = svg.parents.get(ancestor)
        if definition:
            continue
        try:
            envelope = _enclosure(svg, element, style)
        except ValueError as error:
            blockers.append({"index": index, "reason": str(error)})
            continue
        if envelope is None:
            continue
        try:
            source_effect_containment(svg, element, styles, envelope)
        except ValueError as error:
            blockers.append({"index": index, "reason": str(error)})
        contained = all(
            (
                envelope[0] >= viewport[0],
                envelope[1] >= viewport[1],
                envelope[2] <= viewport[2],
                envelope[3] <= viewport[3],
            )
        )
        primitive_rows.append(
            {
                "index": index,
                "tag": local,
                "id": element.get("id", ""),
                "source_ink_enclosure": envelope,
                "inside_original_viewbox": contained,
            }
        )
        if not contained:
            blockers.append(
                {"index": index, "reason": "independent primitive/stroke envelope intersects original root clipping"}
            )
        try:
            placed = source_marker_ink(
                svg,
                element,
                style,
                styles,
                lambda child, child_style, matrix: _enclosure(svg, child, child_style, matrix),
            )
            for marker in placed:
                marker["index"] = index
                for ink in marker["source_ink"]:
                    box = ink["source_ink_enclosure"]
                    try:
                        source_effect_containment(svg, element, styles, box)
                    except ValueError as error:
                        blockers.append({"index": index, "reason": str(error)})
                    if not (
                        box[0] >= viewport[0]
                        and box[1] >= viewport[1]
                        and box[2] <= viewport[2]
                        and box[3] <= viewport[3]
                    ):
                        blockers.append(
                            {"index": index, "reason": "complete Source marker ink intersects original root clipping"}
                        )
            markers.extend(placed)
        except ValueError as error:
            blockers.append({"index": index, "reason": str(error)})
    labels: list[dict[str, Any]] = []
    if paint is not None:
        from infrastructure.reporting.native_mermaid_glyph_enclosures import glyph_enclosures

        try:
            labels = glyph_enclosures(svg, styles, paint)
        except ValueError as error:
            blockers.append({"reason": str(error)})
    elif glyphs:
        blockers.append({"reason": "complete Source glyph outlines/shaping require genuine admitted font-body metrics"})
    result = {
        "schema_version": SCHEMA,
        "svg_sha256": hashlib.sha256(svg_bytes).hexdigest(),
        "status": "blocked" if blockers else "finite-primitive-enclosures-observed",
        "full_source_ink_approval": False,
        "finite_primitive_marker_geometry_complete": not blockers,
        "source_viewbox": viewport,
        "primitives": primitive_rows,
        "glyph_owners": glyphs,
        "effects": effects,
        "markers": markers,
        "blockers": blockers,
        "remaining_admission": list(REMAINING),
    }
    if paint is not None:
        result["label_enclosures"] = labels
    return {**result, "content_digest": canonical_digest(result)}


def source_ink_observation(svg: bytes, paint: dict[str, Any]) -> dict[str, Any]:
    """Bind all geometry to the independently painted Source, separate from native placement."""
    # The SDK measures the clip, then resizes the viewport before taking the
    # screenshot. The post-resize geometry is the one that generated ink.
    observation = inspect_original_svg_ink_enclosures(svg, paint["painted_dom"], paint=paint)
    return {
        "schema_version": "template-native-original-source-mermaid-ink-v1",
        "svg_sha256": observation["svg_sha256"],
        "enclosures_sha256": observation["content_digest"],
        "primitive_count": len(observation["primitives"]),
        "marker_count": len(observation["markers"]),
        "label_count": len(observation["label_enclosures"]),
        "blockers": observation["blockers"],
    }
