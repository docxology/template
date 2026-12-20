"""Finite print-only and structural annotations in the HTML manuscript AST.

The full raw occurrences and their payload hashes remain in the source census.
Only complete, independently recognized constructs have no visible glyphs.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

_START = "\n".join(
    (
        r"\thispagestyle{empty}",
        r"\setlength{\parskip}{0pt}",
        r"\setlength{\itemsep}{0pt}",
        r"\begin{samepage}",
        r"\scriptsize",
    )
)
_END = "% transmission-end-bookend\n\\clearpage\n" + _START
_CLOSE = r"\end{samepage}"
_PAIRS = {
    _START: _CLOSE + "\n\\newpage",
    _END: _CLOSE,
    r"\begin{samepage}": _CLOSE,
    r"\begingroup\footnotesize": r"\endgroup",
}
_BREAKS = {r"\clearpage", r"\newpage", r"\ifdefined\FloatBarrier\FloatBarrier\fi"}
_HEADERS = {
    r"\section*{BEGINNING OF TRANSMISSION}\label{beginning-of-transmission}": (1, "BEGINNING OF TRANSMISSION"),
    r"\section*{END OF TRANSMISSION}\label{end-of-transmission}": (1, "END OF TRANSMISSION"),
    r"\subsubsection*{Release metadata}": (3, "Release metadata"),
    r"\subsubsection*{How to verify}": (3, "How to verify"),
    **{
        "\\phantomsection\n\\addcontentsline{toc}{section}{" + label + "}\n\\section*{" + label + "}": (1, label)
        for label in ("Introduction", "Methods", "Results", "Discussion", "Appendix")
    },
}
BIBLIOGRAPHY = r"\bibliography{references}"
SETSPACE = {
    "t": "MetaList",
    "c": [{"t": "MetaBlocks", "c": [{"t": "RawBlock", "c": ["latex", r"\usepackage{setspace}"]}]}],
}
_COMMENTS = {
    "<!-- BEGINNING OF TRANSMISSION -->",
    "<!-- END OF TRANSMISSION -->",
    "<!-- transmission:begin -->",
    "<!-- transmission:end -->",
}
_SHEAF = re.compile(r"<!-- sheaf-(?:track:[a-z][a-z_]{0,48}|layers:[a-z]+(?:-[a-z]+){0,5}) -->")
_FIGURE = re.compile(r"<!-- FIGURE: ([a-z][a-z0-9_]{0,79}\.png) -->")
_ALT = re.compile(r"<!-- alt: [^<>]{1,2048} -->")


def raw_block(node: Any, *formats: str) -> str:
    """Accept only the exact Pandoc raw-block payload shape."""
    if isinstance(node, dict) and node.get("t") == "RawBlock":
        content = node.get("c")
        if isinstance(content, list) and len(content) == 2 and content[0] in formats and isinstance(content[1], str):
            return content[1]
    return ""


def print_heading(node: Any) -> tuple[int, str] | None:
    """Require visible text for complete, generated print headings."""
    return _HEADERS.get(raw_block(node, "latex"))


def _paired_layout(blocks: list[Any]) -> tuple[set[int], set[int]]:
    hidden: set[int] = set()
    bookends: set[int] = set()
    opening: tuple[int, str] | None = None
    for index, node in enumerate(blocks):
        raw = raw_block(node, "tex", "latex")
        if raw in _BREAKS:
            hidden.add(id(node))
        elif raw in _PAIRS:
            opening = (index, raw) if opening is None else None
        elif raw in _PAIRS.values():
            if opening is not None:
                first, start = opening
                if raw == _PAIRS[start] and first + 1 < index:
                    hidden.update((id(blocks[first]), id(node)))
                    if start in {_START, _END}:
                        bookends.update(range(first + 1, index))
            opening = None
    return hidden, bookends


def bookend_indices(blocks: list[Any]) -> set[int]:
    """A raw substring such as a stray scriptsize must never reclassify body text."""
    return _paired_layout(blocks)[1]


def _figure_file(node: dict[str, Any]) -> str | None:
    """Check the actual adjacent single Figure, never a path in free prose."""
    if node.get("t") != "Figure":
        return None
    try:
        (paragraph,) = node["c"][2]
        (image,) = paragraph["c"]
        if paragraph["t"] in {"Plain", "Para"} and image["t"] == "Image":
            return PurePosixPath(image["c"][2][0]).name
    except (IndexError, KeyError, TypeError, ValueError):
        pass
    return None


def _scaffold_end(block: dict[str, Any]) -> int | None:
    if block.get("t") == "BulletList":
        try:
            tail = block["c"][-1][-1]["c"][-1]
        except (IndexError, TypeError, KeyError):
            return None
        if tail == {"t": "RawInline", "c": ["html", "<!-- curriculum-scaffold-end -->"]}:
            return id(tail)
    return None


def invisible_nodes(blocks: list[Any]) -> set[int]:
    """Return identities in this AST only. Nested raw commands stay unsupported."""
    hidden, _ = _paired_layout(blocks)
    scaffold: int | None = None
    for i, node in enumerate(blocks):
        if not isinstance(node, dict):
            continue
        if raw_block(node, "tex") == BIBLIOGRAPHY:
            # The semantic compiler also checks the actual consumed bibliography.
            hidden.add(id(node))
        comment = raw_block(node, "html")
        if comment:
            following = blocks[i + 1] if i + 1 < len(blocks) and isinstance(blocks[i + 1], dict) else {}
            if comment in _COMMENTS or _SHEAF.fullmatch(comment):
                hidden.add(id(node))
            elif comment == "<!-- chapter-metadata-badge -->" and following.get("t") == "BlockQuote":
                hidden.add(id(node))
            elif comment == "<!-- curriculum-scaffold-start -->" and following.get("t") == "Header":
                scaffold = id(node)
            elif match := _FIGURE.fullmatch(comment):
                if _figure_file(following) == match[1]:
                    hidden.add(id(node))
            elif _ALT.fullmatch(comment) and "--" not in comment[4:-3]:
                # The image alternative and visible caption are checked separately.
                if i and isinstance(blocks[i - 1], dict) and _figure_file(blocks[i - 1]):
                    hidden.add(id(node))
        if scaffold is not None and (end := _scaffold_end(node)) is not None:
            hidden.update((scaffold, end))
            scaffold = None
    return hidden
