"""Repaint admitted responsive raster figures in the independent glyph browser.

Only geometry comes from native layout. The separate page receives the original
asset bytes and the Source stylesheet's opaque body color. Never use screenshot
pixels to fit a resize filter. Unmodeled images retain their existing obligations.
"""

from __future__ import annotations

import base64
import hashlib
import math
import os
import re
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from infrastructure.reporting.native_format_html_admitted_source import AdmittedHTMLSource
from infrastructure.reporting.native_format_html_image_layout import MAX_RASTER_PIXELS, responsive_layout
from infrastructure.reporting.native_format_html_image_order import ordered_source_images
from infrastructure.reporting.native_format_html_source_metadata import remaining_seconds
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


def require_same_source_pixels(
    actual: ArtifactSnapshot | bytes, admitted: ArtifactSnapshot | bytes, *, relative: str
) -> None:
    """Allow lossless re-encoding while requiring identical decoded source pixels."""
    from PIL import Image

    current_bytes = actual if isinstance(actual, bytes) else actual.content
    original_bytes = admitted if isinstance(admitted, bytes) else admitted.content
    try:
        with Image.open(BytesIO(current_bytes)) as current, Image.open(BytesIO(original_bytes)) as original:
            if (
                current.size != original.size
                or current.width * current.height > MAX_RASTER_PIXELS
                or original.width * original.height > MAX_RASTER_PIXELS
                or current.convert("RGBA").tobytes() != original.convert("RGBA").tobytes()
            ):
                raise ValueError("Responsive figure differs from the admitted source pixels: " + relative)
    except (OSError, SyntaxError) as error:
        raise ValueError("Responsive figure is not a bounded decodable source raster: " + relative) from error


def _source_image_paint_bounds(stylesheet: str) -> str:
    """Keep the Source image rule's visual-overflow declarations.

    Chrome's composited paint bounds include a scaled image's outline and
    shadow.  The reference image layer must retain those declarations so the
    layer's local coordinate origin matches the Source document's figure link.
    """
    css = re.sub(r"/\*.*?\*/", "", stylesheet or "", flags=re.S)
    match = re.search(r"(?:^|\})\s*img\s*\{([^{}]*)\}", css)
    if match is None:
        return ""
    declarations = []
    for declaration in match.group(1).split(";"):
        if ":" not in declaration:
            continue
        key, value = (part.strip() for part in declaration.split(":", 1))
        if key in {"border", "box-shadow", "outline", "outline-offset"} and value:
            declarations.append(f"{key}:{value}")
    return ";".join(declarations) + (";" if declarations else "")


def _layered_image(
    native: dict[str, Any],
    viewport: int,
    dom: dict[str, Any],
    candidate_pixels: bytes | None,
) -> bool:
    from infrastructure.reporting.native_format_html_text_paint import candidate_layer_composited

    parent_box = native["layout"].get("parent_box")
    return bool(
        native["layout"].get("parent_link")
        and viewport >= 1000
        and isinstance(parent_box, list)
        and len(parent_box) == 4
        and all(type(value) in (int, float) and math.isfinite(value) for value in parent_box)
        and (
            candidate_pixels is None
            or dom is None
            or candidate_layer_composited(dom, candidate_pixels, parent_box) is not False
        )
    )


def reference_page(
    page: bytes,
    admitted: AdmittedHTMLSource,
    artifact: ArtifactSnapshot,
    reader: SnapshotReader,
    dom: dict[str, Any],
    *,
    deadline: float,
    candidate_pixels: bytes | None = None,
) -> tuple[bytes, dict[int, dict[str, Any]]]:
    """Use the same native renderer as the other Source-only reference objects."""
    profile = admitted.fidelity["characters"].get("source_style_profile")
    if not profile:
        return page, {}
    color = profile["authored_rules"]["body"].get("background-color", "")
    if not re.fullmatch("#[0-9a-fA-F]{6}", color):
        return page, {}
    image_paint_css = _source_image_paint_bounds(str(profile.get("stylesheet_text", "")))
    alternatives = admitted.fidelity["image_alt"]
    findings: list[dict[str, Any]] = []
    ordered = ordered_source_images(alternatives["images"], dom["images"], findings)
    if findings:
        # The alt and resampling inspectors report the offending ordinals.
        # A changed census cannot nominate any source calibration.
        return page, {}
    web_comparison = admitted.fidelity.get("alt_comparison_ast_sha256") == alternatives["original_ast_sha256"]
    placements: dict[int, dict[str, Any]] = {}
    tags = []
    size = len(page)
    flow_cursor = 0.0
    for index, (source, native) in enumerate(ordered):
        remaining_seconds(deadline)
        if native is None:
            raise ValueError("Responsive source image has no matching native ordinal")
        target = source["native_target"]
        parsed = urlsplit(target or "")
        if (
            not parsed.path
            or parsed.scheme
            or parsed.netloc
            or parsed.path.startswith("/")
            or parsed.query
            or parsed.fragment
        ):
            continue
        x, y, width, height = native["box"]
        if (
            not all(type(v) in (int, float) and math.isfinite(v) for v in (x, y, width, height))
            or min(width, height) < 1
            or min(x, y) < 0
            or x + width > dom["width"]
            or y + height > max(900, dom["height"])
            or native["presentation"].get("image_rendering") != "auto"
        ):
            continue
        path = Path(os.path.normpath(str(artifact.path.parent / unquote(parsed.path))))
        relative = path.relative_to(reader.root).as_posix()
        actual = reader.read(relative)
        require_same_source_pixels(actual.content, admitted.reference.read(relative), relative=relative)
        layered = _layered_image(native, dom["width"], dom, candidate_pixels)
        parent_box = native["layout"].get("parent_box")
        flow = (
            not layered
            and isinstance(parent_box, list)
            and len(parent_box) == 4
            and all(type(value) in (int, float) and math.isfinite(value) for value in parent_box)
            and parent_box[1] + 1 / 64 >= flow_cursor
        )
        figure = reference_image(
            source,
            native,
            index,
            actual,
            color,
            dom["width"],
            web_comparison=web_comparison,
            image_paint_css=image_paint_css,
            dom=dom,
            candidate_pixels=candidate_pixels,
            flow_cursor=flow_cursor if flow else None,
        )
        if figure is None:
            continue
        tag, placements[index], used_flow = figure
        if used_flow and isinstance(parent_box, list):
            flow_cursor = parent_box[1] + parent_box[3]
        size += len(tag)
        if size > 64 * 1024 * 1024:
            raise ValueError("Independent HTML reference exceeds the finite page budget")
        tags.append(tag)
    if not tags:
        return page, {}
    end = b"</body></html>"
    if not page.endswith(end):
        raise ValueError("Responsive reference requires the complete Source scene")
    return page[: -len(end)] + b"".join(tags) + end, placements


def reference_image(
    source: dict[str, Any],
    native: dict[str, Any],
    index: int,
    actual: ArtifactSnapshot,
    color: str,
    viewport: int,
    *,
    web_comparison: bool,
    image_paint_css: str = "",
    dom: dict[str, Any] | None = None,
    candidate_pixels: bytes | None = None,
    flow_cursor: float | None = None,
) -> tuple[bytes, dict[str, Any], bool] | None:
    """Build a single source-only repaint after checking natural and declared bounds."""
    from PIL import Image

    with Image.open(BytesIO(actual.content)) as original:
        if (
            original.format not in ("PNG", "JPEG", "WEBP")
            or getattr(original, "n_frames", 1) != 1
            or original.width * original.height > MAX_RASTER_PIXELS
            or original.size != (native["width"], native["height"])
        ):
            return None
        mime = Image.MIME[original.format]
        alpha = original.getchannel("A").getextrema() if "A" in original.getbands() else None
        opaque = alpha is None or alpha[0] == 255
    layout = responsive_layout(source, native, viewport, web_comparison=web_comparison)
    if layout is None:
        return None
    x, y, width, _ = native["box"]
    # Derive height from the original bytes. Repaint the complete element,
    # including both letterbox margins for a tall contained diagram.
    containment = "max-height:4.2in;object-fit:contain;object-position:50% 50%;" if layout["contained"] else ""
    limit = layout["auto_limit"]
    sizing = f"width:auto;max-width:{limit}px;" if limit is not None else f"width:{width}px;"
    background = color
    data = base64.b64encode(actual.content).decode("ascii")
    # An opaque raster needs no surface beneath it. For transparent pixels
    # reproduce Pandoc's root canvas and centered 800px body as plain solid
    # divs; a CSS gradient behind/inside the image switches Chrome's image
    # resampling path and changes antialiasing by a few subpixel levels.
    backdrops: list[str] = []
    # ``object-fit: contain`` letterboxes the replaced content inside the
    # element box even for an opaque source raster, exposing the root/body
    # backgrounds in the unused margins. Reproduce them whenever either the
    # source has transparency or containment creates such margins.
    if not opaque or layout["contained"]:
        body_left = max(0.0, (viewport - 800) / 2)
        body_right = min(float(viewport), body_left + 800)
        right_edge = x + width
        for start, end, fill in (
            (x, min(body_left, right_edge), "#fdfdfd"),
            (max(x, body_left), min(body_right, right_edge), color),
            (max(x, body_right), right_edge, "#fdfdfd"),
        ):
            if end <= start:
                continue
            backdrops.append(
                f'<div style="position:absolute;left:{start}px;top:{y}px;width:{end - start}px;'
                f"height:{native['box'][3]}px;background:{fill};"
                f'border:none;padding:0;margin:0"></div>'
            )
            if width <= 800:
                background = fill
            elif fill != "#fdfdfd":
                background = fill
    image_source = f"data:{mime};base64,{data}"
    parent_box = native["layout"].get("parent_box")
    layered = _layered_image(
        native,
        viewport,
        dom if isinstance(dom, dict) else {},
        candidate_pixels if isinstance(dom, dict) else None,
    )
    used_flow = False
    if layered:
        # A transformed figure link makes a composited paint layer.  Chrome
        # snaps and resamples a child image in that layer's local coordinates
        # (including its outline/shadow visual overflow).  Reproduce that
        # bounded layer origin and child offset so the independent Source
        # screenshot lands on the same device-pixel sampling phase.
        parent_x, parent_y, parent_width, parent_height = parent_box
        local_x, local_y = x - parent_x, y - parent_y
        image_height = native["box"][3]
        image_style = (
            f"display:block;width:{width}px;height:{image_height}px;{containment}"
            f"background:transparent;border:none;padding:0;margin:{local_y}px 0 0 {local_x}px;"
            f"{image_paint_css}"
        )
        tag = (
            "".join(backdrops) + f'<div style="position:absolute;left:{parent_x}px;top:{parent_y}px;'
            f'width:{parent_width}px;height:{parent_height}px;transform:translateZ(0);overflow:visible">'
            f'<img data-native-figure="{index}" alt="" src="{image_source}" style="{image_style}"/>'
            f"</div>"
        ).encode("ascii")
    elif (
        flow_cursor is not None
        and not backdrops
        and isinstance(parent_box, list)
        and len(parent_box) == 4
        and all(type(value) in (int, float) and math.isfinite(value) for value in parent_box)
    ):
        # Inline/flow images in the Source document live in normal layout
        # context rather than an absolutely positioned paint layer.  Linux
        # Chrome resamples the same scaled image differently across those
        # paint contexts; place the reference image in a normal-flow block at
        # the source parent's exact coordinates.
        parent_x, parent_y, parent_width, parent_height = parent_box
        spacer = parent_y - flow_cursor
        if spacer < -1 / 64:
            raise ValueError("Responsive reference flow moved backwards")
        local_x, local_y = x - parent_x, y - parent_y
        used_flow = True
        tag = (
            "".join(backdrops)
            + f'<div style="height:{spacer}px;width:1px;margin:0;padding:0;border:0"></div>'
            + f'<div style="width:{parent_width}px;height:{parent_height}px;margin:0 0 0 {parent_x}px;'
            f'padding:0;border:0;overflow:visible">'
            f'<img data-native-figure="{index}" alt="" src="{image_source}" '
            f'style="display:block;width:{width}px;height:auto;{containment}background:transparent;'
            f'border:0;padding:0;margin:{local_y}px 0 0 {local_x}px;{image_paint_css}"/>'
            f"</div>"
        ).encode("ascii")
    else:
        tag = (
            "".join(backdrops) + f'<img data-native-figure="{index}" alt="" src="{image_source}" '
            f'style="position:absolute;left:{x}px;top:{y}px;{sizing}height:auto;{containment}'
            f'background:transparent;border:none;padding:0;margin:0"/>'
        ).encode("ascii")
    return tag, {
        "source_id": source["source_id"],
        "image_index": index,
        "source": {"path": actual.relative, "sha256": actual.sha256},
        "box": native["box"],
        "natural": [native["width"], native["height"]],
        "background": background,
        "layout": layout,
    }, used_flow


def compare_paint(
    placements: dict[int, dict[str, Any]],
    dom: dict[str, Any],
    reference: bytes,
    candidate: bytes,
    *,
    deadline: float,
) -> dict[int, dict[str, Any]]:
    """Check every original CSS image pixel without diluting local changes."""
    from PIL import Image, ImageChops

    observed = dom.get("responsive_images", [])
    if not placements and not observed:
        return {}
    if [row["index"] for row in observed] != list(placements):
        raise ValueError("Independent image census changed or reordered")
    results = {}
    with Image.open(BytesIO(reference)) as source, Image.open(BytesIO(candidate)) as page:
        if page.size != source.size:
            raise ValueError("Responsive reference and candidate viewport differ")
        for row in observed:
            remaining_seconds(deadline)
            index = row["index"]
            expected = placements[index]
            if (
                row["natural"] != expected["natural"]
                or not row["complete"]
                or any(
                    abs(original - current) > 1 / 64
                    for original, current in zip(expected["box"], row["box"], strict=True)
                )
            ):
                raise ValueError("Independent Source image did not decode at the declared placement")
            x, y, width, height = expected["box"]
            roi = tuple(math.floor(v + 0.5) for v in (x, y, x + width, y + height))
            if (
                roi[0] < 0
                or roi[1] < 0
                or roi[2] > page.width
                or roi[3] > page.height
                or min(roi[2] - roi[0], roi[3] - roi[1]) < 1
            ):
                raise ValueError("Responsive comparison would omit original pixels")
            original_crop = source.crop(roi).convert("RGB")
            actual_crop = page.crop(roi).convert("RGB")
            red, green, blue = ImageChops.difference(original_crop, actual_crop).split()
            changed = sum(ImageChops.lighter(red, ImageChops.lighter(green, blue)).histogram()[3:])
            results[index] = {
                **expected,
                "kernel": {
                    "method": "source-browser-responsive-v1",
                    "reference_sha256": hashlib.sha256(original_crop.tobytes()).hexdigest(),
                    "observed_sha256": hashlib.sha256(actual_crop.tobytes()).hexdigest(),
                    "box_px": list(roi),
                    "pixels": original_crop.width * original_crop.height,
                    "pixels_over_error_2": changed,
                    "findings": [{"code": "html.figure.localized-paint", "source_id": expected["source_id"]}]
                    if changed
                    else [],
                    "blockers": [],
                },
            }
    return results
