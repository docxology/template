"""Actual every-occurrence slide ink and every-page native layout observations."""

from __future__ import annotations

import hashlib
import math
import time
import unicodedata
from io import BytesIO
from typing import Any

from infrastructure.reporting.native_format_content_contracts import text_tokens
from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity
from infrastructure.reporting.native_pdf_stream_bounds import preflight_pdf_streams
from infrastructure.reporting.native_slide_links import bind_slide_destinations
from infrastructure.reporting.native_slide_paint_probe import SlidePaintProbe
from infrastructure.reporting.native_slide_source import SlideSourceContract


def _normalized_slide_token(token: str) -> str:
    from infrastructure.rendering._slides_beamer import _SLIDES_GLYPH_REMAP

    # XeTeX emits the math-italic codepoint for SDK-remapped Greek prose.
    if len(token) == 1 and unicodedata.name(token, "").startswith("MATHEMATICAL ITALIC "):
        plain = unicodedata.normalize("NFKC", token)
        if plain in _SLIDES_GLYPH_REMAP:
            return plain
    return token


def _subsequence(wanted: tuple[str, ...], actual: tuple[str, ...]) -> bool:
    index = 0
    for token in actual:
        token = _normalized_slide_token(token)
        if index < len(wanted) and wanted[index] == token:
            index += 1
    return index == len(wanted)


def _wrapped_subsequence(wanted: tuple[str, ...], lines: list[str]) -> bool:
    """Match source tokens across native line wraps and word boundaries.

    ``pdfplumber`` emits a newline between visual lines. A TeX line break can
    replace an ordinary space or split an overlong table-header token between
    any two characters. Keep both possibilities: each boundary may separate
    tokens or join the last fragment of one line to the first of the next.
    """
    line_tokens = [tuple(text_tokens(line)) for line in lines]
    line_tokens = [tokens for tokens in line_tokens if tokens]
    if not line_tokens:
        return not wanted

    def advance(index: int, tokens: tuple[str, ...]) -> int:
        for token in tokens:
            token = _normalized_slide_token(token)
            if index < len(wanted) and wanted[index] == token:
                index += 1
        return index

    first = line_tokens[0]
    states = {(advance(0, first[:-1]), first[-1])}
    for current in line_tokens[1:]:
        next_states = set()
        for index, pending in states:
            separated = advance(advance(index, (pending,)), current[:-1])
            next_states.add((separated, current[-1]))
            merged = tuple(text_tokens(pending + current[0]))
            if len(current) == 1:
                if merged:
                    next_states.add((advance(index, merged[:-1]), merged[-1]))
            else:
                joined = advance(advance(index, merged), current[1:-1])
                next_states.add((joined, current[-1]))
        states = next_states
    return any(advance(index, (pending,)) == len(wanted) for index, pending in states)


def _attach_slide_marked_content_layouts(pdf_document: Any) -> None:
    """Parse marked layouts with the marked-content stack carried across pages.

    Beamer can split a fragile code block across physical pages. TeX writes the
    opening BDC on the first page and its closing EMC on the last, while
    pdfplumber parses each page stream independently and drops the open MCID.
    Carry the native stack so continuation glyphs remain source-owned paint.
    """

    from pdfminer.pdfinterp import PDFPageInterpreter
    from pdfplumber.page import PDFPageAggregatorWithMarkedContent, PdfminerException
    from pdfplumber.utils import decode_text

    class CarriedMarkedContent(PDFPageAggregatorWithMarkedContent):
        def __init__(self, *args: Any, stack: list[tuple[str | None, int | None]], **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._marked_stack = stack
            self._sync_marked()

        def _sync_marked(self) -> None:
            if self._marked_stack:
                self.cur_tag, self.cur_mcid = self._marked_stack[-1]
            else:
                self.cur_tag, self.cur_mcid = None, None

        def begin_tag(self, tag: Any, props: Any = None) -> None:
            value = props["MCID"] if isinstance(props, dict) and "MCID" in props else None
            self._marked_stack.append((decode_text(tag.name), value if type(value) is int else None))
            self._sync_marked()

        def end_tag(self) -> None:
            if self._marked_stack:
                self._marked_stack.pop()
            self._sync_marked()

    stack: list[tuple[str | None, int | None]] = []
    for page in pdf_document.pages:
        if hasattr(page, "_layout"):
            continue
        device = CarriedMarkedContent(
            pdf_document.rsrcmgr,
            pageno=page.page_number,
            laparams=pdf_document.laparams,
            stack=stack,
        )
        interpreter = PDFPageInterpreter(pdf_document.rsrcmgr, device)
        try:
            interpreter.process_page(page.page_obj)
        except Exception as error:
            raise PdfminerException(error) from error
        page._layout = device.get_result()


def inspect_slide_source_paint(
    marked_pdf: bytes,
    rasters: tuple[bytes, ...],
    contract: SlideSourceContract,
    bindings: tuple[dict[str, Any], ...],
    *,
    deadline: float,
    source_images: dict[str, bytes] | None = None,
    probe: SlidePaintProbe | None = None,
    apply_probe: bool = False,
) -> dict[str, Any]:
    """Every marker needs exact source text or native shape/image paint and ink.

    A source/reference page equality alone cannot discharge this function.
    Tags originate only in the independently rebuilt marked source. All original
    source markers, native glyphs, image draws, clipping and page rasters count.
    """
    import pdfplumber
    from PIL import Image, ImageStat
    from pypdf import PdfReader

    preflight_pdf_streams(marked_pdf, deadline=deadline, max_objects=4_000_000)
    if len(marked_pdf) + sum(map(len, rasters)) > 256 * 1024 * 1024:
        raise ValueError("slide source paint exceeds original finite input bytes")
    by_mcid = {row["mcid"]: row for row in bindings}
    if len(by_mcid) != len(bindings) or len(bindings) > 10_000:
        raise ValueError("slide source paint marker inventory is ambiguous or unbounded")
    expected = {row.identity: row for row in contract.occurrences}
    if any(row["identity"] not in expected or row["ordinal"] != row["mcid"] for row in bindings):
        raise ValueError("slide source paint marker differs from original source")
    findings: list[dict[str, Any]] = []
    blockers = list(contract.blockers)
    observations = []
    native_images: dict[int, dict[str, tuple[tuple[int, int], str]]] = {}
    pdf_reader = PdfReader(BytesIO(marked_pdf), strict=True)
    for ordinal, pdf_page in enumerate(pdf_reader.pages, 1):
        records = {}
        for native_picture in pdf_page.images:
            if native_picture.image is None or native_picture.image.width * native_picture.image.height > 20_000_000:
                raise ValueError("native source image exceeds original full-pixel bound")
            native_pixels = native_picture.image.convert("RGBA")
            records[native_picture.name.rsplit(".", 1)[0]] = (
                native_pixels.size,
                hashlib.sha256(native_pixels.tobytes()).hexdigest(),
            )
        native_images[ordinal] = records
    totals: dict[int, dict[str, Any]] = {}
    glyph_lines: dict[int, list[str]] = {}
    object_count = 0
    with pdfplumber.open(BytesIO(marked_pdf)) as paint_document:
        if not paint_document.pages or len(paint_document.pages) > 500 or len(paint_document.pages) != len(rasters):
            raise ValueError("slide source paint requires every original page raster")
        _attach_slide_marked_content_layouts(paint_document)
        for ordinal, (page, data) in enumerate(zip(paint_document.pages, rasters, strict=True), 1):
            if time.monotonic() >= deadline:
                raise TimeoutError("slide source paint exhausted original deadline")
            with Image.open(BytesIO(data)) as raster:
                if raster.format != "PNG" or raster.width * raster.height > 60_000_000:
                    raise ValueError("slide source paint needs bounded original PNG pixels")
                if abs(raster.width - page.width * 150 / 72) > 2 or abs(raster.height - page.height * 150 / 72) > 2:
                    raise ValueError("slide source paint raster has a different native page/DPI")
                raster_pixels = raster.convert("RGB")
                local: dict[int, dict[str, list[Any]]] = {}
                for kind, objects in (
                    ("glyph", page.chars),
                    ("vector", [*page.lines, *page.rects, *page.curves]),
                    ("image", page.images),
                ):
                    object_count += len(objects)
                    if object_count > 4_000_000:
                        raise ValueError("slide source paint exceeded its original native object bound")
                    markers = (
                        probe.markers(ordinal, kind, objects, apply=apply_probe)
                        if probe is not None
                        else tuple(obj.get("mcid") for obj in objects)
                    )
                    for obj, mcid in zip(objects, markers, strict=True):
                        box = tuple(float(obj[k]) for k in ("x0", "top", "x1", "bottom"))
                        if not all(math.isfinite(v) for v in box):
                            raise ValueError("native projected object has nonfinite geometry")
                        if kind in {"glyph", "image"} and (
                            box[0] < -0.25
                            or box[1] < -0.25
                            or box[2] > page.width + 0.25
                            or box[3] > page.height + 0.25
                        ):
                            findings.append(
                                {"code": "slides.layout.crop", "page": ordinal, "kind": kind, "box_pt": list(box)}
                            )
                        if mcid is None:
                            # All native glyphs still undergo clipping, even
                            # page-number/navigation/theme-generated content.
                            continue
                        if (
                            type(mcid) is not int
                            or mcid not in by_mcid
                            or (not apply_probe and obj.get("tag") != "Span")
                        ):
                            raise ValueError("native slide source contains undeclared or non-source marker paint")
                        group = local.setdefault(mcid, {"glyph": [], "vector": [], "image": []})
                        group[kind].append(obj)
                page_rows = []
                for mcid, group in sorted(local.items()):
                    binding = by_mcid[mcid]
                    occurrence = expected[binding["identity"]]
                    aggregate = totals.setdefault(
                        mcid, {"tokens": [], "glyphs": 0, "vectors": 0, "images": 0, "pages": []}
                    )
                    glyph_text = ""
                    if group["glyph"]:
                        # XeTeX emits interword glue as a glyph advance. Preserve
                        # word boundaries from native glyph gaps for prose, code,
                        # references and citations alike.
                        glyph_text = pdfplumber.utils.extract_text(
                            group["glyph"], x_tolerance_ratio=0.20, use_text_flow=True
                        )
                    aggregate["tokens"].extend(text_tokens(glyph_text))
                    if glyph_text:
                        glyph_lines.setdefault(mcid, []).extend(glyph_text.splitlines())
                    for kind, plural in (("glyph", "glyphs"), ("vector", "vectors"), ("image", "images")):
                        aggregate[plural] += len(group[kind])
                    aggregate["pages"].append(ordinal)
                    for glyph in group["glyph"]:
                        if float(glyph["size"]) + 0.05 < occurrence.minimum_font_pt * (
                            0.3 if occurrence.kind == "math" else 1.0
                        ):
                            findings.append(
                                {
                                    "code": "slides.typography.font",
                                    "identity": occurrence.identity,
                                    "page": ordinal,
                                    "observed_pt": glyph["size"],
                                    "minimum_pt": occurrence.minimum_font_pt,
                                }
                            )
                    if (
                        occurrence.kind == "math"
                        and group["glyph"]
                        and max(float(g["size"]) for g in group["glyph"]) + 0.05 < occurrence.minimum_font_pt * 0.6
                    ):
                        findings.append(
                            {
                                "code": "slides.typography.font",
                                "identity": occurrence.identity,
                                "page": ordinal,
                                "minimum_base_math_pt": occurrence.minimum_font_pt * 0.6,
                            }
                        )
                    objects = [*group["glyph"], *group["vector"], *group["image"]]
                    if objects:
                        bounds = (
                            min(float(x["x0"]) for x in objects),
                            min(float(x["top"]) for x in objects),
                            max(float(x["x1"]) for x in objects),
                            max(float(x["bottom"]) for x in objects),
                        )
                        crop = raster_pixels.crop(
                            (
                                max(0, int(bounds[0] * 150 / 72) - 1),
                                max(0, int(bounds[1] * 150 / 72) - 1),
                                min(raster_pixels.width, math.ceil(bounds[2] * 150 / 72) + 1),
                                min(raster_pixels.height, math.ceil(bounds[3] * 150 / 72) + 1),
                            )
                        )
                        if not crop.width or not crop.height or max(ImageStat.Stat(crop).var) < 1.0:
                            findings.append(
                                {"code": "slides.visual.invisible", "identity": occurrence.identity, "page": ordinal}
                            )
                    if occurrence.kind == "image" and source_images and occurrence.target in source_images:
                        with Image.open(BytesIO(source_images[occurrence.target])) as source:
                            if source.width * source.height > 20_000_000:
                                raise ValueError("source image exceeds original full-pixel bound")
                            pixels_source = source.convert("RGBA")
                            source_identity = (pixels_source.size, hashlib.sha256(pixels_source.tobytes()).hexdigest())
                        if (
                            len(group["image"]) != 1
                            or native_images[ordinal].get(str(group["image"][0]["name"])) != source_identity
                        ):
                            findings.append(
                                {"code": "slides.source.image.pixels", "identity": occurrence.identity, "page": ordinal}
                            )
                    page_rows.append(
                        {
                            "identity": occurrence.identity,
                            "mcid": mcid,
                            "glyph_count": len(group["glyph"]),
                            "vector_count": len(group["vector"]),
                            "image_count": len(group["image"]),
                        }
                    )
                observations.append(
                    {
                        "page": ordinal,
                        "size_pt": [page.width, page.height],
                        "raster_sha256": hashlib.sha256(data).hexdigest(),
                        "source_paint": page_rows,
                    }
                )
    for mcid, binding in by_mcid.items():
        occurrence = expected[binding["identity"]]
        actual = totals.get(mcid)
        if actual is None:
            findings.append({"code": "slides.source.paint.missing", "identity": occurrence.identity})
            continue
        if occurrence.kind in {"text", "code", "reference"} and not _wrapped_subsequence(
            occurrence.tokens, glyph_lines.get(mcid, [])
        ):
            findings.append({"code": "slides.source.text", "identity": occurrence.identity})
        if occurrence.kind == "image":
            if actual["images"] != 1:
                findings.append({"code": "slides.source.image.draw", "identity": occurrence.identity})
            if source_images is None or occurrence.target not in source_images:
                blockers.append(f"{occurrence.identity}: exact original source image pixel witness required")
    with pdfplumber.open(BytesIO(marked_pdf)) as link_document:
        links = {str(item.get("uri", "")) for page in link_document.pages for item in page.hyperlinks}
    for occurrence in contract.occurrences:
        if (
            occurrence.kind == "link"
            and occurrence.target.startswith(("https://", "http://"))
            and occurrence.target not in links
        ):
            findings.append({"code": "slides.source.link.target", "identity": occurrence.identity})
    return {
        "schema_version": "template-native-slide-source-paint-v1",
        "contract": contract.record(),
        "pages": observations,
        "occurrences": [{"identity": by_mcid[k]["identity"], **v} for k, v in sorted(totals.items())],
        "findings": findings,
        "blockers": blockers,
        "status": "fail" if findings else "blocked" if blockers else "pass",
    }


def inspect_manuscript_slide_reference(
    candidate_pdf: bytes,
    candidate_rasters: tuple[bytes, ...],
    reference_pdf: bytes,
    reference_rasters: tuple[bytes, ...],
    marked_pdf: bytes,
    marked_rasters: tuple[bytes, ...],
    contract: SlideSourceContract,
    bindings: tuple[dict[str, Any], ...],
    *,
    deadline: float,
    source_images: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    """Conjunctive complete source paint, instrumentation and candidate acceptance."""
    from infrastructure.reporting.native_office_reference_visual import inspect_office_reference_projection

    if len(marked_pdf) + len(reference_pdf) > 128 * 1024 * 1024:
        raise ValueError("slide source and probe PDFs exceed their finite budget")
    if sum(map(len, (*marked_rasters, *reference_rasters))) > 256 * 1024 * 1024:
        raise ValueError("slide source and probe rasters exceed their finite budget")
    probe = SlidePaintProbe() if contract.profile == "archive" else None
    source = inspect_slide_source_paint(
        marked_pdf, marked_rasters, contract, bindings, deadline=deadline, source_images=source_images, probe=probe
    )
    if probe is None:
        noninterference = inspect_pdf_reference_parity(
            marked_pdf, reference_pdf, marked_rasters, reference_rasters, deadline=deadline
        )
    else:
        from infrastructure.core.pipeline.fingerprints import canonical_digest

        # Independently re-check every glyph, asset and ink region at its
        # actual unmarked coordinates. Only the MCID ordinals cross this join.
        noninterference = {
            "schema_version": "template-native-slide-paint-probe-v1",
            "status": source["status"],
            "findings": source["findings"],
            "pages": source["pages"],
        }
        source = inspect_slide_source_paint(
            reference_pdf,
            reference_rasters,
            contract,
            bindings,
            deadline=deadline,
            source_images=source_images,
            probe=probe,
            apply_probe=True,
        )
        if probe.rows or any(
            row["source_paint"] != actual["source_paint"] or row["size_pt"] != actual["size_pt"]
            for row, actual in zip(noninterference["pages"], source["pages"], strict=True)
        ):
            raise ValueError("slide source probe failed to cover every original native page")
        # The full ordered occurrence ledger is already retained under source
        # paint. Record its binding and both raster identities once per page.
        noninterference["pages"] = [
            {
                "page": row["page"],
                "size_pt": row["size_pt"],
                "probe_raster_sha256": row["raster_sha256"],
                "source_raster_sha256": actual["raster_sha256"],
                "paint_sha256": canonical_digest(row["source_paint"]),
            }
            for row, actual in zip(noninterference["pages"], source["pages"], strict=True)
        ]
    # This exact comparison keeps physical positions, every decoded image,
    # every link and every page pixel. Probe drift never reaches the candidate.
    native = inspect_office_reference_projection(
        reference_pdf, reference_rasters, candidate_pdf, candidate_rasters, deadline=deadline
    )
    bind_slide_destinations(native, reference_pdf, candidate_pdf, deadline=deadline)
    findings = [*source["findings"], *noninterference["findings"], *native["findings"]]
    blockers = list(source["blockers"])
    return {
        "schema_version": "template-native-manuscript-slide-acceptance-v1",
        "source_paint": source,
        "instrumentation_noninterference": noninterference,
        "native_parity": native,
        "findings": findings,
        "blockers": blockers,
        "status": "fail" if findings else "blocked" if blockers else "pass",
    }
