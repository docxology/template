"""Bind the original Markdown glossary to numbered native PDF destinations."""

from __future__ import annotations

import re
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.rendering._slides_crossref import tex_prose_content

_LINK = re.compile(r"\\hyperref\[(gl:[a-z]+)\]\{\\textbf\{([a-z]+)\}\}")
_HEADING = re.compile(r"\\subsection\{([A-Z][a-z]+)\}\\label\{(gl:[a-z]+)\}")
_LABEL = re.compile(
    r"\\newlabel\{(gl:[a-z]+)\}\{\{([0-9]+\.[0-9]+)\}\{([1-9][0-9]*)\}"
    r"\{([A-Z][a-z]+)\}\{(subsection\.[0-9]+\.[0-9]+)\}\{\}\}"
)


def whole_glossary_inputs(
    reference: dict[str, Any] | None, ast: bytes, reader: Any, *, deadline: float
) -> tuple[bytes, bytes] | None:
    """Reuse the genuine compiler inputs on both original admission and fresh replay."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    remaining(deadline)
    if reference is None or b"#gl:" not in ast:
        return None
    return (
        _file(reference["projection"]["source_tex"], reader).content,
        _file(reference["references"]["uninstrumented"]["aux"], reader).content,
    )


def bind_glossary_links(
    blocks: list[dict[str, Any]], occurrences: list[dict[str, Any]], tex: bytes, auxiliary: bytes
) -> None:
    """Admit only a complete ordered 1:1 Source → TeX → AUX roster.

    A missing declaration, unsupported label, duplicate or malformed operand
    leaves the ordinary unresolved internal-link obligation in place.
    """
    links = []
    operands = []
    for row in occurrences:
        if row["kind"] != "Link":
            continue
        attributes, body, target = row["content"]
        if not target[0].startswith("#gl:"):
            continue
        key = target[0][1:]
        term = key[3:]
        if attributes != ["", [], []] or target != ["#" + key, ""] or not re.fullmatch("[a-z]+", term):
            return
        for word in (term, term + "s"):
            if body == [{"t": "Strong", "c": [{"t": "Str", "c": word}]}]:
                operands.append((key, word))
                links.append(row)
                break
        else:
            return
    if not links:
        return
    headers = {}
    for index, block in enumerate(blocks):
        if block["t"] != "Header":
            continue
        level, attributes, body = block["c"]
        key = attributes[0]
        if not key.startswith("gl:"):
            continue
        title = key[3:].capitalize()
        if (
            level != 2
            or attributes != [key, [], []]
            or key in headers
            or not re.fullmatch("gl:[a-z]+", key)
            or body != [{"t": "Str", "c": title}]
        ):
            return
        headers[key] = (title, f"blocks/{index}/c/2/text/0")
    prose = tex_prose_content(tex.decode())
    if (
        _LINK.findall(prose) != operands
        or prose.count(r"\hyperref[gl:") != len(operands)
        or _HEADING.findall(prose) != [(title, key) for key, (title, _) in headers.items()]
        or prose.count(r"\label{gl:") != len(headers)
    ):
        return
    labels = {}
    destinations = set()
    for line in auxiliary.decode().splitlines():
        line = line.strip()
        if not line.startswith(r"\newlabel{gl:") or re.match(r"\\newlabel\{gl:[a-z]+@cref\}", line):
            continue
        match = _LABEL.fullmatch(line)
        if match is None:
            return
        key, number, folio, title, destination = match.groups()
        if (
            key not in headers
            or key in labels
            or title != headers[key][0]
            or destination != "subsection." + number
            or destination in destinations
        ):
            return
        labels[key] = {
            "key": key,
            "number": number,
            "folio": folio,
            "destination": destination,
            "heading": headers[key][1],
            "title": title,
        }
        destinations.add(destination)
    if list(labels) == list(headers) and all(key in labels for key, _ in operands):
        for row, (key, word) in zip(links, operands, strict=True):
            row["glossary"] = {**labels[key], "word": word}


def exact_link_boxes(words: list[dict[str, Any]], annotations: list[dict[str, Any]]) -> bool:
    """Require each segment's own tight annotation, even across a hyphenated wrap."""
    if len(words) != len(annotations):
        return False
    for word, annotation in zip(words, annotations, strict=True):
        left, top, right, bottom = word["box_pt"]
        x0, y0, x1, y1 = annotation["box_pt"]
        if abs(x0 - left) > 1.5 or abs(x1 - right) > 1.5 or max(abs(y0 - top), abs(y1 - bottom)) > 0.5 * (bottom - top):
            return False
    return True


def observed_heading(
    label: dict[str, str],
    pages: list[dict[str, Any]],
    index: tuple[dict[str, dict[str, Any]], dict[int, dict[str, Any]]],
    annotation: dict[str, Any],
) -> dict[str, Any] | None:
    """Require the exact numbered Source heading under the real GoTo destination.

    The printed AUX folio can differ from the PDF page index due to a cover.
    A separate page.N destination resolves that relation in each document.
    """
    matches, words = index
    match = matches.get(label["heading"])
    if not match or "numbered_heading" not in match or len(match["word_indices"]) != 1:
        return None
    native = match["numbered_heading"]
    title_index = match["word_indices"][0]
    number_index = native["number_index"]
    title, number = words.get(title_index), words.get(number_index)
    if (
        native["number"] != label["number"]
        or native["title"] != label["title"]
        or title_index != number_index + 1
        or not title
        or not number
        or "roi_px" not in title
        or "roi_px" not in number
        or title["fonts"] != number["fonts"]
        or title["min_font_pt"] != number["min_font_pt"]
        or title["page"] != number["page"]
        or title["page"] != annotation.get("target_page")
    ):
        return None
    page = pages[title["page"] - 1]
    if page.get("glossary_folios") != [label["folio"]]:
        return None
    left, top, right, bottom = number["box_pt"]
    x, y, zoom = annotation["target_xyz"]
    # The XeLaTeX anchor is at the left edge of the heading's number,
    # at most one line of heading leading above the printed baseline box.
    if (
        not isinstance(x, (float, int))
        or not isinstance(y, (float, int))
        or zoom is not None
        or abs(left - x) > 1
        or not -0.1 <= top - (page["media_box_pt"][3] - y) <= bottom - top + 1
        or not 0 < title["box_pt"][0] - right < 2 * (bottom - top)
        or abs(title["box_pt"][1] - top) > 0.1
        or abs(title["box_pt"][3] - bottom) > 0.1
    ):
        return None
    return {"heading": label["heading"], "page": title["page"], "number": number_index, "title": title_index}
