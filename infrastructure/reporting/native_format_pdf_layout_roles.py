"""Recognize exact writer commands and bind them to independently positioned native ink."""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any

from infrastructure.project.public_reference_git import remaining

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
_OPEN = (
    "\\thispagestyle{empty}\n\\setlength{\\parskip}{0pt}\n\\setlength{\\itemsep}{0pt}\n\\begin{samepage}\n\\scriptsize"
)
_END = "% transmission-end-bookend\n\\clearpage\n" + _OPEN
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


def _rule_positions(
    pdf: bytes, before: dict[str, Any], after: dict[str, Any], *, deadline: float
) -> list[dict[str, Any]]:
    """Only a unique horizontal rule between the two matched blocks is eligible."""
    import pdfplumber

    hits = []
    with pdfplumber.open(BytesIO(pdf)) as document:
        for number in range(before["page"], after["page"] + 1):
            remaining(deadline)
            page = document.pages[number - 1]
            top = before["box_pt"][3] if number == before["page"] else 0
            bottom = after["box_pt"][1] if number == after["page"] else page.height
            for stroke in (*page.lines, *page.rects):
                if (
                    stroke["width"] >= page.width * 0.15
                    and stroke["height"] <= 2
                    and top < stroke["top"] <= stroke["bottom"] < bottom
                ):
                    hits.append(
                        {
                            "page": number,
                            "box_pt": [stroke["x0"], stroke["top"] - 1, stroke["x1"], stroke["bottom"] + 1],
                        }
                    )
            page.close()
    return hits if len(hits) == 1 else []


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
            if before and after:
                positions = _rule_positions(pdf, before[0], after[0], deadline=deadline)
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
                elif raw in {_OPEN, _END, r"\begin{samepage}", r"\begingroup\footnotesize"}:
                    end = r"\endgroup" if raw.startswith(r"\begingroup") else r"\end{samepage}"
                    groups.append((end, row))
                elif raw in {r"\endgroup", r"\end{samepage}", "\\end{samepage}\n\\newpage"} and groups:
                    end, opening = groups.pop()
                    start = anchor(opening["text_cursor"])
                    if end != raw.splitlines()[0] or not start or not before or opening["text_cursor"] >= cursor:
                        continue
                    if raw.endswith(r"\newpage") and (not after or before[0]["page"] >= after[0]["page"]):
                        continue
                    if opening["content"][1].strip() == _END:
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
    return rows
