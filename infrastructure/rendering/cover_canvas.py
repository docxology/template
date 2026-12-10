"""Deterministic shared cover-art canvas for manuscript cover pages.

Source ownership boundaries: this module is a DATA/geometry producer. Every
pixel it draws and every colour it uses derives from the :class:`CoverSpec`
it is handed -- an integer seed, a two-input :class:`CoverPalette` and
declared text blocks -- through pure functions and a seeded
``random.Random``. It grants no provider, process or pipeline authority: it
never fetches, never launches a native owner, never inspects a manuscript
tree and never decides whether a cover is publication-eligible. Callers that
wire a rendered spec into a pipeline own those decisions; a successful render
is geometry evidence, not an acceptance receipt.

Determinism contract: identical specs render byte-identical PNG and SVG
within one environment (Agg raster only, pinned ``svg.hashsalt``, fixed PNG
``Software`` metadata, no timestamps in the SVG). Byte-identity is *not*
claimed across matplotlib versions or platforms, where font and
anti-aliasing differences are expected -- the same honesty discipline as
``template_formal.colony.cover_art``.

Fail-closed contract: an unknown motif, an empty text block, an unusable
size, a non-positive stem, sub-floor typography, unreadable text contrast,
an oversized word or a blank raster (``nonwhite_fraction`` below
:data:`MIN_INK_FRACTION`) is refused with ``ValueError``. A refusal that
fires after rasterisation still writes nothing: rasters are measured in
memory and only committed to disk once every gate has passed.
"""

from __future__ import annotations

import colorsys
import io
import json
import math
import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib
import matplotlib.colors as mcolors
import matplotlib.image as mpimg
import matplotlib.patches as mpatches
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from infrastructure.core.logging.utils import get_logger

if TYPE_CHECKING:
    from matplotlib.axes import Axes

logger = get_logger(__name__)

#: Raster resolution every cover is rendered at; ``size`` is in pixels at this dpi.
COVER_DPI = 200
#: Declared blank-canvas floor: a raster below this nonwhite fraction is refused.
MIN_INK_FRACTION = 0.01
#: WCAG large-text contrast floor enforced for every text block against the canvas.
MIN_TEXT_CONTRAST = 3.0
#: Manifest schema key; every emitted manifest carries it verbatim.
MANIFEST_SCHEMA = "template-cover-canvas-v1"
#: Provenance string recorded in every manifest.
GENERATED_BY = "infrastructure/rendering/cover_canvas.py::render_cover"
#: Pinned SVG id salt so clip-path ids are stable across runs (gold pattern).
SVG_HASH_SALT = "template-cover-canvas-v1"
PNG_METADATA: dict[str, str | None] = {"Software": "template-cover-canvas"}
SVG_METADATA: dict[str, str | None] = {"Date": None, "Creator": "template-cover-canvas"}

# Pin the SVG id salt once, at import, exactly like the gold-refinement figures
# subpackage: without it matplotlib mints random clip-path ids per session and
# the SVG can never be byte-identical.
matplotlib.rcParams["svg.hashsalt"] = SVG_HASH_SALT

# Text layout constants. Font sizes scale with canvas width so a cover keeps
# its proportions at any ``size``; the typography floor is then enforced
# against these derived sizes (fail-closed) instead of being silently clamped.
_TITLE_PT_PER_PX = 0.025
_SUBTITLE_PT_PER_PX = 0.013
_CAPTION_PT_PER_PX = 0.010
# Average glyph advance estimate for wrapping (DejaVu Sans sits near 0.55-0.60 em;
# 0.62 over-estimates, so wraps break early and text can never overflow).
_GLYPH_WIDTH_EM = 0.62
_TEXT_MAX_WIDTH = 0.86
_LINE_HEIGHT = 1.25
_TITLE_TOP = 0.955
_TITLE_BAND_FLOOR = 0.62
_CAPTION_BOTTOM = 0.05
_CAPTION_CEILING = 0.15
# Motif composition zone as fractions of (width, height): the upper ~35% stays
# free for title/subtitle text and a caption band sits near the bottom.
_MOTIF_ZONE = (0.08, 0.16, 0.92, 0.60)

_STEM_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

_Zone = tuple[float, float, float, float]


@dataclass(frozen=True)
class CoverPalette:
    """Two-input palette; every drawn colour derives from these by pure HSL steps.

    No per-project palette forks exist: ``deep``, ``light`` and ``highlight``
    are deterministic HSL transforms of ``base``/``accent`` only (DeckTheme
    discipline -- every colour in a rendered cover traces back to the two
    inputs).
    """

    base: str
    accent: str

    def __post_init__(self) -> None:
        for field_name, value in (("base", self.base), ("accent", self.accent)):
            if not isinstance(value, str) or not _HEX_RE.match(value):
                raise ValueError(f"CoverPalette.{field_name} must be a '#rrggbb' hex colour, got {value!r}")

    @property
    def deep(self) -> str:
        """Darkened, slightly saturated base -- the canvas background."""
        hue, lightness, saturation = _hls(self.base)
        return _hex_from_hls(hue, lightness * 0.35, saturation * 1.15)

    @property
    def light(self) -> str:
        """Pale base -- the primary typography colour."""
        hue, lightness, saturation = _hls(self.base)
        return _hex_from_hls(hue, max(lightness, 0.90), saturation * 0.45)

    @property
    def highlight(self) -> str:
        """Brightened, saturated accent -- the loudest motif stroke and subtitle."""
        hue, lightness, saturation = _hls(self.accent)
        return _hex_from_hls(hue, max(lightness, 0.60), saturation * 1.25)

    @property
    def members(self) -> tuple[str, ...]:
        """The five hexes every composer may draw with, in contract order."""
        return (self.base, self.accent, self.highlight, self.deep, self.light)


@dataclass(frozen=True)
class CoverSpec:
    """One deterministic cover request: seed, canvas, palette, motif and text."""

    seed: int = 0
    size: tuple[int, int] = (1600, 2133)
    palette: CoverPalette = CoverPalette("#1B2A4A", "#D9A441")
    motif: str = "ring"
    title: str = ""
    subtitle: str = ""
    caption: str = ""
    typography_floor_pt: float = 9.0


@dataclass(frozen=True)
class CoverManifest:
    """Measured render evidence for one cover raster (gold manifest pattern)."""

    schema: str
    png_path: str
    svg_path: str
    generated_by: str
    width_px: int
    height_px: int
    nonwhite_fraction: float
    color_variance: float
    png_bytes: int
    svg_bytes: int

    def to_dict(self) -> dict[str, object]:
        """Return the manifest as a JSON-ready mapping in schema order."""
        return {
            "schema": self.schema,
            "png_path": self.png_path,
            "svg_path": self.svg_path,
            "generated_by": self.generated_by,
            "width_px": self.width_px,
            "height_px": self.height_px,
            "nonwhite_fraction": self.nonwhite_fraction,
            "color_variance": self.color_variance,
            "png_bytes": self.png_bytes,
            "svg_bytes": self.svg_bytes,
        }


def _hls(hex_color: str) -> tuple[float, float, float]:
    """Return ``(hue, lightness, saturation)`` of a hex colour (colorsys order)."""
    red, green, blue = mcolors.to_rgb(hex_color)
    return colorsys.rgb_to_hls(red, green, blue)


def _hex_from_hls(hue: float, lightness: float, saturation: float) -> str:
    """Return the lowercase hex colour of an HLS triple with channels clamped."""
    red, green, blue = colorsys.hls_to_rgb(
        hue,
        min(1.0, max(0.0, lightness)),
        min(1.0, max(0.0, saturation)),
    )
    return mcolors.to_hex((red, green, blue))


def _relative_luminance(hex_color: str) -> float:
    """Return the WCAG 2.x relative luminance of a hex colour."""
    linear = []
    for component in mcolors.to_rgb(hex_color):
        if component <= 0.04045:
            linear.append(component / 12.92)
        else:
            linear.append(((component + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(first: str, second: str) -> float:
    """Return the WCAG contrast ratio between two hex colours."""
    first_luminance = _relative_luminance(first)
    second_luminance = _relative_luminance(second)
    lighter = max(first_luminance, second_luminance)
    darker = min(first_luminance, second_luminance)
    return (lighter + 0.05) / (darker + 0.05)


def _wrap_words(text: str, font_pt: float, max_width_px: float) -> list[str]:
    """Greedily wrap *text* to *max_width_px* using the glyph-advance estimate.

    Raises ``ValueError`` when a single word cannot fit the band at *font_pt*:
    shrinking below the typography floor is not an option, so the spec is
    refused instead.
    """
    glyph_px = _GLYPH_WIDTH_EM * font_pt * (COVER_DPI / 72.0)
    lines: list[str] = []
    current = ""
    for word in text.split():
        if len(word) * glyph_px > max_width_px:
            raise ValueError(f"cover text word {word!r} cannot fit the {max_width_px:.0f}px band at {font_pt:.1f}pt")
        candidate = word if not current else f"{current} {word}"
        if current and len(candidate) * glyph_px > max_width_px:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _validate_spec(spec: CoverSpec, stem: str) -> None:
    """Refuse unusable specs before any rasterisation work happens."""
    if spec.motif not in _MOTIF_COMPOSERS:
        raise ValueError(f"unknown cover motif {spec.motif!r}; expected one of {', '.join(MOTIFS)}")
    if len(spec.size) != 2 or not all(isinstance(dimension, int) and dimension > 0 for dimension in spec.size):
        raise ValueError(f"cover size must be a pair of positive integers, got {spec.size!r}")
    if not math.isfinite(spec.typography_floor_pt) or spec.typography_floor_pt <= 0.0:
        raise ValueError(f"typography floor must be a positive finite number, got {spec.typography_floor_pt!r}")
    for role, text in (("title", spec.title), ("subtitle", spec.subtitle), ("caption", spec.caption)):
        if not text.strip():
            raise ValueError(f"cover {role} must be a non-empty text block")
    if not _STEM_RE.match(stem):
        raise ValueError(f"cover stem must match [A-Za-z0-9_-]+, got {stem!r}")


def _normalize_svg_text(svg_text: str) -> str:
    """Strip trailing whitespace per line so SVG bytes stay canonical (gold pattern)."""
    normalized = "\n".join(line.rstrip() for line in svg_text.splitlines())
    if svg_text.endswith("\n"):
        normalized += "\n"
    return normalized


def _compose_ring(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Concentric arc rings with orbiting satellites around a core node."""
    x0, y0, x1, y1 = zone
    center_x, center_y = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    radius_max = min(x1 - x0, y1 - y0) * 0.46
    strokes = (palette.base, palette.accent, palette.highlight)
    ring_count = 5
    for index in range(ring_count):
        radius = radius_max * (0.34 + 0.66 * index / (ring_count - 1))
        start = rng.uniform(0.0, 360.0)
        span = rng.uniform(190.0, 345.0)
        ax.add_patch(
            mpatches.Arc(
                (center_x, center_y),
                2.0 * radius,
                2.0 * radius,
                theta1=start,
                theta2=start + span,
                edgecolor=strokes[index % 3],
                linewidth=1.5 + 2.0 * rng.random(),
                alpha=0.9,
            )
        )
    for _ in range(9):
        orbit_radius = radius_max * rng.uniform(0.36, 1.0)
        angle = rng.uniform(0.0, 2.0 * math.pi)
        satellite = (center_x + orbit_radius * math.cos(angle), center_y + orbit_radius * math.sin(angle))
        ax.add_patch(
            mpatches.Circle(
                satellite,
                radius_max * rng.uniform(0.025, 0.055),
                facecolor=strokes[rng.randrange(3)],
                edgecolor="none",
                alpha=0.95,
            )
        )
    ax.add_patch(
        mpatches.Circle(
            (center_x, center_y),
            radius_max * 0.10,
            facecolor=palette.highlight,
            edgecolor="none",
            alpha=0.95,
        )
    )


def _compose_lattice(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Jittered node lattice with a deterministic subset of connecting edges."""
    x0, y0, x1, y1 = zone
    columns, rows = 5, 7
    cell_w = (x1 - x0) / columns
    cell_h = (y1 - y0) / rows
    nodes: list[list[tuple[float, float]]] = []
    for row in range(rows):
        row_nodes = []
        for column in range(columns):
            node = (
                x0 + (column + 0.5) * cell_w + rng.uniform(-0.30, 0.30) * cell_w,
                y0 + (row + 0.5) * cell_h + rng.uniform(-0.30, 0.30) * cell_h,
            )
            row_nodes.append(node)
        nodes.append(row_nodes)
    for row in range(rows):
        for column in range(columns):
            node_x, node_y = nodes[row][column]
            if column + 1 < columns and rng.random() < 0.55:
                ax.plot(
                    [node_x, nodes[row][column + 1][0]],
                    [node_y, nodes[row][column + 1][1]],
                    color=palette.base,
                    linewidth=1.2,
                    alpha=0.55,
                )
            if row + 1 < rows and rng.random() < 0.55:
                ax.plot(
                    [node_x, nodes[row + 1][column][0]],
                    [node_y, nodes[row + 1][column][1]],
                    color=palette.base,
                    linewidth=1.2,
                    alpha=0.55,
                )
    fills = (palette.highlight, palette.accent, palette.light)
    for row in range(rows):
        for column in range(columns):
            ax.add_patch(
                mpatches.Circle(
                    nodes[row][column],
                    0.16 * min(cell_w, cell_h),
                    facecolor=fills[(row + column) % 3],
                    edgecolor="none",
                    alpha=0.9,
                )
            )


def _compose_strata(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Wavy sediment strata with translucent fills between consecutive layers."""
    x0, y0, x1, y1 = zone
    layer_count = 7
    band_h = (y1 - y0) / layer_count
    strokes = (palette.base, palette.accent, palette.light, palette.highlight)
    layers: list[tuple[list[float], list[float], str]] = []
    for index in range(layer_count):
        base_y = y0 + (index + 0.5) * band_h
        amplitude = band_h * rng.uniform(0.10, 0.30)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        periods = rng.uniform(1.2, 2.6)
        xs = [x0 + (x1 - x0) * step / 32.0 for step in range(33)]
        ys = [base_y + amplitude * math.sin(phase + 2.0 * math.pi * periods * (x - x0) / (x1 - x0)) for x in xs]
        layers.append((xs, ys, strokes[index % 4]))
    for xs, ys, color in layers:
        ax.plot(xs, ys, color=color, linewidth=2.0 + 4.0 * rng.random(), alpha=0.85)
    for index in range(len(layers) - 1):
        ax.fill_between(
            layers[index][0],
            layers[index][1],
            layers[index + 1][1],
            color=layers[index + 1][2],
            alpha=0.10,
        )


def _compose_orbit(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Central body with inclined elliptical orbits and one body per orbit."""
    x0, y0, x1, y1 = zone
    center_x, center_y = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    span = min(x1 - x0, y1 - y0)
    strokes = (palette.accent, palette.highlight, palette.base)
    for index in range(3):
        width = span * (0.55 + 0.22 * index)
        height = width * rng.uniform(0.30, 0.55)
        tilt = rng.uniform(-28.0, 28.0)
        ax.add_patch(
            mpatches.Ellipse(
                (center_x, center_y),
                width,
                height,
                angle=tilt,
                fill=False,
                edgecolor=strokes[index],
                linewidth=1.8,
                alpha=0.85,
            )
        )
        parameter = rng.uniform(0.0, 2.0 * math.pi)
        tilt_radians = math.radians(tilt)
        body_x = (
            center_x
            + (width / 2.0) * math.cos(parameter) * math.cos(tilt_radians)
            - (height / 2.0) * math.sin(parameter) * math.sin(tilt_radians)
        )
        body_y = (
            center_y
            + (width / 2.0) * math.cos(parameter) * math.sin(tilt_radians)
            + (height / 2.0) * math.sin(parameter) * math.cos(tilt_radians)
        )
        ax.add_patch(
            mpatches.Circle(
                (body_x, body_y),
                span * rng.uniform(0.030, 0.050),
                facecolor=strokes[index],
                edgecolor="none",
                alpha=0.95,
            )
        )
    ax.add_patch(
        mpatches.Circle(
            (center_x, center_y),
            span * 0.075,
            facecolor=palette.highlight,
            edgecolor="none",
            alpha=0.95,
        )
    )


def _compose_flow(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Streams converging from a wide left edge into a narrow basin on the right."""
    x0, y0, x1, y1 = zone
    center_y = (y0 + y1) / 2.0
    stream_count = 6
    strokes = (palette.accent, palette.highlight, palette.base, palette.light)
    for index in range(stream_count):
        start_y = y0 + (y1 - y0) * (0.12 + 0.76 * index / (stream_count - 1))
        end_y = center_y + (start_y - center_y) * 0.18
        amplitude = (y1 - y0) * rng.uniform(0.03, 0.08)
        phase = rng.uniform(0.0, 2.0 * math.pi)
        xs: list[float] = []
        ys: list[float] = []
        for step in range(41):
            progress = step / 40.0
            xs.append(x0 + (x1 - x0) * progress)
            ys.append(
                start_y
                + (end_y - start_y) * progress
                + amplitude * math.sin(phase + 6.0 * math.pi * progress) * (1.0 - progress)
            )
        ax.plot(xs, ys, color=strokes[index % 4], linewidth=2.2, alpha=0.85)
        ax.add_patch(
            mpatches.Circle(
                (xs[20], ys[20]),
                min(x1 - x0, y1 - y0) * 0.018,
                facecolor=strokes[(index + 1) % 4],
                edgecolor="none",
                alpha=0.95,
            )
        )
    ax.add_patch(
        mpatches.Ellipse(
            (x1, center_y),
            (x1 - x0) * 0.10,
            (y1 - y0) * 0.16,
            fill=False,
            edgecolor=palette.highlight,
            linewidth=1.8,
            alpha=0.7,
        )
    )


def _compose_grid(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Schema matrix of cells with a deterministic filled subset and chain links."""
    x0, y0, x1, y1 = zone
    columns, rows = 5, 7
    cell_w = (x1 - x0) / columns
    cell_h = (y1 - y0) / rows
    fills = (palette.base, palette.accent, palette.highlight, palette.light)
    filled: list[tuple[int, int]] = []
    for row in range(rows):
        for column in range(columns):
            left = x0 + column * cell_w + 0.10 * cell_w
            bottom = y0 + row * cell_h + 0.10 * cell_h
            ax.add_patch(
                mpatches.Rectangle(
                    (left, bottom),
                    0.80 * cell_w,
                    0.80 * cell_h,
                    fill=False,
                    edgecolor=palette.light,
                    linewidth=0.8,
                    alpha=0.25,
                )
            )
            if rng.random() < 0.38:
                filled.append((row, column))
                ax.add_patch(
                    mpatches.Rectangle(
                        (left, bottom),
                        0.80 * cell_w,
                        0.80 * cell_h,
                        facecolor=fills[(row + column) % 4],
                        edgecolor="none",
                        alpha=0.80,
                    )
                )
    for index in range(len(filled) - 1):
        (row_a, column_a), (row_b, column_b) = filled[index], filled[index + 1]
        if abs(row_a - row_b) + abs(column_a - column_b) == 1:
            ax.plot(
                [x0 + (column_a + 0.5) * cell_w, x0 + (column_b + 0.5) * cell_w],
                [y0 + (row_a + 0.5) * cell_h, y0 + (row_b + 0.5) * cell_h],
                color=palette.highlight,
                linewidth=1.4,
                alpha=0.6,
            )


def _compose_tree(ax: Axes, rng: random.Random, palette: CoverPalette, zone: _Zone) -> None:
    """Frozen hierarchical node tree growing downward from a root node."""
    x0, y0, x1, y1 = zone
    zone_w, zone_h = x1 - x0, y1 - y0
    center_x = (x0 + x1) / 2.0
    min_dim = min(zone_w, zone_h)

    def level_y(depth: int) -> float:
        return y1 - zone_h * (0.07 + 0.30 * depth)

    def grow(x: float, y: float, span: float, depth: int) -> None:
        if depth >= 3:
            return
        child_count = 3 if depth == 0 else 2
        slot = span / child_count
        for index in range(child_count):
            child_x = x - span / 2.0 + slot * (index + 0.5) + rng.uniform(-0.12, 0.12) * slot
            child_y = level_y(depth + 1)
            ax.plot([x, child_x], [y, child_y], color=palette.base, linewidth=1.5, alpha=0.70)
            is_leaf = depth + 1 == 3
            ax.add_patch(
                mpatches.Circle(
                    (child_x, child_y),
                    min_dim * (0.030 if is_leaf else 0.045),
                    facecolor=palette.highlight if is_leaf else palette.light,
                    edgecolor="none",
                    alpha=0.92,
                )
            )
            grow(child_x, child_y, slot, depth + 1)

    ax.add_patch(
        mpatches.Circle(
            (center_x, level_y(0)),
            min_dim * 0.055,
            facecolor=palette.accent,
            edgecolor="none",
            alpha=0.92,
        )
    )
    grow(center_x, level_y(0), zone_w * 0.90, 0)


_MOTIF_COMPOSERS: dict[str, Callable[..., None]] = {
    "ring": _compose_ring,
    "lattice": _compose_lattice,
    "strata": _compose_strata,
    "orbit": _compose_orbit,
    "flow": _compose_flow,
    "grid": _compose_grid,
    "tree": _compose_tree,
}

#: Every named composition :func:`render_cover` accepts.
MOTIFS: tuple[str, ...] = tuple(_MOTIF_COMPOSERS)


def render_cover(spec: CoverSpec, output_dir: Path, *, stem: str = "cover_art") -> CoverManifest:
    """Render *spec* into ``<stem>.png`` + ``<stem>.svg`` + ``<stem>_manifest.json``.

    The raster is measured in memory (gold's nonwhite/color-variance metrics)
    and every fail-closed gate must pass before any file is written, so a
    refusal never leaves partial artifacts behind. Returns the manifest that
    was written next to the rasters.
    """
    out_dir = Path(output_dir)
    _validate_spec(spec, stem)

    width_px, height_px = spec.size
    palette = spec.palette
    title_pt = _TITLE_PT_PER_PX * width_px
    subtitle_pt = _SUBTITLE_PT_PER_PX * width_px
    caption_pt = _CAPTION_PT_PER_PX * width_px
    for role, size_pt in (("title", title_pt), ("subtitle", subtitle_pt), ("caption", caption_pt)):
        if size_pt < spec.typography_floor_pt:
            raise ValueError(
                f"{role} typography {size_pt:.2f}pt falls below the {spec.typography_floor_pt}pt typography floor"
            )

    background = palette.deep
    for role, color in (("title", palette.light), ("subtitle", palette.highlight), ("caption", palette.light)):
        ratio = _contrast_ratio(color, background)
        if ratio < MIN_TEXT_CONTRAST:
            raise ValueError(
                f"{role} colour {color!r} contrasts {ratio:.2f}:1 against background {background!r}, "
                f"below the {MIN_TEXT_CONTRAST} floor"
            )

    max_width_px = _TEXT_MAX_WIDTH * width_px
    title_lines = _wrap_words(spec.title, title_pt, max_width_px)
    subtitle_lines = _wrap_words(spec.subtitle, subtitle_pt, max_width_px)
    caption_lines = _wrap_words(spec.caption, caption_pt, max_width_px)

    px_per_pt = COVER_DPI / 72.0
    title_lh = _LINE_HEIGHT * title_pt * px_per_pt
    subtitle_lh = _LINE_HEIGHT * subtitle_pt * px_per_pt
    caption_lh = _LINE_HEIGHT * caption_pt * px_per_pt
    title_top = _TITLE_TOP * height_px
    subtitle_top = title_top - len(title_lines) * title_lh - 0.6 * subtitle_lh
    if subtitle_top - len(subtitle_lines) * subtitle_lh < _TITLE_BAND_FLOOR * height_px:
        raise ValueError("title/subtitle block overflows the upper text band; shorten the text or widen the canvas")
    caption_bottom = _CAPTION_BOTTOM * height_px
    if caption_bottom + len(caption_lines) * caption_lh > _CAPTION_CEILING * height_px:
        raise ValueError("caption block overflows the bottom band; shorten the caption")

    fig = Figure(figsize=(width_px / COVER_DPI, height_px / COVER_DPI), dpi=COVER_DPI)
    FigureCanvasAgg(fig)
    fig.patch.set_facecolor(background)
    ax = fig.add_axes((0.0, 0.0, 1.0, 1.0))
    ax.set_facecolor(background)
    ax.set_xlim(0.0, float(width_px))
    ax.set_ylim(0.0, float(height_px))
    ax.axis("off")

    zone_x0, zone_y0, zone_x1, zone_y1 = _MOTIF_ZONE
    zone = (zone_x0 * width_px, zone_y0 * height_px, zone_x1 * width_px, zone_y1 * height_px)
    rng = random.Random(spec.seed)
    _MOTIF_COMPOSERS[spec.motif](ax, rng, palette, zone)

    center_x = width_px / 2.0
    for index, line in enumerate(title_lines):
        ax.text(
            center_x,
            title_top - index * title_lh,
            line,
            ha="center",
            va="top",
            fontsize=title_pt,
            color=palette.light,
        )
    for index, line in enumerate(subtitle_lines):
        ax.text(
            center_x,
            subtitle_top - index * subtitle_lh,
            line,
            ha="center",
            va="top",
            fontsize=subtitle_pt,
            color=palette.highlight,
        )
    for index, line in enumerate(caption_lines):
        ax.text(
            center_x,
            caption_bottom + (len(caption_lines) - 1 - index) * caption_lh,
            line,
            ha="center",
            va="bottom",
            fontsize=caption_pt,
            color=palette.light,
        )

    png_buffer = io.BytesIO()
    fig.savefig(png_buffer, format="png", dpi=COVER_DPI, metadata=PNG_METADATA, facecolor=fig.get_facecolor())
    svg_buffer = io.BytesIO()
    fig.savefig(svg_buffer, format="svg", metadata=SVG_METADATA, facecolor=fig.get_facecolor())

    png_bytes = png_buffer.getvalue()
    svg_text = _normalize_svg_text(svg_buffer.getvalue().decode("utf-8"))

    png_buffer.seek(0)
    raster = mpimg.imread(png_buffer)
    rgb = raster[..., :3] if raster.ndim == 3 else np.stack([raster, raster, raster], axis=-1)
    rgb_float = rgb.astype(float)
    if rgb_float.max(initial=0.0) > 1.0:
        rgb_float = rgb_float / 255.0
    nonwhite = np.max(np.abs(rgb_float - 1.0), axis=2) > 0.02
    nonwhite_fraction = round(float(np.mean(nonwhite)), 6)
    color_variance = round(float(np.var(rgb_float)), 8)
    if nonwhite_fraction < MIN_INK_FRACTION:
        raise ValueError(
            f"cover raster is blank (nonwhite_fraction {nonwhite_fraction} < {MIN_INK_FRACTION}); "
            f"refusing to emit {stem!r}"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.png").write_bytes(png_bytes)
    (out_dir / f"{stem}.svg").write_text(svg_text, encoding="utf-8")
    manifest = CoverManifest(
        schema=MANIFEST_SCHEMA,
        png_path=f"{stem}.png",
        svg_path=f"{stem}.svg",
        generated_by=GENERATED_BY,
        width_px=width_px,
        height_px=height_px,
        nonwhite_fraction=nonwhite_fraction,
        color_variance=color_variance,
        png_bytes=len(png_bytes),
        svg_bytes=len(svg_text.encode("utf-8")),
    )
    (out_dir / f"{stem}_manifest.json").write_text(json.dumps(manifest.to_dict(), indent=2), encoding="utf-8")
    logger.info(
        "rendered %s cover (%s motif, seed %d): %dx%d px, ink %.4f",
        stem,
        spec.motif,
        spec.seed,
        width_px,
        height_px,
        nonwhite_fraction,
    )
    return manifest


__all__ = [
    "COVER_DPI",
    "GENERATED_BY",
    "MANIFEST_SCHEMA",
    "MIN_INK_FRACTION",
    "MIN_TEXT_CONTRAST",
    "MOTIFS",
    "CoverManifest",
    "CoverPalette",
    "CoverSpec",
    "render_cover",
]
