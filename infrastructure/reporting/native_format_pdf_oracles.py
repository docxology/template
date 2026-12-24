"""Actual PDF text, glyph geometry and localized raster observations.

The supported claim is ordered text presence and bounded visibility of word
regions and numeric glyphs. Mathematical projection, full layout and domain
visual fidelity remain separate blocked obligations.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
import unicodedata
from importlib.metadata import version
from io import BytesIO
from typing import Any, cast

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_pdf_reference_parity import font_identity
from infrastructure.reporting.native_pdf_numeric_glyphs import missing_numeric_glyph, numeric_glyph_indices
from infrastructure.reporting.native_pdf_script_glyphs import Script, measured_tokens, measured_words
from infrastructure.reporting.native_format_content_contracts import (
    ContentBlock,
    NativeContentContract,
    content_contract_from_bytes,
    text_tokens,
)

PDF_ORACLE_SCHEMA = "template-native-pdf-content-observation-v1"
PDF_CONTROL_SCHEMA = "template-native-pdf-valid-control-v2"
PDF_POLICY: dict[str, Any] = {
    "schema_version": PDF_ORACLE_SCHEMA,
    "dpi": 150,
    "min_supported_font_pt": 9.0,
    # Authored \footnotesize tables render at 7.97 pt. They are structural
    # table cells, not body prose, so they get their own floor.
    "min_table_font_pt": 7.5,
    "crop_tolerance_pt": 0.5,
    "min_word_luminance_range": 32,
    "min_word_ink_fraction": 0.005,
    "numeric_horizontal_inset": 0.2,
    "max_pages": 500,
    "max_words": 250_000,
    "max_chars": 2_000_000,
    "max_page_pixels": 60_000_000,
    "max_raster_bytes": 256 * 1024 * 1024,
    "assurance": "ordered supported text with glyph bounds and localized word and numeric glyph ink",
}
CONTROL_SOURCE = b"# Invented public measurement\n\nMeasured offset -3.25 mV.\n"
PDF_CONTROL_CODES: dict[str, str | None] = {
    "baseline": None,
    "changed-number": "pdf.content.missing",
    "clipped-text": "pdf.layout.crop",
    "tiny-text": "pdf.layout.font",
    "opaque-overlay": "pdf.visual.invisible",
}


def _budget(deadline: float) -> None:
    if type(deadline) not in {int, float} or not math.isfinite(deadline) or time.monotonic() >= deadline:
        raise TimeoutError("PDF content/geometry observer exhausted its finite deadline")


def _font_floor_violates(word: dict[str, Any], *, floor: float | None = None) -> bool:
    """Apply the requested floor to the base glyph size, not a superscript minimum."""
    if floor is None:
        floor = PDF_POLICY["min_supported_font_pt"]
    return bool(word["max_font_pt"] < floor)


_PDF_SOURCE_CHAR_TABLE = str.maketrans(
    {
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "★": "*",
        "×": "✗",
        "⋅": "·",
        "¹": "1",
        "²": "2",
        "³": "3",
        "𝛼": "α",
        "𝛽": "β",
        "𝛾": "γ",
    }
)


def _norm_match_tokens(values: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    return tuple(tok.translate(_PDF_SOURCE_CHAR_TABLE) for tok in values)


def _finite_box(value: dict[str, Any], *, allow_zero_width: bool = False) -> tuple[float, float, float, float]:
    box = tuple(float(value[key]) for key in ("x0", "top", "x1", "bottom"))
    width_invalid = box[0] > box[2] if allow_zero_width else box[0] >= box[2]
    if not all(math.isfinite(number) for number in box) or width_invalid or box[1] >= box[3]:
        raise ValueError("actual PDF glyph/word geometry is not finite and positive")
    return box  # type: ignore[return-value]


def _consecutive_cell_runs(left: ContentBlock, right: ContentBlock) -> bool:
    """Only consecutive literal runs within the exact same paragraph can share an inward edge."""
    parent, separator, ordinal = left.id.rpartition("/text/")
    return (
        left.kind == right.kind
        and bool(separator)
        and ordinal.isdecimal()
        and right.id == f"{parent}/text/{int(ordinal) + 1}"
    )


def _parenthesized_inline_gap(left: ContentBlock, right: ContentBlock) -> bool:
    """Match parentheses enclosing inline math or a citation in one table paragraph."""
    return _consecutive_cell_runs(left, right) and left.tokens[-1:] == ("(",) and right.tokens[:1] == (")",)


def _span(
    tokens: tuple[str, ...],
    owners: list[int],
    expected: tuple[str, ...],
    start: int,
    deadline: float,
    *,
    exclude_words: frozenset[int] | set[int] = frozenset(),
) -> int | None:
    if not expected:
        raise ValueError("native source block has no tokens")
    for index in range(start, len(tokens) - len(expected) + 1):
        if index % 1024 == 0:
            _budget(deadline)
        if tokens[index : index + len(expected)] == expected and exclude_words.isdisjoint(
            owners[index : index + len(expected)]
        ):
            return index
    return None


def _match_across_page_break(
    tokens: tuple[str, ...],
    owners: list[int],
    words: list[dict[str, Any]],
    expected: tuple[str, ...],
    start: int,
    deadline: float,
    *,
    exclude_words: frozenset[int] | set[int] = frozenset(),
) -> tuple[int, list[int]] | None:
    if len(expected) < 6:
        return None
    # A folio can interrupt a paragraph immediately before its final token, so
    # the recovery suffix may be one token long. Try the longest contiguous
    # prefix first and keep the candidate whose continuation is nearest: a
    # punctuation-only prefix (".") also occurs at earlier citation ends, and
    # the nearest next page's continuation is the actual paragraph break.
    best: tuple[int, list[int]] | None = None
    best_gap: int | None = None
    for prefix_length in range(min(4, len(expected) // 2), 0, -1):
        prefix = expected[:prefix_length]
        p_start = _span(tokens, owners, prefix, start, deadline, exclude_words=exclude_words)
        while p_start is not None:
            split_k = prefix_length
            while (
                split_k < len(expected) - 1
                and p_start + split_k < len(tokens)
                and tokens[p_start + split_k] == expected[split_k]
            ):
                split_k += 1
            suffix = expected[split_k:]
            s_start = _span(tokens, owners, suffix, p_start + split_k, deadline, exclude_words=exclude_words)
            if s_start is not None:
                gap = s_start - (p_start + split_k)
                if (
                    gap <= 180
                    and exclude_words.isdisjoint(owners[p_start : p_start + split_k])
                    and words[owners[s_start]]["page"] > words[owners[p_start + split_k - 1]]["page"]
                    and (best_gap is None or gap < best_gap)
                ):
                    best = (p_start, owners[p_start : p_start + split_k] + owners[s_start : s_start + len(suffix)])
                    best_gap = gap
            p_start = _span(tokens, owners, prefix, p_start + 1, deadline, exclude_words=exclude_words)
    return best


def _match_joined_fragment(
    tokens: tuple[str, ...],
    owners: list[int],
    words: list[dict[str, Any]],
    expected: tuple[str, ...],
    start: int,
    deadline: float,
    *,
    exclude_words: frozenset[int] | set[int] = frozenset(),
) -> tuple[int, list[int], int] | None:
    """Recover one word split at a line end without a literal hyphen.

    The fallback is deliberately narrow: the fragment must follow at least one
    already matched token, complete exactly one extracted word with the next
    word on a new line in the same font, and reproduce the expected token
    stream. Ordinary line starts therefore cannot be concatenated.
    """
    if len(expected) < 2:
        return None
    for p_start in range(start, len(tokens) - len(expected) + 1):
        if p_start % 1024 == 0:
            _budget(deadline)
        if tokens[p_start] != expected[0]:
            continue
        k = 0
        pos = p_start
        while pos < len(tokens) and k < len(expected) and tokens[pos] == expected[k]:
            pos += 1
            k += 1
        if k == 0 or k >= len(expected) or pos >= len(tokens):
            continue
        if not expected[k].startswith(tokens[pos]) or expected[k] == tokens[pos]:
            continue
        word_index = owners[pos]
        next_index = word_index + 1
        if next_index >= len(words) or pos + 1 >= len(tokens) or owners[pos + 1] != next_index:
            continue
        previous, following = words[word_index], words[next_index]
        if (
            previous["page"] != following["page"]
            or following["box"][1] <= previous["box"][3]
            or following["box"][0] > previous["box"][0]
            or previous["fonts"] != following["fonts"]
            or abs(previous["min_font_pt"] - following["min_font_pt"]) > 0.01
        ):
            continue
        previous_tokens = previous["tokens"]
        following_tokens = following["tokens"]
        # The fragment is the *last* token of the previous word: a word may
        # itself contain punctuation/hyphens ("re-pro" -> ("re", "-", "pro")).
        if not previous_tokens or previous_tokens[-1] != tokens[pos] or not following_tokens:
            continue
        after = pos + 1 + len(following_tokens)
        if owners[pos + 1 : after] != [next_index] * len(following_tokens):
            continue
        # Only the unmatched tail continues into the next word; the word's
        # earlier tokens were already matched above.
        merged = text_tokens(tokens[pos] + following["text"])
        if expected[k : k + len(merged)] != merged:
            continue
        remainder = len(expected) - k - len(merged)
        if tuple(tokens[after : after + remainder]) != expected[k + len(merged) :]:
            continue
        if not exclude_words.isdisjoint(owners[p_start : after + remainder]):
            continue
        # Keep one owner per expected token. The final merged token is the
        # glyph run that continues on the new line, so it carries the
        # continuation word's geometry; this keeps a multi-line cell's box on
        # the bottom line instead of the first fragment's line.
        merged_owners = [word_index] * (len(merged) - 1) + [next_index]
        token_words = owners[p_start:pos] + merged_owners + owners[after : after + remainder]
        return p_start, token_words, after + remainder
    return None


def _token_boxes(glyphs: list[dict[str, Any]], tokens: tuple[str, ...]) -> list[list[float]]:
    """Preserve exact token geometry when a PDF word includes more than one Source role."""
    if len(tokens) < 2:
        return []
    boxes = []
    index = 0
    for token in tokens:
        start = index
        merged = ""
        while index < len(glyphs) and len(merged) < len(token):
            merged += "".join(text_tokens(str(glyphs[index]["text"])))
            index += 1
        if merged != token:
            return []
        selected = glyphs[start:index]
        boxes.append(
            [
                min(row["x0"] for row in selected),
                min(row["top"] for row in selected),
                max(row["x1"] for row in selected),
                max(row["bottom"] for row in selected),
            ]
        )
    return boxes if index == len(glyphs) else []


def inspect_pdf_content(
    pdf_bytes: bytes,
    raster_bytes: tuple[bytes, ...],
    contract: NativeContentContract,
    *,
    deadline: float,
    caption_pages: dict[str, int] | None = None,
    glossary_folios: frozenset[str] = frozenset(),
    scripts: frozenset[Script] = frozenset(),
    note_contract: NativeContentContract | None = None,
) -> dict[str, Any]:
    """Observe original parsed glyphs and actual admitted 150-dpi page pixels.

    Parser/tool exceptions are failures of the observer, never scientific or
    visual negative-control success. Source and policy limits remain explicit.
    """
    import pdfplumber
    from PIL import Image

    _budget(deadline)
    if sum(len(item) for item in raster_bytes) > PDF_POLICY["max_raster_bytes"]:
        raise ValueError("PDF localized observer exceeds its raster-byte budget")
    words: list[dict[str, Any]] = []
    page_rows: list[dict[str, Any]] = []
    page_words: list[range] = []
    links: list[dict[str, Any]] = []
    blockers = list(contract.blockers)
    chars_total = 0
    from infrastructure.reporting.native_pdf_annotations import page_identities, page_links
    from infrastructure.reporting.native_pdf_crossref_roles import named_destination
    from infrastructure.reporting.native_pdf_horizontal_rules import measured_rules, painted_rules

    destination_cache: dict[bytes, dict[str, Any] | None] = {}
    with pdfplumber.open(BytesIO(pdf_bytes)) as document:
        if (
            not document.pages
            or len(document.pages) > PDF_POLICY["max_pages"]
            or len(raster_bytes) != len(document.pages)
        ):
            raise ValueError("PDF content observer requires a bounded complete page/raster set")
        page_ids = page_identities(document)
        for page_number, page in enumerate(document.pages, 1):
            _budget(deadline)
            chars_total += len(page.chars)
            if chars_total > PDF_POLICY["max_chars"]:
                raise ValueError("PDF content observer exceeds its glyph budget")
            media = tuple(float(item) for item in page.mediabox)
            crop = tuple(float(item) for item in page.cropbox)
            if any(not math.isfinite(item) for item in (*media, *crop)):
                raise ValueError("PDF page/crop geometry is not finite")
            supported_geometry = page.rotation == 0 and media[:2] == (0.0, 0.0)
            if not supported_geometry:
                blockers.append(f"page {page_number}: rotated/nonzero-origin geometry projection unsupported")
            links.extend(page_links(document, page, page_ids, destination_cache, deadline=deadline))
            if len(links) > PDF_POLICY["max_words"]:
                raise ValueError("PDF native link annotations exceed their finite complete budget")
            extracted = page.extract_words(
                use_text_flow=True, expand_ligatures=False, return_chars=True, x_tolerance=1.4
            )
            if scripts:
                extracted = measured_words(extracted, scripts)
            first_word = len(words)
            for word in extracted:
                if word["text"] and all(unicodedata.category(ch) == "Mn" for ch in word["text"]):
                    continue
                box = _finite_box(word)
                glyphs = word.get("chars")
                if not isinstance(glyphs, list) or not glyphs:
                    raise ValueError("PDF word observer omitted actual glyph identities")
                sizes = [float(glyph["size"]) for glyph in glyphs]
                if not all(math.isfinite(size) and size > 0 for size in sizes):
                    raise ValueError("PDF glyph font sizes are invalid")
                word_tokens = measured_tokens(word)
                words.append(
                    {
                        "text": word["text"],
                        "tokens": word_tokens,
                        "token_boxes": _token_boxes(glyphs, word_tokens),
                        "numeric_glyphs": numeric_glyph_indices(word),
                        "inline_role": word.get("inline_role"),
                        "page": page_number,
                        "box": box,
                        "glyph_boxes": tuple(
                            _finite_box(
                                glyph,
                                allow_zero_width=(
                                    bool(gtxt := str(glyph.get("text") or ""))
                                    and all(unicodedata.category(ch) == "Mn" for ch in gtxt)
                                ),
                            )
                            for glyph in glyphs
                        ),
                        "min_font_pt": min(sizes),
                        "max_font_pt": max(sizes),
                        "fonts": sorted({str(glyph["fontname"]) for glyph in glyphs}),
                        "geometry_supported": supported_geometry,
                    }
                )
                if len(words) > PDF_POLICY["max_words"]:
                    raise ValueError("PDF content observer exceeds its word budget")
            page_words.append(range(first_word, len(words)))
            page_rows.append(
                {
                    "page": page_number,
                    "media_box_pt": list(media),
                    "crop_box_pt": list(crop),
                    "rotation": page.rotation,
                    "glyphs": len(page.chars),
                    "horizontal_rules": measured_rules(page, words[first_word:]),
                }
            )
        for folio in sorted(glossary_folios):
            _budget(deadline)
            page_anchor = named_destination(document, b"page." + folio.encode("ascii"), page_ids, destination_cache)
            if page_anchor:
                page_rows[page_anchor["target_page"] - 1].setdefault("glossary_folios", []).append(folio)
    # Body and notes retain separate ordered cursors. Share the actual native
    # extraction and raster measurements so the glyph and page identities agree.
    matches, findings, token_count, required_words, body_required_words, table_required_words = _match_words(
        words, contract, caption_pages, deadline
    )
    content_findings = len(findings)
    observed_words: list[dict[str, Any]] = []
    for page_number, raw_image in enumerate(raster_bytes, 1):
        _budget(deadline)
        page_row = page_rows[page_number - 1]
        with Image.open(BytesIO(raw_image)) as image:
            if image.format != "PNG" or image.width * image.height > PDF_POLICY["max_page_pixels"]:
                raise ValueError("PDF localized observer requires bounded actual PNG pixels")
            image.load()
            gray = image.convert("L")
            page_row["horizontal_rules"] = painted_rules(gray, page_row["horizontal_rules"])
            media = page_row["media_box_pt"]
            if (
                abs(image.width - (media[2] - media[0]) * 150 / 72) > 2
                or abs(image.height - (media[3] - media[1]) * 150 / 72) > 2
            ):
                raise ValueError("PDF localized pixels differ from admitted 150-dpi page geometry")
            for index in page_words[page_number - 1]:
                word = words[index]
                _budget(deadline)
                row = {
                    "word_index": index,
                    "page": page_number,
                    "box_pt": list(word["box"]),
                    "min_font_pt": word["min_font_pt"],
                    "fonts": sorted(font_identity(name) for name in word["fonts"]),
                }
                if word["token_boxes"]:
                    row["token_boxes_pt"] = word["token_boxes"]
                if glossary_folios and "continued_word_index" in word:
                    row["continued_word_index"] = word["continued_word_index"]
                if index in body_required_words:
                    floor: float | None = PDF_POLICY["min_supported_font_pt"]
                elif index in table_required_words:
                    floor = PDF_POLICY["min_table_font_pt"]
                else:
                    floor = None
                if floor is not None and _font_floor_violates(word, floor=floor):
                    findings.append({"code": "pdf.layout.font", "word_index": index})
                if word["geometry_supported"]:
                    crop = page_row["crop_box_pt"]
                    tolerance = PDF_POLICY["crop_tolerance_pt"]
                    if any(
                        box[0] < crop[0] - tolerance
                        or box[1] < crop[1] - tolerance
                        or box[2] > crop[2] + tolerance
                        or box[3] > crop[3] + tolerance
                        for box in word["glyph_boxes"]
                    ):
                        findings.append({"code": "pdf.layout.crop", "word_index": index})
                    else:
                        x0, top, x1, bottom = word["box"]
                        pixels = (
                            max(0, math.floor(x0 * 150 / 72)),
                            max(0, math.floor(top * 150 / 72)),
                            min(image.width, math.ceil(x1 * 150 / 72)),
                            min(image.height, math.ceil(bottom * 150 / 72)),
                        )
                        if pixels[0] >= pixels[2] or pixels[1] >= pixels[3]:
                            raise ValueError("PDF supported word has no actual raster region")
                        region = gray.crop(pixels)
                        low, high = cast(tuple[int, int], region.getextrema())
                        histogram = region.histogram()
                        ink = sum(histogram[: max(0, high - PDF_POLICY["min_word_luminance_range"] + 1)]) / (
                            region.width * region.height
                        )
                        row.update(
                            {"roi_px": list(pixels), "luminance_range": high - low, "ink_fraction": round(ink, 8)}
                        )
                        if (
                            high - low < PDF_POLICY["min_word_luminance_range"]
                            or ink < PDF_POLICY["min_word_ink_fraction"]
                        ):
                            findings.append({"code": "pdf.visual.invisible", "word_index": index})
                        elif word["numeric_glyphs"]:
                            missing = missing_numeric_glyph(gray, word, PDF_POLICY)
                            if missing is not None:
                                findings.append(
                                    {"code": "pdf.visual.invisible", "word_index": index, "glyph_index": missing}
                                )
                        if word["inline_role"] is not None:
                            from infrastructure.reporting.native_pdf_script_glyphs import measure_ink

                            role = word["inline_role"]
                            ink_runs = measure_ink(gray, role["glyph_boxes_pt"], PDF_POLICY)
                            if ink_runs:
                                row["inline_role"] = {**role, "ink": ink_runs}
                observed_words.append(row)
    _budget(deadline)
    result = {
        "schema_version": PDF_ORACLE_SCHEMA,
        "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "raster_sha256": [hashlib.sha256(item).hexdigest() for item in raster_bytes],
        "contract_digest": contract.digest,
        "policy_digest": canonical_digest(PDF_POLICY),
        "observer_versions": {name: version(name) for name in ("pdfplumber", "pdfminer.six", "Pillow")},
        "pages": page_rows,
        "links": links,
        "word_count": len(words),
        "token_count": token_count,
        "matches": matches,
        "supported_words": observed_words,
        "observed_glyph_words": len(observed_words),
        "source_required_words": len(required_words),
        "findings": findings,
        "blockers": blockers,
        "status": "fail" if findings else "blocked" if blockers else "pass",
    }
    if note_contract is not None:
        if (
            note_contract.artifact_id != contract.artifact_id
            or note_contract.sources != contract.sources
            or any(b.kind != "footnote" for b in note_contract.blocks)
        ):
            raise ValueError("PDF note matching needs the same Source and only footnote blocks")
        note_matches, note_findings, note_count, used, _, _ = _match_words(words, note_contract, None, deadline)
        note_findings.extend(row for row in findings[content_findings:] if row["code"] != "pdf.layout.font")
        result["note_observation"] = {
            **result,
            "contract_digest": note_contract.digest,
            "matches": note_matches,
            "findings": note_findings,
            "source_required_words": len(used),
            "token_count": note_count,
            "status": "fail" if note_findings else "blocked" if blockers else "pass",
        }
    return result


def _match_words(
    words: list[dict[str, Any]], contract: NativeContentContract, caption_pages: dict[str, int] | None, deadline: float
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int, set[int], set[int], set[int]]:
    """Match an ordered Source roster against a single held native word inventory."""
    hyphen_pairs: set[tuple[str, str, str]] = set()
    for block in contract.blocks:
        bt = block.tokens
        for k in range(len(bt) - 2):
            if bt[k + 1] == "-":
                hyphen_pairs.add((bt[k], "-", bt[k + 2]))
    flat: list[str] = []
    owners: list[int] = []
    word_index = 0
    while word_index < len(words):
        word = words[word_index]
        wtxt = word["text"]
        if (
            len(wtxt) >= 3
            and wtxt.endswith("-")
            and re.search(r"[^\W\d_]+-$", wtxt) is not None
            and word_index + 1 < len(words)
            # An alphabetic continuation covers uppercase abbreviations
            # hyphenated across a line end ("EQUA-"/"TOR"); a hyphen present in
            # the source stays protected by the hyphen_pairs check below.
            and words[word_index + 1]["text"][0].isalpha()
            and (words[word_index + 1]["page"] > word["page"] or words[word_index + 1]["box"][1] > word["box"][1] + 2.0)
        ):
            left_toks = text_tokens(wtxt[:-1])
            nxt = words[word_index + 1]
            right_toks = nxt["tokens"]
            if left_toks and right_toks and (left_toks[-1], "-", right_toks[0]) not in hyphen_pairs:
                merged = text_tokens(wtxt[:-1] + nxt["text"])
                word["continued_word_index"] = word_index + 1
                flat.extend(merged)
                owners.extend([word_index] + [word_index + 1] * max(0, len(merged) - 1))
                word_index += 2
                continue
        flat.extend(word["tokens"])
        owners.extend([word_index] * len(word["tokens"]))
        word_index += 1
    tokens = tuple(flat)
    norm_tokens = _norm_match_tokens(tokens)
    findings: list[dict[str, Any]] = []
    matches: list[dict[str, Any]] = []
    required_words: set[int] = set()
    body_required_words: set[int] = set()
    table_required_words: set[int] = set()
    # A caption/bookend match is presence-only and does not advance the ordered
    # cursor. Its claimed words stay unavailable to later ordered blocks so a
    # table header cannot be satisfied by the caption above it.
    floating_words: set[int] = set()
    floating_cursors: dict[str, int] = {}
    page_starts: dict[int, int] = {}
    if caption_pages:
        for token_index, owner in enumerate(owners):
            page_starts.setdefault(words[owner]["page"], token_index)
    cursor = 0
    for position, block in enumerate(contract.blocks):
        _budget(deadline)
        expected_norm = _norm_match_tokens(block.tokens)
        if block.kind == "task-item" and block.id.endswith("/text/0"):
            # Pandoc emits a distinct TeX box for each original task state.
            symbol = {"☒": "⊠", "☐": "□"}.get(expected_norm[0])
            if symbol is not None:
                expected_norm = (symbol, *expected_norm[1:])
        # Captions and bookends are floating/front-matter obligations: their
        # rendered position is unordered, so they match anywhere without moving
        # the ordered body cursor. Every body block keeps the strict cursor.
        presence_only = block.kind in {"caption", "bookend"}
        # Rows of a front-matter table and runs within one caption remain
        # ordered even though the complete float can move. A repeated title
        # on page one must not supply a later metadata cell's coordinates.
        group = block.id.split("/c/", 1)[0] if presence_only else ""
        search_start = floating_cursors.get(group, 0) if presence_only else cursor
        if block.kind == "caption" and caption_pages and block.id in caption_pages:
            search_start = max(search_start, page_starts.get(caption_pages[block.id], len(owners)))
        exclude_words: frozenset[int] | set[int] = frozenset() if presence_only else floating_words
        index = _span(norm_tokens, owners, expected_norm, search_start, deadline, exclude_words=exclude_words)
        if index is not None and block.kind.startswith("table:"):
            # In "capped (13.0)" the parentheses belong to separate literal
            # runs but share a word with the math. Only their inward edges
            # may cross a word boundary. "Figure" still excludes "Figure-quality".
            inside_left = position > 0 and _parenthesized_inline_gap(contract.blocks[position - 1], block)
            inside_right = position + 1 < len(contract.blocks) and _parenthesized_inline_gap(
                block, contract.blocks[position + 1]
            )
            while True:
                aligned_end = index + len(expected_norm)
                # A comma after an inline numeric equation is commonly part
                # of the number's last native word (e.g. 0.1,). Require the
                # source boundary, numeric predecessor and exact punctuation.
                trailing_comma = (
                    position > 0
                    and index > 0
                    and block.tokens[:1] == (",",)
                    and norm_tokens[index - 1].isdecimal()
                    and _consecutive_cell_runs(contract.blocks[position - 1], block)
                )
                if (inside_left or trailing_comma or index == 0 or owners[index - 1] != owners[index]) and (
                    inside_right or aligned_end >= len(owners) or owners[aligned_end] != owners[aligned_end - 1]
                ):
                    break
                index = _span(
                    norm_tokens,
                    owners,
                    expected_norm,
                    index + 1,
                    deadline,
                    exclude_words=exclude_words,
                )
                if index is None:
                    break
        if index is not None:
            end = index + len(expected_norm)
            token_words = owners[index:end]
            next_cursor = cursor if presence_only else end
        else:
            joined_hit = _match_joined_fragment(
                norm_tokens,
                owners,
                words,
                expected_norm,
                search_start,
                deadline,
                exclude_words=exclude_words,
            )
            if joined_hit is not None:
                index, token_words, joined_end = joined_hit
                end = index + len(expected_norm)
                next_cursor = cursor if presence_only else joined_end
            else:
                split_hit = _match_across_page_break(
                    norm_tokens,
                    owners,
                    words,
                    expected_norm,
                    search_start,
                    deadline,
                    exclude_words=exclude_words,
                )
                if split_hit is not None:
                    index, token_words = split_hit
                    end = index + len(expected_norm)
                    if presence_only:
                        next_cursor = cursor
                    else:
                        next_cursor = len(norm_tokens)
                        last_owner = token_words[-1]
                        for pos in range(index, len(owners)):
                            if owners[pos] > last_owner:
                                next_cursor = pos
                                break
                else:
                    earlier = (
                        None
                        if presence_only
                        else _span(norm_tokens, owners, expected_norm, 0, deadline, exclude_words=exclude_words)
                    )
                    if (
                        not presence_only
                        and earlier is None
                        and _match_across_page_break(
                            norm_tokens,
                            owners,
                            words,
                            expected_norm,
                            0,
                            deadline,
                            exclude_words=exclude_words,
                        )
                        is not None
                    ):
                        earlier = 0
                    findings.append(
                        {
                            "code": "pdf.content.order" if earlier is not None else "pdf.content.missing",
                            "block_id": block.id,
                        }
                    )
                    continue
        selected = sorted(set(token_words))
        required_words.update(selected)
        if block.kind.startswith("table:"):
            table_required_words.update(selected)
        elif block.kind not in {"bookend", "footnote"}:
            body_required_words.update(selected)
        if presence_only:
            floating_words.update(selected)
            floating_cursors[group] = end
        matches.append(
            {
                "block_id": block.id,
                "token_span": [index, end],
                "word_indices": selected,
                "token_word_indices": token_words,
            }
        )
        if block.kind == "heading:2" and len(selected) == 1 and selected[0] > 0:
            number, title = words[selected[0] - 1], words[selected[0]]
            if number["page"] == title["page"] and number["text"].replace(".", "", 1).isdecimal():
                matches[-1]["numbered_heading"] = {
                    "number": number["text"],
                    "title": title["text"],
                    "number_index": selected[0] - 1,
                }
        cursor = next_cursor
    return matches, findings, len(tokens), required_words, body_required_words, table_required_words


def pdf_control_contract() -> NativeContentContract:
    return content_contract_from_bytes("invented-control:pdf", (("invented-public-control.md", CONTROL_SOURCE),))


def pdf_control_payload() -> dict[str, Any]:
    """Name the literal fixture text without declaring a repository file binding."""
    contract = pdf_control_contract()
    return {
        **contract.to_dict(),
        "sources": [{"label": label, "sha256": digest} for label, digest in contract.sources],
    }


def pdf_control_bytes(name: str) -> bytes:
    """Fixed PDF objects and drawing bytes; no ambient clock or epoch metadata."""
    from pypdf import PdfWriter
    from pypdf.generic import ContentStream, DictionaryObject, NameObject

    if name not in PDF_CONTROL_CODES:
        raise ValueError("unknown actual valid-PDF control")
    writer = PdfWriter()
    writer.metadata = None
    page = writer.add_blank_page(width=288, height=216)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    font_size = 5 if name == "tiny-text" else 12
    offset = 220 if name == "clipped-text" else 24
    measurement = "-8.25" if name == "changed-number" else "-3.25"
    # Standard Helvetica glyphs, PDF point coordinates and ordinary fill text.
    # The overpaint follows the actual text, leaving parseable hidden glyphs.
    drawing = (
        "0 g\n"
        "BT /F1 12 Tf 1 0 0 1 24 180 Tm (Invented public measurement) Tj ET\n"
        f"BT /F1 {font_size} Tf 1 0 0 1 {offset} 144 Tm (Measured offset {measurement} mV.) Tj ET\n"
    )
    if name == "opaque-overlay":
        drawing += "q 1 1 1 rg 20 135 240 24 re f Q\n"
    content = ContentStream(None, writer)
    content.set_data(drawing.encode("ascii"))
    page.replace_contents(content)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def require_pdf_control_result(name: str, observation: dict[str, Any]) -> int:
    """An exact semantic/geometry/pixel refusal cannot be replaced by setup errors."""
    if name not in PDF_CONTROL_CODES or observation.get("blockers") != []:
        raise ValueError("actual valid-PDF control has unsupported or unknown obligations")
    codes = {item["code"] for item in observation["findings"]}
    expected = PDF_CONTROL_CODES[name]
    if codes != ({expected} if expected else set()) or observation.get("status") != ("fail" if expected else "pass"):
        raise ValueError(f"actual valid-PDF {name} did not reach its exact intended diagnostic")
    return 1 if expected else 0
