"""Recognize exact writer commands and bind them to independently positioned native ink."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_pdf_horizontal_rules import unique_rule
from infrastructure.reporting.native_format_semantic_print import BOOKEND_OPENERS, LAYOUT_PAIRS, TRANSMISSION_END

# These are the positive forms emitted by the transmission, Mermaid and
# manuscript writers. Nested TeX, arbitrary macros and unknown HTML keep
# separate unfulfilled obligations.
_TITLE = re.compile(
    r"(?:\\phantomsection\n\\addcontentsline\{toc\}\{section\}\{(?P<toc>[^{}\\\n]+)\}\n)?"
    r"\\(?:section|subsubsection)\*\{(?P<title>[^{}\\\n]+)\}(?:\\label\{[\w.:-]+\})?"
)
_TABLE = re.compile(r"\\begin\{table\}\[h\]\n\\caption\{([^{}\\\n]+)\}\n\\label\{[\w.:-]+\}\n\\end\{table\}")
_DIAGRAM = re.compile(
    r"\\begin\{figure\}\[htbp\]\n\\centering\n"
    r"\\includegraphics\[width=0\.82\\linewidth,height=4\.2in,keepaspectratio,alt=\{([^{}\\\n]+)\}\]"
    r"\{(\.\./figures/mermaid_inline/inline_mermaid_[0-9]{4}_[a-f0-9]{12}\.png)\}\n"
    r"\\caption\{([^{}\\\n]+)\}\n\\end\{figure\}"
)
_CLOSING = "% transmission-end-page-break\n\\newpage"


def raw_visible_content(form: str, raw: str) -> tuple[str, str, str | None] | None:
    """Return the visible literal and an optional exact Source image operand."""
    if form not in {"tex", "latex"}:
        return None
    title = _TITLE.fullmatch(raw.strip())
    if title and title["toc"] in (None, title["title"]):
        return "heading", title["title"], None
    caption = _TABLE.fullmatch(raw.strip())
    if caption:
        return "caption", caption[1], None
    diagram = _DIAGRAM.fullmatch(raw.strip())
    if diagram and diagram[1] == diagram[3]:
        return "caption", diagram[3], diagram[2]
    return None


def source_layout_positions(
    plan: Any,
    pdf: bytes,
    literal: dict[str, Any],
    reference: dict[str, Any] | None,
    parity: dict[str, Any] | None,
    equations: dict[str, Any] | None,
    citations: dict[str, Any] | None,
    *,
    deadline: float,
) -> list[dict[str, Any]]:
    """Record actual geometry for each supported Source command.

    Invisible comments and grouping delimiters have no ink of their own.
    Their controls paint adjacent *independently matched* anchors, recording
    the exact covered role. Unknown commands never inherit these positions.
    """
    if not reference or not parity or not parity["pages"] or parity["findings"]:
        return []
    matches = {row["block_id"]: row["word_indices"] for row in literal["matches"]}
    original = {row["block_id"]: row["word_indices"] for row in reference["matches"]}
    native = {row["word_index"]: row for row in literal["supported_words"]}
    source = {row["word_index"]: row for row in reference["supported_words"]}
    maths = {row["identity"]: row for row in (equations or {}).get("observations", [])}

    def anchor(index: int, *, last: bool = False) -> list[dict[str, Any]]:
        if not 0 <= index < len(plan.text):
            return []
        name = plan.text[index].id
        indices = matches.get(name)
        if not indices or indices != original.get(name):
            return []
        selected = indices[-1] if last else indices[0]
        word = native[selected]
        if "roi_px" not in word or any(word[k] != source[selected][k] for k in ("page", "box_pt", "roi_px", "fonts")):
            return []
        return [{"page": word["page"], "box_pt": word["box_pt"]}]

    rows = []
    rules_bound = parity.get("input_sha256") == literal.get("pdf_sha256") == hashlib.sha256(
        pdf
    ).hexdigest() and parity.get("reference_sha256") == reference.get("pdf_sha256")
    groups: list[tuple[str, dict[str, Any]]] = []
    for i, row in enumerate(plan.occurrences):
        remaining(deadline)
        kind, identity, cursor = row["kind"], row["identity"], row["text_cursor"]
        if row["context"] == "footnote" or kind not in {"RawBlock", "HorizontalRule", "Str"}:
            continue
        before, after = anchor(cursor - 1, last=True), anchor(cursor)
        positions = []
        role = ""
        if kind == "Str":
            if i and plan.occurrences[i - 1]["kind"] == "Math" and re.fullmatch(r"\{#eq:[\w.:-]+\}", row["content"]):
                equation = maths.get(plan.occurrences[i - 1]["identity"])
                if equation:
                    positions = [{"page": equation["page"], "box_pt": equation["box_pt"]}]
                    role = "equation-label"
        elif kind == "HorizontalRule":
            # A floating caption may move across the separator. Use the
            # adjacent fixed text blocks and preserve every caption's own proof.
            left, right = cursor - 1, cursor
            while left >= 0 and plan.text[left].kind == "caption":
                left -= 1
            while right < len(plan.text) and plan.text[right].kind == "caption":
                right += 1
            before, after = anchor(left, last=True), anchor(right)
            if rules_bound and before and after:
                positions = unique_rule(before[0], after[0], literal, reference, deadline=deadline)
                role = "horizontal-rule"
        else:
            form, raw = row["content"]
            raw = raw.strip()
            if form == "html" and re.fullmatch(r"<!--(?:(?!--|<!--).)*-->", raw, re.DOTALL):
                positions, role = after or before, "nonprinting-comment-anchor"
            elif form in {"tex", "latex"}:
                if row.get("visible_text_id") and after and plan.text[cursor].id == row["visible_text_id"]:
                    indices = matches[row["visible_text_id"]]
                    positions = [{"page": native[k]["page"], "box_pt": native[k]["box_pt"]} for k in indices]
                    role = "rendered-raw-text"
                elif raw in LAYOUT_PAIRS and raw == row["content"][1]:
                    if raw not in BOOKEND_OPENERS or row["context"] == "bookend":
                        groups.append((LAYOUT_PAIRS[raw], row))
                elif raw in LAYOUT_PAIRS.values() and groups:
                    end, opening = groups.pop()
                    if [form, end] != row["content"] or form != opening["content"][0]:
                        continue
                    start = anchor(opening["text_cursor"])
                    if not start or not before or opening["text_cursor"] >= cursor:
                        continue
                    if raw.endswith(r"\newpage") and (not after or before[0]["page"] >= after[0]["page"]):
                        continue
                    if opening["content"][1] == TRANSMISSION_END:
                        previous = anchor(opening["text_cursor"] - 1, last=True)
                        if not previous or previous[0]["page"] >= start[0]["page"]:
                            continue
                    rows.append({"identity": opening["identity"], "role": "group-open-anchor", "targets": start})
                    positions, role = before, "group-close-anchor"
                elif raw == _CLOSING and before and after and before[0]["page"] < after[0]["page"]:
                    positions, role = before + after, "bookend-pagebreak"
                elif raw == r"\bibliography{references}" and citations and not citations["findings"]:
                    glyphs = [
                        glyph
                        for glyph in citations["observed_glyphs"]
                        if glyph.get("geometry_supported") and "roi_px" in glyph
                    ]
                    if glyphs:
                        positions = [{"page": glyphs[-1]["page"], "box_pt": glyphs[-1]["box_pt"]}]
                        role = "bibliography-citation-anchor"
        if positions:
            rows.append({"identity": identity, "role": role, "targets": positions})
    # Two Source separators cannot borrow the same physical stroke.
    seen = set()
    repeated = set()
    for entry in rows:
        if entry["role"] == "horizontal-rule":
            target = entry["targets"][0]
            identity = (target["page"], *target["box_pt"])
            if identity in seen:
                repeated.add(identity)
            seen.add(identity)
    return [
        entry
        for entry in rows
        if entry["role"] != "horizontal-rule"
        or (entry["targets"][0]["page"], *entry["targets"][0]["box_pt"]) not in repeated
    ]
