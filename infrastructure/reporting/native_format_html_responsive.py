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


def reference_page(
    page: bytes,
    admitted: AdmittedHTMLSource,
    artifact: ArtifactSnapshot,
    reader: SnapshotReader,
    dom: dict[str, Any],
    *,
    deadline: float,
) -> tuple[bytes, dict[int, dict[str, Any]]]:
    """Use the same native renderer as the other Source-only reference objects."""
    profile = admitted.fidelity["characters"].get("source_style_profile")
    if not profile:
        return page, {}
    color = profile["authored_rules"]["body"].get("background-color", "")
    if not re.fullmatch("#[0-9a-fA-F]{6}", color):
        return page, {}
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
        figure = reference_image(source, native, index, actual, color, dom["width"], web_comparison=web_comparison)
        if figure is None:
            continue
        tag, placements[index] = figure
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
) -> tuple[bytes, dict[str, Any]] | None:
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
    if width > 800:
        # Pandoc colors the root canvas independently of the 800px body.
        # Wide links can cross its boundaries. Snap to the same device pixels
        # as the image crop so even transparent letterboxes are checked.
        left = (viewport - 800) // 2 - math.floor(x + 0.5)
        background = (
            f"linear-gradient(to right,#fdfdfd {left}px,{color} {left}px,{color} {left + 800}px,#fdfdfd {left + 800}px)"
        )
    data = base64.b64encode(actual.content).decode("ascii")
    # Paint the page surface behind the image as its own element. A CSS
    # gradient on the <img> itself can force a composited raster path whose
    # image filtering differs by a few subpixel levels from the real page.
    backdrop = (
        f'<div style="position:absolute;left:{x}px;top:{y}px;width:{width}px;'
        f"height:{native['box'][3]}px;background:{background};"
        f'border:none;padding:0;margin:0"></div>'
    )
    tag = (
        backdrop + f'<img data-native-figure="{index}" alt="" src="data:{mime};base64,{data}" '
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
    }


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
