"""Bind typed Pandoc references to the exact compiled TeX labels and native destinations."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.rendering._slides_crossref import _read_brace_group, tex_prose_content

_PREFIX = {"fig": {"fig."}, "tbl": {"table", "tbl."}, "sec": {"sec."}, "eq": {"eq."}, "lst": {"lst."}}
_KEY = r"(?:sec|fig|tbl|eq|lst):[A-Za-z0-9_:.+-]+"
_REFERENCE = re.compile(r"(?<![\w.])([A-Za-z]+\.?)~\\ref\{(" + _KEY + r")\}")
_DECLARATION = re.compile(r"\\label\{(" + _KEY + r")\}")
_AUX = re.compile(r"^\\newlabel\{(" + _KEY + r")\}")
_NUMBER = re.compile(r"(?:[A-Z]|[0-9]+)(?:\.[0-9]+)*")


def _label(line: str, start: int) -> tuple[str, str] | None:
    """Accept a complete hyperref five-group record, including balanced caption fields."""
    outer = _read_brace_group(line, start)
    if not outer or line[outer[1] :].strip():
        return None
    fields = []
    index = 0
    for _ in range(5):
        group = _read_brace_group(outer[0], index)
        if group is None:
            return None
        value, index = group
        fields.append(value)
    number, _, _, destination, _ = fields
    if index != len(outer[0]) or not _NUMBER.fullmatch(number) or not re.fullmatch(r"[A-Za-z0-9_:.+-]+", destination):
        return None
    return number, destination


def compiled_crossref_labels(
    citation: dict[str, Any], tex: bytes, auxiliary: bytes, *, deadline: float
) -> dict[str, dict[str, str]]:
    """Require typed Source, an actual filter output and unique compiled number and link.

    A prefix is never a declaration. Mixed groups, citation notes, unresolved,
    ambiguous or dynamic labels retain their individual unsupported obligation.
    """
    remaining(deadline)
    keys = set(citation["inputs"]["crossref_keys"])
    by_key: dict[str, list[str]] = defaultdict(list)
    for row in citation["nonvisible"]:
        remaining(deadline)
        if row["kind"] != "declared-crossref":
            continue
        members = row["original"]["c"][0]
        if len(members) != 1:
            continue
        member = members[0]
        key = member["citationId"]
        if (
            key in keys
            and member["citationMode"]["t"] in {"NormalCitation", "AuthorInText"}
            and not member["citationPrefix"]
            and not member["citationSuffix"]
        ):
            by_key[key].append(row["path"])
    prose = tex_prose_content(tex.decode())
    declarations = Counter(_DECLARATION.findall(prose))
    references: dict[str, list[str]] = defaultdict(list)
    for prefix, key in _REFERENCE.findall(prose):
        references[key].append(prefix)
    compiled: dict[str, list[tuple[str, str] | None]] = defaultdict(list)
    for line in auxiliary.decode().splitlines():
        remaining(deadline)
        match = _AUX.match(line)
        if match and match[1] in by_key:
            compiled[match[1]].append(_label(line, match.end()))
    result = {}
    for key, paths in by_key.items():
        remaining(deadline)
        if declarations[key] != 1 or len(compiled[key]) != 1 or len(references[key]) != len(paths):
            continue
        label = compiled[key][0]
        if label is None:
            continue
        number, destination = label
        for path, prefix in zip(paths, references[key], strict=True):
            if prefix.casefold() not in _PREFIX[key.partition(":")[0]]:
                continue
            if path in result:
                raise ValueError("whole PDF cross-reference path repeats")
            result[path] = {"key": key, "prefix": prefix, "number": number, "destination": destination}
    return result


def whole_crossref_labels(
    reference: dict[str, Any] | None, citation: dict[str, Any] | None, reader: Any, *, deadline: float
) -> dict[str, dict[str, str]]:
    """The enclosing original/current admission binds these inputs to a genuine compile."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    if (
        reference is None
        or citation is None
        or not any(row["kind"] == "declared-crossref" for row in citation["nonvisible"])
    ):
        return {}
    return compiled_crossref_labels(
        citation,
        _file(reference["projection"]["source_tex"], reader).content,
        _file(reference["references"]["uninstrumented"]["aux"], reader).content,
        deadline=deadline,
    )


def destination_observation(
    document: Any, data: dict[str, Any], pages: dict[int, int], cache: dict[bytes, dict[str, Any] | None]
) -> dict[str, Any] | None:
    """Resolve a genuine named GoTo to its actual page and location, independent of object ids."""
    action = data.get("A", {})
    if (
        getattr(data.get("Subtype"), "name", None) != "Link"
        or not isinstance(action, dict)
        or "Dest" in data
        and "A" in data
        or type(data.get("F", 0)) is not int
        or data.get("F", 0) & (1 | 2 | 32 | 256)
    ):
        return None
    action_name = getattr(action.get("S"), "name", None) if action else None
    if action_name == "GoToR":
        # Relative \href targets become remote-file actions. Record their exact
        # ASCII target path; it is never opened.
        target = action.get("F")
        if not isinstance(target, bytes) or not target or not target.isascii() or any(byte == 0 for byte in target):
            return None
        return {"uri": target.decode("ascii")}
    raw = data.get("Dest") if not action else action.get("D") if action_name == "GoTo" else None
    if not isinstance(raw, bytes) or not raw or not raw.isascii():
        return None
    return named_destination(document, raw, pages, cache)


def named_destination(
    document: Any, raw: bytes, pages: dict[int, int], cache: dict[bytes, dict[str, Any] | None]
) -> dict[str, Any] | None:
    """Resolve one admitted GoTo name or auxiliary page label to a physical PDF page."""
    from pdfminer.pdfdocument import PDFDestinationNotFound
    from pdfminer.pdfparser import PDFParser
    from pdfminer.pdftypes import resolve1

    if raw in cache:
        return cache[raw]
    cache[raw] = None
    try:
        dest = resolve1(document.doc.get_dest(raw))
    except PDFDestinationNotFound:
        return None
    if isinstance(dest, dict):
        dest = resolve1(dest.get("D"))
    if not isinstance(dest, list) or len(dest) != 5 or getattr(dest[1], "name", None) != "XYZ":
        return None
    object_id = getattr(dest[0], "objid", None)
    if type(object_id) is not int:
        return None
    page = pages.get(object_id)
    # PDFStreamParser leaves null operands in compressed object streams
    # as keyword tokens. The equivalent uncompressed parser returns None.
    xyz = [None if value is PDFParser.KEYWORD_NULL else value for value in dest[2:]]
    if not page or any(n is not None and (type(n) not in (float, int) or not math.isfinite(n)) for n in xyz):
        return None
    result = {"uri": "#" + raw.decode("ascii"), "target_page": page, "target_xyz": xyz}
    cache[raw] = result
    return result
