"""Match ordered newspaper photographs, charts and ads to actual PDF drawing operations."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import yaml
from PIL import Image
from pypdf import Transformation

from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


@dataclass(frozen=True)
class Graphic:
    path: str
    sha256: str
    width: int
    height: int
    colorspace: str
    pixels: bytes
    preview: bytes


Graphics = tuple[tuple[Graphic, ...], ...]
MISSING_GRAPHIC = "newspaper PDF omitted a configured graphic"


def graphic_paths(page: object) -> tuple[str, ...]:
    """Follow the layout's rail, lead and main flow order, retaining repeats."""
    names: list[str] = []
    seen: set[int] = set()

    def visit(value: object) -> None:
        if not isinstance(value, (dict, list)):
            return
        if id(value) in seen:
            raise ValueError("newspaper source contains a recursive or aliased block")
        seen.add(id(value))
        if isinstance(value, list):
            for item in value:
                visit(item)
            return
        for key, item in value.items():
            if key in {"path", "graphic"} and item:
                if not isinstance(item, str) or not re.fullmatch(r"output/figures/[\w-]+\.png", item):
                    raise ValueError("newspaper selected an unsupported source resource")
                names.append(item)
            visit(item)

    if isinstance(page, dict) and "number" in page:
        for key in ("rail", "lead", "main"):
            visit(page.get(key))
    else:
        visit(page)
    return tuple(names)


def edition_graphics(project: str, reader: SnapshotReader) -> tuple[tuple[str, ...], ...]:
    """Read the same held page sequence for print admission and analysis lineage."""
    edition = yaml.safe_load(reader.read(f"{project}/content/edition.yaml").content)
    return tuple(
        graphic_paths(yaml.safe_load(reader.read(f"{project}/content/pages/{name}").content))
        for name in edition["pages"]
    )


def _pixels(name: str, data: bytes) -> Graphic:
    with Image.open(BytesIO(data)) as image:
        if (
            image.format != "PNG"
            or image.mode not in {"L", "RGB", "RGBA"}
            or image.width * image.height > 2_000_000
            or getattr(image, "n_frames", 1) != 1
            or set(image.info) & {"transparency", "icc_profile", "gamma", "srgb", "chromaticity", "exif"}
        ):
            raise ValueError("unsupported newspaper graphic geometry or color profile")
        if image.mode == "RGBA" and image.getchannel("A").getextrema() != (255, 255):
            raise ValueError("newspaper chart contains nonopaque pixels")
        gray = image.mode == "L"
        samples = image.tobytes() if gray else image.convert("RGB").tobytes()
        return Graphic(
            name,
            hashlib.sha256(data).hexdigest(),
            image.width,
            image.height,
            "/DeviceGray" if gray else "/DeviceRGB",
            hashlib.sha256(samples).digest(),
            image.convert("RGB").resize((16, 16), Image.Resampling.LANCZOS).tobytes(),
        )


def decode_graphics(pages: tuple[tuple[str, ...], ...], read: Callable[[str], bytes]) -> Graphics:
    """Decode distinct PNGs once for this inspection and retain every occurrence."""
    if len(pages) > 32 or sum(map(len, pages)) > 256:
        raise ValueError("newspaper graphic occurrence budget exceeded")
    images = {name: _pixels(name, read(name)) for name in dict.fromkeys(name for page in pages for name in page)}
    return tuple(tuple(images[name] for name in page) for page in pages)


def graphic_bindings(graphics: Graphics, directory: Path, root: Path) -> list[dict[str, str]]:
    """Retain the private source PNGs alongside their independently typeset edition."""
    return [
        {"path": (directory / image.path).relative_to(root).as_posix(), "sha256": image.sha256}
        for image in dict.fromkeys(image for page in graphics for image in page)
    ]


def replay_graphics(
    project: Path, directory: Path, reader: SnapshotReader, bindings: object, *, pipeline: bool
) -> Graphics:
    """Join each original source image to its actual Stage output on configured print runs."""
    base = project.relative_to(reader.root).as_posix()
    pages = edition_graphics(base, reader)

    def source(name: str) -> bytes:
        return reader.read((directory / name).relative_to(reader.root).as_posix(), max_bytes=8 * 1024 * 1024).content

    graphics = decode_graphics(pages, source)
    if bindings != graphic_bindings(graphics, directory, reader.root):
        raise ValueError("newspaper original graphic bindings differ from the selected source")
    if pipeline:
        for image in dict.fromkeys(image for page in graphics for image in page):
            actual = _pixels(image.path, reader.read(f"{base}/{image.path}", max_bytes=8 * 1024 * 1024).content)
            if (image.width, image.height, image.colorspace, image.pixels) != (
                actual.width,
                actual.height,
                actual.colorspace,
                actual.pixels,
            ):
                raise ValueError("generated newspaper pixels differ from independently rendered source")
    return graphics


def _verify_samples(stream: Any, image: Graphic) -> None:
    """Admit the writer's 8-bit gray or RGB XObjects, including opaque chart masks."""
    mask = stream.get("/SMask")
    if mask is not None:
        mask = mask.get_object()
        if (
            mask.get("/Subtype") != "/Image"
            or mask.get("/ColorSpace") != "/DeviceGray"
            or mask.get("/BitsPerComponent") != 8
            or mask.get("/Width") != image.width
            or mask.get("/Height") != image.height
            or mask.get("/Decode", [0, 1]) != [0, 1]
            or mask.get_data() != b"\xff" * (image.width * image.height)
        ):
            raise ValueError("newspaper graphic has a nonopaque soft mask")
    if (
        stream.get("/Subtype") != "/Image"
        or stream.get("/Width") != image.width
        or stream.get("/Height") != image.height
        or stream.get("/BitsPerComponent") != 8
        or stream.get("/ColorSpace") != image.colorspace
        or {"/Mask", "/Decode", "/ImageMask", "/OC"} & stream.keys()
        or hashlib.sha256(stream.get_data()).digest() != image.pixels
    ):
        raise ValueError(f"newspaper painted pixels differ from {image.path}")


def graphic_placements(page: Any, expected: tuple[Graphic, ...]) -> tuple[tuple[float, ...], ...]:
    """Inspect each actual Do, including repeated resources, after PDF stream preflight."""
    matrix = Transformation()
    stack = []
    placements: list[tuple[float, ...]] = []
    operations = page.get_contents().operations
    if sum(op == b"Do" for _, op in operations) < len(expected):
        raise ValueError(MISSING_GRAPHIC)
    for args, op in operations:
        if op == b"q":
            stack.append(matrix)
        elif op == b"Q":
            if not stack:
                raise ValueError("newspaper graphics stack underflow")
            matrix = stack.pop()
        elif op == b"cm":
            a, b, c, d, e, f = map(float, args)
            matrix = Transformation((a, b, c, d, e, f)).transform(matrix)
        elif op in {b"INLINE IMAGE", b"gs", b"W", b"W*", b"BDC"}:
            raise ValueError("unsupported newspaper clipping or image state")
        elif op == b"Do":
            if len(placements) >= len(expected):
                raise ValueError("newspaper PDF drew an unexpected graphic")
            image = expected[len(placements)]
            w, b, c, h, x, y = matrix.ctm
            if not (
                b == c == 0
                and w >= 1
                and h >= 1
                and 0 <= x <= float(page.mediabox.width) - w
                and 0 <= y <= float(page.mediabox.height) - h
            ):
                raise ValueError("newspaper graphic was clipped or transformed outside the page")
            _verify_samples(page["/Resources"]["/XObject"][args[0]], image)
            placements.append(matrix.ctm)
    if stack:
        raise ValueError("unbalanced newspaper graphics stack")
    return tuple(placements)


def require_visible_graphics(
    page: Image.Image, height: float, images: tuple[Graphic, ...], placements: tuple[tuple[float, ...], ...]
) -> None:
    """Detect overpainting even when both PDFs contain the right image objects.

    Check the low-frequency appearance on the existing 150 dpi page. Thin
    strokes on small ads shift by a pixel during downsampling. Exact decoded
    image samples, matrices and complete page parity are separate obligations.
    """
    for image, (width, _, _, depth, x, y) in zip(images, placements, strict=True):
        bounds = (x, height - y - depth, x + width, height - y)
        # Poppler paints the intersecting device pixels, including the far edge.
        left, top, right, bottom = (math.floor(edge * 150 / 72) for edge in bounds)
        if left < 0 or top < 0 or right >= page.width or bottom >= page.height:
            raise ValueError("newspaper graphic exceeds the actual raster")
        crop = page.crop((left, top, right + 1, bottom + 1))
        visible = crop.convert("RGB").resize((16, 16), Image.Resampling.LANCZOS).tobytes()
        errors = [abs(a - b) for a, b in zip(visible, image.preview, strict=True)]
        changed = sum(max(errors[i : i + 3]) > 32 for i in range(0, len(errors), 3))
        if sum(errors) > 8 * len(errors) or changed > 0.05 * 16 * 16:
            raise ValueError(f"newspaper page obscures the selected graphic {image.path}")
