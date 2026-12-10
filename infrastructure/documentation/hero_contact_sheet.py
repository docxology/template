"""Deterministic hero contact sheet for the public exemplar roster.

Source ownership boundaries: this module is a DOCUMENTATION asset producer.
It reads the committed ``manuscript/config.yaml`` of every public exemplar,
resolves that exemplar's declared ``book.cover``/``paper.cover`` image through
the same resolver the renderers use, and composes the 25 covers into one
5x5 sheet. It grants no provider or pipeline authority: it never renders a
cover, never fetches, and never decides whether any cover is publication
eligible -- a composed sheet is presentation evidence, not an acceptance
receipt.

Determinism contract: roster order comes from
:data:`infrastructure.project.public_scope.PUBLIC_PROJECT_NAMES`; geometry is
fixed; the SVG id salt is pinned and no timestamp enters either raster or
vector output. Re-renders are byte-identical within one environment.

Fail-closed contract: a missing cover image, a cover declaration without
non-empty alt text, a roster that is not a 5x5 grid, or typography below the
floor is refused with ``ValueError`` before anything is written.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib
import matplotlib.image as mpimg
import numpy as np
import yaml
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from infrastructure.core.logging.utils import get_logger
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.rendering._pdf_title_page_images import _cover_image_path
from infrastructure.rendering.cover_canvas import CoverPalette

logger = get_logger(__name__)

#: Manifest schema key; every emitted manifest carries it verbatim.
MANIFEST_SCHEMA = "template-hero-contact-sheet-v1"
#: Provenance string recorded in every manifest.
GENERATED_BY = "infrastructure/documentation/hero_contact_sheet.py::render_hero_contact_sheet"
#: Pinned SVG id salt so clip-path ids are stable across runs (gold pattern).
SVG_HASH_SALT = "template-hero-contact-sheet-v1"
PNG_METADATA: dict[str, str | None] = {"Software": "template-hero-contact-sheet"}
SVG_METADATA: dict[str, str | None] = {"Date": None, "Creator": "template-hero-contact-sheet"}

matplotlib.rcParams["svg.hashsalt"] = SVG_HASH_SALT

#: Sheet raster resolution.
DPI = 200
#: Sheet width in pixels; height follows from the 5x5 grid geometry.
WIDTH_PX = 3200
COLUMNS = 5
ROWS = 5
#: Typography floor for every text block on the sheet, in points.
MIN_TYPOGRAPHY_PT = 9.0
MARGIN_PX = 64
GAP_PX = 28
TITLE_BAND_PX = 240
LABEL_BAND_PX = 54
FOOTER_BAND_PX = 68
#: Image box aspect inside each cell (portrait, matching the cover canvases).
CELL_ASPECT = 4 / 3

#: Sheet palette: every drawn colour derives from these two inputs by pure HSL
#: steps (CoverPalette discipline), so there are no per-sheet colour literals.
PALETTE = CoverPalette(base="#1B2A4A", accent="#D9A441")

TITLE_PT = 21.0
SUBTITLE_PT = 11.5
LABEL_PT = 9.0
FOOTER_PT = 9.0

_TITLE = "Canonical exemplar cover art"
_SUBTITLE = "25 public exemplars in roster order, each resolved from its committed paper.cover or book.cover config"
_FOOTER = (
    "Generated from live manuscript/config.yaml declarations and the committed cover assets; "
    "covers rendered by infrastructure/rendering/cover_canvas.py."
)


@dataclass(frozen=True)
class HeroCell:
    """One exemplar's resolved cover declaration."""

    exemplar: str
    title: str
    cover_path: Path
    cover_alt: str


@dataclass(frozen=True)
class HeroContactSheetManifest:
    """Measured evidence for one composed contact sheet."""

    schema: str
    png_path: str
    svg_path: str
    generated_by: str
    width_px: int
    height_px: int
    columns: int
    rows: int
    cells: tuple[dict[str, str], ...]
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
            "columns": self.columns,
            "rows": self.rows,
            "cells": list(self.cells),
            "png_bytes": self.png_bytes,
            "svg_bytes": self.svg_bytes,
        }


def _cover_section(config: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return the first declared ``book``/``paper`` cover section, in renderer order."""
    for section_name in ("book", "paper"):
        section = config.get(section_name)
        if not isinstance(section, dict):
            continue
        cover = section.get("cover")
        if isinstance(cover, dict) and cover.get("image"):
            return section_name, cover
    raise ValueError("exemplar config declares neither book.cover nor paper.cover image")


def collect_hero_cells(repo_root: Path) -> tuple[HeroCell, ...]:
    """Resolve one cover cell per public exemplar, in canonical roster order."""
    root = Path(repo_root)
    cells: list[HeroCell] = []
    for scope in PUBLIC_PROJECT_NAMES:
        project_dir = root / "projects" / scope
        config_file = project_dir / "manuscript" / "config.yaml"
        if not config_file.is_file():
            raise ValueError(f"missing exemplar config: {config_file.relative_to(root).as_posix()}")
        config = yaml.safe_load(config_file.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError(f"{config_file.relative_to(root).as_posix()} is not a YAML mapping")
        _section_name, cover = _cover_section(config)
        alt = str(cover.get("alt") or "").strip()
        if not alt:
            raise ValueError(f"{scope} cover declares no alt text")
        image_path = _cover_image_path(config, config_file)
        if image_path is None or not image_path.is_file():
            raise ValueError(f"{scope} cover image does not resolve to a real file")
        title = ""
        for section_name in ("book", "paper"):
            section = config.get(section_name)
            if isinstance(section, dict) and section.get("title"):
                title = str(section["title"])
                break
        cells.append(
            HeroCell(
                exemplar=Path(scope).name,
                title=title or Path(scope).name,
                cover_path=image_path,
                cover_alt=alt,
            )
        )
    expected = COLUMNS * ROWS
    if len(cells) != expected:
        raise ValueError(f"hero contact sheet needs {expected} cells, roster produced {len(cells)}")
    return tuple(cells)


def _normalize_svg_text(svg_text: str) -> str:
    """Strip trailing whitespace per line so SVG bytes stay canonical (gold pattern)."""
    normalized = "\n".join(line.rstrip() for line in svg_text.splitlines())
    if svg_text.endswith("\n"):
        normalized += "\n"
    return normalized


def _contain_box(image: np.ndarray, box_width: float, box_height: float) -> tuple[float, float]:
    """Return the contained ``(width, height)`` of *image* inside the box."""
    height, width = image.shape[:2]
    scale = min(box_width / float(width), box_height / float(height))
    return width * scale, height * scale


def _check_typography() -> None:
    """Refuse a sheet configured below the typography floor."""
    for role, size in (("title", TITLE_PT), ("subtitle", SUBTITLE_PT), ("label", LABEL_PT), ("footer", FOOTER_PT)):
        if size < MIN_TYPOGRAPHY_PT:
            raise ValueError(f"{role} typography {size:.2f}pt falls below the {MIN_TYPOGRAPHY_PT}pt floor")


def render_hero_contact_sheet(repo_root: Path, output_dir: Path) -> HeroContactSheetManifest:
    """Compose every exemplar cover into ``hero_contact_sheet.{png,svg}``.

    Both outputs and the manifest are written only after every cell resolved
    and both renderings succeeded in memory, so a refusal leaves no partial
    artifact behind.
    """
    root = Path(repo_root)
    _check_typography()
    cells = collect_hero_cells(root)

    cell_width = (WIDTH_PX - 2 * MARGIN_PX - (COLUMNS - 1) * GAP_PX) / COLUMNS
    image_height = cell_width * CELL_ASPECT
    cell_height = image_height + LABEL_BAND_PX
    grid_height = ROWS * cell_height + (ROWS - 1) * GAP_PX
    height_px = int(round(MARGIN_PX + TITLE_BAND_PX + grid_height + FOOTER_BAND_PX + MARGIN_PX))

    background = PALETTE.deep
    fig = Figure(figsize=(WIDTH_PX / DPI, height_px / DPI), dpi=DPI)
    FigureCanvasAgg(fig)
    fig.patch.set_facecolor(background)
    ax = fig.add_axes((0.0, 0.0, 1.0, 1.0))
    ax.set_facecolor(background)
    ax.set_xlim(0.0, float(WIDTH_PX))
    ax.set_ylim(0.0, float(height_px))
    ax.axis("off")

    title_y = height_px - MARGIN_PX - TITLE_PT * 1.15
    px_per_pt = DPI / 72.0
    ax.text(
        WIDTH_PX / 2.0,
        title_y,
        _TITLE,
        ha="center",
        va="top",
        fontsize=TITLE_PT,
        color=PALETTE.light,
        family="DejaVu Sans",
    )
    ax.text(
        WIDTH_PX / 2.0,
        title_y - TITLE_PT * px_per_pt * 1.45,
        _SUBTITLE,
        ha="center",
        va="top",
        fontsize=SUBTITLE_PT,
        color=PALETTE.highlight,
        family="DejaVu Sans",
    )
    divider_y = height_px - MARGIN_PX - TITLE_BAND_PX + 18
    ax.plot(
        [MARGIN_PX, WIDTH_PX - MARGIN_PX],
        [divider_y, divider_y],
        color=PALETTE.accent,
        linewidth=1.2,
        alpha=0.75,
    )

    grid_top = height_px - MARGIN_PX - TITLE_BAND_PX
    for index, cell in enumerate(cells):
        row, column = divmod(index, COLUMNS)
        cell_x = MARGIN_PX + column * (cell_width + GAP_PX)
        cell_top = grid_top - row * (cell_height + GAP_PX)
        cell_bottom = cell_top - cell_height
        ax.add_patch(
            Rectangle(
                (cell_x, cell_bottom),
                cell_width,
                cell_height,
                facecolor=PALETTE.base,
                edgecolor=PALETTE.accent,
                linewidth=0.6,
                alpha=0.22,
            )
        )
        image = mpimg.imread(cell.cover_path)
        draw_width, draw_height = _contain_box(image, cell_width, image_height)
        image_x = cell_x + (cell_width - draw_width) / 2.0
        image_y = cell_top - (image_height + draw_height) / 2.0
        ax.imshow(
            image,
            extent=(image_x, image_x + draw_width, image_y, image_y + draw_height),
            aspect="auto",
            interpolation="lanczos",
        )
        label_y = cell_top - image_height - 18
        ax.text(
            cell_x + cell_width / 2.0,
            label_y,
            cell.exemplar,
            ha="center",
            va="top",
            fontsize=LABEL_PT,
            color=PALETTE.light,
            family="DejaVu Sans",
        )

    ax.text(
        WIDTH_PX / 2.0,
        MARGIN_PX / 2.0,
        _FOOTER,
        ha="center",
        va="bottom",
        fontsize=FOOTER_PT,
        color=PALETTE.light,
        alpha=0.78,
        family="DejaVu Sans",
    )

    png_buffer = io.BytesIO()
    fig.savefig(png_buffer, format="png", dpi=DPI, metadata=PNG_METADATA, facecolor=fig.get_facecolor())
    svg_buffer = io.BytesIO()
    fig.savefig(svg_buffer, format="svg", metadata=SVG_METADATA, facecolor=fig.get_facecolor())

    png_bytes = png_buffer.getvalue()
    svg_text = _normalize_svg_text(svg_buffer.getvalue().decode("utf-8"))

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "hero_contact_sheet.png"
    svg_path = out_dir / "hero_contact_sheet.svg"
    png_path.write_bytes(png_bytes)
    svg_path.write_text(svg_text, encoding="utf-8")
    manifest = HeroContactSheetManifest(
        schema=MANIFEST_SCHEMA,
        png_path=png_path.relative_to(root).as_posix(),
        svg_path=svg_path.relative_to(root).as_posix(),
        generated_by=GENERATED_BY,
        width_px=WIDTH_PX,
        height_px=height_px,
        columns=COLUMNS,
        rows=ROWS,
        cells=tuple(
            {
                "exemplar": cell.exemplar,
                "title": cell.title,
                "cover_image": cell.cover_path.relative_to(root).as_posix(),
                "cover_alt": cell.cover_alt,
            }
            for cell in cells
        ),
        png_bytes=len(png_bytes),
        svg_bytes=len(svg_text.encode("utf-8")),
    )
    (out_dir / "hero_contact_sheet_manifest.json").write_text(
        json.dumps(manifest.to_dict(), indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info(
        "composed hero contact sheet: %d covers, %dx%d px, %d png bytes",
        len(cells),
        WIDTH_PX,
        height_px,
        len(png_bytes),
    )
    return manifest


__all__ = [
    "GENERATED_BY",
    "MANIFEST_SCHEMA",
    "MIN_TYPOGRAPHY_PT",
    "SVG_HASH_SALT",
    "HeroCell",
    "HeroContactSheetManifest",
    "collect_hero_cells",
    "render_hero_contact_sheet",
]
