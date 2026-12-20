"""Compare actual internal slide jumps independently of PDF object numbers."""

from __future__ import annotations

import math
from io import BytesIO
from itertools import islice
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining

_VIEW_ARITY = {"XYZ": 3, "Fit": 0, "FitH": 1, "FitV": 1, "FitR": 4, "FitB": 0, "FitBH": 1, "FitBV": 1}


def _geometry(values: Any, *, nullable: bool = False) -> list[int | float | None]:
    from pdfminer.pdfparser import PDFParser
    from pdfminer.pdftypes import resolve1

    if not isinstance(values, list):
        raise ValueError("slide link geometry must be an array")
    result: list[int | float | None] = []
    for item in values:
        value = resolve1(item)
        # Compressed PDF object streams can retain null as a keyword.
        if nullable and (value is None or value is PDFParser.KEYWORD_NULL):
            result.append(None)
        elif type(value) in (int, float) and math.isfinite(value):
            result.append(value)
        else:
            raise ValueError("slide link geometry is missing or nonfinite")
    return result


def _destination(document: Any, target: Any, pages: dict[int, int]) -> tuple[Any, ...]:
    from pdfminer.pdfdocument import PDFDestinationNotFound
    from pdfminer.pdftypes import resolve1
    from pdfminer.psparser import PSLiteral

    name = None
    if isinstance(target, (bytes, PSLiteral)):
        # A string uses the names tree. A PDF name addresses the legacy
        # /Dests dictionary. Preserve the literal identity as well as its view.
        try:
            if isinstance(target, bytes):
                name = ("string", target.hex())
                target = resolve1(document.get_dest(target))
            else:
                literal = target.name
                if not isinstance(literal, str):
                    raise ValueError("slide link has a malformed destination name")
                name = ("name", literal)
                target = resolve1(resolve1(document.catalog["Dests"])[literal])
        except (KeyError, PDFDestinationNotFound) as error:
            raise ValueError("slide link has an unresolved named destination") from error
        if isinstance(target, dict):
            target = resolve1(target.get("D"))
    if not isinstance(target, list) or len(target) < 2:
        raise ValueError("slide link has no explicit target page and view")
    page_id = getattr(target[0], "objid", None)
    view = getattr(resolve1(target[1]), "name", None)
    if type(page_id) is not int or page_id not in pages:
        raise ValueError("slide link targets an unknown page")
    if not isinstance(view, str) or _VIEW_ARITY.get(view) != len(target) - 2:
        raise ValueError("slide link has a malformed destination view")
    return name, pages[page_id], view, _geometry(target[2:], nullable=view != "FitR")


def _project(pdf: bytes, *, deadline: float) -> list[dict[str, Any]]:
    """Read only annotations after native_page_projection's stream and byte preflight."""
    from pdfminer.pdfdocument import PDFDocument
    from pdfminer.pdfpage import PDFPage
    from pdfminer.pdfparser import PDFParser
    from pdfminer.pdftypes import resolve1
    from infrastructure.reporting.native_office_reference_visual import MAX_OBJECTS, MAX_PAGES

    remaining(deadline)
    document = PDFDocument(PDFParser(BytesIO(pdf)))
    pages = list(islice(PDFPage.create_pages(document), MAX_PAGES + 1))
    if not 0 < len(pages) <= MAX_PAGES:
        raise ValueError("slide link pages exceed their finite budget")
    page_ids: dict[int, int] = {}
    for number, page in enumerate(pages, 1):
        page_id = page.pageid
        if type(page_id) is not int or page_id in page_ids:
            raise ValueError("slide link pages have missing or ambiguous identities")
        page_ids[page_id] = number
    result: list[dict[str, Any]] = []
    count = 0
    for page in pages:
        remaining(deadline)
        links: list[tuple[Any, ...]] = []
        annotations = resolve1(page.annots) if page.annots is not None else []
        if not isinstance(annotations, list) or len(annotations) + count > MAX_OBJECTS:
            raise ValueError("slide link annotation array is invalid or unbounded")
        count += len(annotations)
        for index, annotation in enumerate(annotations):
            remaining(deadline)
            data = resolve1(annotation)
            if not isinstance(data, dict) or getattr(resolve1(data.get("Subtype")), "name", None) != "Link":
                continue
            action = resolve1(data.get("A", {}))
            if not isinstance(action, dict) or ("Dest" in data and "A" in data):
                raise ValueError("slide link has ambiguous actions")
            if "Dest" in data:
                kind, target = "Dest", data["Dest"]
            elif getattr(resolve1(action.get("S")), "name", None) == "GoTo":
                kind, target = "GoTo", action.get("D")
            else:
                continue
            flags = resolve1(data.get("F", 0))
            box = _geometry(resolve1(data.get("Rect")))
            points = _geometry(resolve1(data.get("QuadPoints", [])))
            if type(flags) is not int or len(box) != 4 or len(points) % 8 or "Next" in action or "AA" in data:
                raise ValueError("slide internal link has unsupported flags, coordinates or actions")
            links.append((index, kind, flags, box, points, _destination(document, resolve1(target), page_ids)))
        result.append({"count": len(links), "sha256": canonical_digest(links)})
    remaining(deadline)
    return result


def bind_slide_destinations(native: dict[str, Any], reference: bytes, candidate: bytes, *, deadline: float) -> None:
    """Extend only the slide evidence with ordered source and actual candidate destinations."""
    for key, pdf in (("reference_pages", reference), ("candidate_pages", candidate)):
        for page, links in zip(native[key], _project(pdf, deadline=deadline), strict=True):
            page["internal_links"] = links
    for source, actual in zip(native["reference_pages"], native["candidate_pages"]):
        if source["internal_links"] != actual["internal_links"]:
            native["status"] = "failed"
            native["findings"].append({"code": "slides.reference.internal_link", "page": source["page"]})
