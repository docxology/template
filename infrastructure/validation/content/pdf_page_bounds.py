"""Bounded visible-page-bounds validation for rendered PDFs.

Checks painted text glyphs (body lines, table cells, and running page numbers)
and named equation destinations against each physical page's visible crop
(``CropBox ∩ MediaBox``), while preserving Beamer's standard first-page
navigation behavior.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from infrastructure.core.logging.utils import get_logger

logger = get_logger(__name__)

__all__ = [
    "PageBoundsFinding",
    "PageBoundsReport",
    "check_pdf_page_bounds",
    "format_page_bounds_findings",
]

_BOUNDS_TOLERANCE_PT = 1.5
_MAX_SNIPPET_CHARS = 80
_MAX_FINDINGS_PER_PDF = 25
_BEAMER_PRESET_SIZES_PT: tuple[tuple[float, float], ...] = (
    (362.835, 272.126),  # Beamer 4:3 default (128mm x 96mm)
    (453.543, 255.118),  # Beamer 16:9 (160mm x 90mm)
    (408.189, 255.118),  # Beamer 16:10 (144mm x 90mm)
)


@dataclass(frozen=True)
class PageBoundsFinding:
    """Single visible-page-bounds violation on a physical PDF page."""

    kind: str
    page: int
    detail: str
    snippet: str


@dataclass(frozen=True)
class PageBoundsReport:
    """Summary of visible-page-bounds checks for one PDF file."""

    pdf_path: Path
    pages_checked: int
    is_beamer: bool
    findings: tuple[PageBoundsFinding, ...]

    @property
    def passed(self) -> bool:
        """Return True when no painted text or equation destination falls outside visible bounds."""
        return not self.findings


def _visible_box_from_pypdf_page(page: Any) -> tuple[float, float, float, float]:
    crop = page.cropbox
    media = page.mediabox
    return (
        max(float(crop.left), float(media.left)),
        max(float(crop.bottom), float(media.bottom)),
        min(float(crop.right), float(media.right)),
        min(float(crop.top), float(media.top)),
    )


def _is_beamer_pdf(reader: Any, pdf_path: Path) -> bool:
    if pdf_path.parent.name == "slides" or pdf_path.name.endswith("_slides.pdf"):
        return True
    meta = getattr(reader, "metadata", None)
    if meta:
        for key in ("/Creator", "/Subject", "/Keywords"):
            value = str(meta.get(key) or "").lower()
            if "beamer" in value:
                return True
    if reader.pages:
        x0, y0, x1, y1 = _visible_box_from_pypdf_page(reader.pages[0])
        width, height = x1 - x0, y1 - y0
        for preset_w, preset_h in _BEAMER_PRESET_SIZES_PT:
            if abs(width - preset_w) <= 2.0 and abs(height - preset_h) <= 2.0:
                return True
    return False


def _is_beamer_first_page_navigation(
    *,
    is_beamer: bool,
    page_number: int,
    cx0: float,
    cy0: float,
    cx1: float,
    cy1: float,
    crop: tuple[float, float, float, float],
) -> bool:
    if not is_beamer or page_number != 1:
        return False
    _, crop_bottom, crop_right, _ = crop
    return cy0 >= crop_bottom - 2.0 and cy1 <= crop_bottom + 16.0 and cx0 >= crop_right - 140.0


def _collect_equation_destination_findings(
    reader: Any,
    page_boxes: list[tuple[float, float, float, float]],
    *,
    tolerance_pt: float,
) -> list[PageBoundsFinding]:
    findings: list[PageBoundsFinding] = []
    named = getattr(reader, "named_destinations", None) or {}
    for name, dest in sorted(named.items(), key=lambda item: str(item[0])):
        label = str(name).lstrip("/")
        if not label.startswith(("eq:", "equation.")):
            continue
        try:
            page_idx = reader.get_destination_page_number(dest)
        except Exception:  # noqa: BLE001 — malformed dest skips gracefully
            continue
        if page_idx is None or not (0 <= page_idx < len(page_boxes)):
            continue
        x0, y0, x1, y1 = page_boxes[page_idx]
        left = dest.get("/Left")
        top = dest.get("/Top")
        reasons: list[str] = []
        if isinstance(left, (int, float)) and not isinstance(left, bool):
            lx = float(left)
            if math.isfinite(lx) and (lx < x0 - tolerance_pt or lx > x1 + tolerance_pt):
                reasons.append(f"x={lx:.1f}pt outside [{x0:.1f}, {x1:.1f}]")
        if isinstance(top, (int, float)) and not isinstance(top, bool):
            ty = float(top)
            if math.isfinite(ty) and (ty < y0 - tolerance_pt or ty > y1 + tolerance_pt):
                reasons.append(f"y={ty:.1f}pt outside [{y0:.1f}, {y1:.1f}]")
        if reasons:
            findings.append(
                PageBoundsFinding(
                    kind="off_page_equation_destination",
                    page=page_idx + 1,
                    detail=f"equation destination '{label}' outside visible bounds ({'; '.join(reasons)})",
                    snippet=label[:_MAX_SNIPPET_CHARS],
                )
            )
            if len(findings) >= _MAX_FINDINGS_PER_PDF:
                break
    return findings


def _collect_text_findings_pdfplumber(
    pdf_path: Path,
    page_boxes: list[tuple[float, float, float, float]],
    *,
    is_beamer: bool,
    tolerance_pt: float,
) -> list[PageBoundsFinding]:
    import pdfplumber

    findings: list[PageBoundsFinding] = []
    with pdfplumber.open(pdf_path) as document:
        for page_number, page in enumerate(document.pages, start=1):
            if page_number - 1 >= len(page_boxes):
                break
            x0, y0, x1, y1 = page_boxes[page_number - 1]
            clipped: list[tuple[str, str]] = []
            for char in page.chars:
                glyph = str(char.get("text", ""))
                if not glyph.strip():
                    continue
                cx0 = float(char["x0"])
                cy0 = float(char["y0"])
                cx1 = float(char["x1"])
                cy1 = float(char["y1"])
                if _is_beamer_first_page_navigation(
                    is_beamer=is_beamer,
                    page_number=page_number,
                    cx0=cx0,
                    cy0=cy0,
                    cx1=cx1,
                    cy1=cy1,
                    crop=(x0, y0, x1, y1),
                ):
                    continue
                edge_reasons: list[str] = []
                if cx0 < x0 - tolerance_pt:
                    edge_reasons.append(f"left={cx0:.1f}<{x0:.1f}")
                if cx1 > x1 + tolerance_pt:
                    edge_reasons.append(f"right={cx1:.1f}>{x1:.1f}")
                if cy0 < y0 - tolerance_pt:
                    edge_reasons.append(f"bottom={cy0:.1f}<{y0:.1f}")
                if cy1 > y1 + tolerance_pt:
                    edge_reasons.append(f"top={cy1:.1f}>{y1:.1f}")
                if edge_reasons:
                    clipped.append((glyph, ", ".join(edge_reasons)))
            # Drop the parsed layout before loading glyphs from the next page.
            page.close()
            if clipped:
                snippet = "".join(g for g, _ in clipped[:_MAX_SNIPPET_CHARS]).strip()
                first_reason = clipped[0][1]
                findings.append(
                    PageBoundsFinding(
                        kind="clipped_text",
                        page=page_number,
                        detail=f"{len(clipped)} clipped glyph(s) on page {page_number} ({first_reason})",
                        snippet=snippet or "(whitespace)",
                    )
                )
                if len(findings) >= _MAX_FINDINGS_PER_PDF:
                    break
    return findings


def _has_independent_text_runs(page: Any) -> bool:
    """Use font advances only for single-show text objects without spacing overrides."""
    contents = page.get_contents()
    if contents is None:
        return False
    shown = False
    for _, operator in contents.operations:
        if operator in {b"Do", b"TJ", b"'", b'"', b"Tc", b"Tw", b"Tz", b"Ts", b"Tr", b"W", b"W*"}:
            return False
        if operator == b"BT":
            shown = False
        elif operator == b"Tj":
            if shown:
                return False
            shown = True
    return True


def _last_glyph_origin_x(
    text: str, cm: list[float], tm: list[float], font_dict: Any, font_size: float, origin_x: float
) -> float:
    """Estimate the last glyph's origin for simple ASCII runs in the pypdf fallback."""
    from pypdf.generic._font import Font

    run = text.rstrip()
    if (
        len(run) < 2
        or not run.isascii()
        or not run.isprintable()
        or font_dict is None
        or font_dict.get("/Subtype") not in ("/Type1", "/TrueType")
        or font_dict.get("/Encoding") not in (None, "/StandardEncoding", "/WinAnsiEncoding")
    ):
        return origin_x
    if not math.isclose(cm[1] * tm[0] + cm[3] * tm[1], 0.0, abs_tol=1e-8):
        return origin_x
    font = Font.from_font_resource(font_dict)
    if not all(char in font.character_widths for char in run):
        return origin_x
    advance = font.get_text_width(run[:-1]) * font_size / 1000
    return origin_x + (cm[0] * tm[0] + cm[2] * tm[1]) * advance


def _collect_text_findings_pypdf(
    reader: Any,
    page_boxes: list[tuple[float, float, float, float]],
    *,
    is_beamer: bool,
    tolerance_pt: float,
) -> list[PageBoundsFinding]:
    findings: list[PageBoundsFinding] = []
    for page_number, page in enumerate(reader.pages, start=1):
        x0, y0, x1, y1 = page_boxes[page_number - 1]
        clipped: list[tuple[str, str]] = []
        independent_runs = _has_independent_text_runs(page)

        def visitor(text: str, cm: list[float], tm: list[float], font_dict: Any, font_size: float) -> None:
            if not text or not text.strip():
                return
            tx = float(tm[4])
            ty = float(tm[5])
            px = float(cm[0]) * tx + float(cm[2]) * ty + float(cm[4])
            py = float(cm[1]) * tx + float(cm[3]) * ty + float(cm[5])
            if _is_beamer_first_page_navigation(
                is_beamer=is_beamer,
                page_number=page_number,
                cx0=px,
                cy0=py,
                cx1=px,
                cy1=py,
                crop=(x0, y0, x1, y1),
            ):
                return
            reasons: list[str] = []
            if px < x0 - tolerance_pt:
                reasons.append(f"x={px:.1f}<{x0:.1f}")
            if px > x1 + tolerance_pt:
                reasons.append(f"x={px:.1f}>{x1:.1f}")
            if py < y0 - tolerance_pt:
                reasons.append(f"y={py:.1f}<{y0:.1f}")
            if py > y1 + tolerance_pt:
                reasons.append(f"y={py:.1f}>{y1:.1f}")
            if not reasons and independent_runs:
                end_x = _last_glyph_origin_x(text, cm, tm, font_dict, font_size, px)
                if end_x < x0 - tolerance_pt or end_x > x1 + tolerance_pt:
                    reasons.append(f"last glyph x={end_x:.1f} outside [{x0:.1f}, {x1:.1f}]")
            if reasons:
                clipped.append((text.strip(), ", ".join(reasons)))

        page.extract_text(visitor_text=visitor)
        if clipped:
            snippet = " ".join(s for s, _ in clipped)[:_MAX_SNIPPET_CHARS].strip()
            findings.append(
                PageBoundsFinding(
                    kind="clipped_text",
                    page=page_number,
                    detail=f"clipped text on page {page_number} ({clipped[0][1]})",
                    snippet=snippet,
                )
            )
            if len(findings) >= _MAX_FINDINGS_PER_PDF:
                break
    return findings


def check_pdf_page_bounds(
    pdf_path: Path,
    *,
    tolerance_pt: float = _BOUNDS_TOLERANCE_PT,
) -> PageBoundsReport:
    """Validate painted text and named equation destinations against each page's visible crop."""
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(str(pdf_path))
        is_beamer = _is_beamer_pdf(reader, pdf_path)
        page_boxes = [_visible_box_from_pypdf_page(page) for page in reader.pages]

        dest_findings = _collect_equation_destination_findings(reader, page_boxes, tolerance_pt=tolerance_pt)
        try:
            text_findings = _collect_text_findings_pdfplumber(
                pdf_path,
                page_boxes,
                is_beamer=is_beamer,
                tolerance_pt=tolerance_pt,
            )
        except ImportError:
            text_findings = _collect_text_findings_pypdf(
                reader,
                page_boxes,
                is_beamer=is_beamer,
                tolerance_pt=tolerance_pt,
            )
    except (PyPdfError, OSError, ValueError) as exc:
        return PageBoundsReport(
            pdf_path=pdf_path,
            pages_checked=0,
            is_beamer=False,
            findings=(
                PageBoundsFinding(
                    kind="corrupt_pdf",
                    page=1,
                    detail=f"cannot parse PDF ({exc})",
                    snippet=pdf_path.name,
                ),
            ),
        )

    combined = (*text_findings, *dest_findings)[:_MAX_FINDINGS_PER_PDF]
    return PageBoundsReport(
        pdf_path=pdf_path,
        pages_checked=len(page_boxes),
        is_beamer=is_beamer,
        findings=combined,
    )


def format_page_bounds_findings(report: PageBoundsReport) -> list[str]:
    """Format bounded human-readable diagnostics for page-bounds findings."""
    return [
        f"Page {finding.page} [{finding.kind}]: {finding.detail} — {finding.snippet!r}" for finding in report.findings
    ]
