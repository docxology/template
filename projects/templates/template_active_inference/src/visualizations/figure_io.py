"""Shared matplotlib figure save helpers."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

# Reading and checking existing PNGs requires only Pillow.
from PIL import Image

_IMAGE_METRICS_CACHE: dict[tuple[Path, str], dict[str, object]] = {}


def _normalize_rgb_extrema(raw: Any) -> tuple[tuple[int, int], ...]:
    if not raw:
        return ()
    if isinstance(raw[0], tuple):
        return tuple((int(low), int(high)) for low, high in raw)
    low, high = raw
    return ((int(low), int(high)),)


def image_render_metrics(path: Path) -> dict[str, object]:
    """Return deterministic live PNG metrics used by render validators."""
    try:
        payload = path.read_bytes()
    except (FileNotFoundError, IsADirectoryError):
        return {
            "exists": False,
            "width_px": 0,
            "height_px": 0,
            "mode": "",
            "size_bytes": 0,
            "aspect_ratio": 0.0,
            "nonblank": False,
        }
    key = (path.resolve(), hashlib.sha256(payload).hexdigest())
    cached = _IMAGE_METRICS_CACHE.get(key)
    if cached is not None:
        return dict(cached)
    for stale_key in tuple(_IMAGE_METRICS_CACHE):
        if stale_key[0] == key[0]:
            del _IMAGE_METRICS_CACHE[stale_key]
    channels: tuple[tuple[int, int], ...] = ()
    try:
        with Image.open(BytesIO(payload)) as image:
            width, height = image.size
            mode = image.mode
            channels = _normalize_rgb_extrema(image.convert("RGB").getextrema())
    except (OSError, ValueError, EOFError, SyntaxError):
        width, height, mode = 0, 0, ""
    aspect_ratio = float(width / height) if height else 0.0
    nonblank = any(low != high for low, high in channels)
    metrics = {
        "exists": True,
        "width_px": int(width),
        "height_px": int(height),
        "mode": mode,
        "size_bytes": len(payload),
        "aspect_ratio": aspect_ratio,
        "nonblank": nonblank,
    }
    _IMAGE_METRICS_CACHE[key] = dict(metrics)
    return metrics


def save_figure_png(
    fig,
    path: Path,
    *,
    dpi: int,
    facecolor: str = "white",
    transparent: bool = False,
    bbox_inches: str = "tight",
    normalize_rgb: bool = True,
) -> Path:
    """Save a figure to PNG and optionally normalize to RGB for PDF pipelines."""
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    raw_path = path
    if normalize_rgb:
        with NamedTemporaryFile(
            dir=path.parent,
            prefix=f".{path.stem}.",
            suffix=path.suffix,
            delete=False,
        ) as tmp:
            raw_path = Path(tmp.name)
    try:
        fig.savefig(
            raw_path,
            dpi=dpi,
            bbox_inches=bbox_inches,
            facecolor=facecolor,
            transparent=transparent,
        )
        if normalize_rgb:
            with Image.open(raw_path) as img:
                rgb = img.convert("RGB")
                rgb.save(path, format="PNG")
    finally:
        plt.close(fig)
        if normalize_rgb:
            raw_path.unlink(missing_ok=True)
    return path
