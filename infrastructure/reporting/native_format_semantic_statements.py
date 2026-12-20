"""Independent bounded reader for the manuscript's single-paragraph TeX statements."""

from __future__ import annotations

import re
from typing import Any, NamedTuple

_STATEMENT = re.compile(
    r"^\\begin\{(definition|theorem|lemma|corollary|proposition|hypothesis)\}"
    r"(?:\[([a-zA-Z0-9 /,'-]{1,240})\])?(?:[ \t]*\\label\{([a-zA-Z][a-zA-Z0-9:_-]{0,120})\})?[ \t]*\n"
    r"(.{1,16384}?)\n\\end\{\1\}$",
    re.MULTILINE | re.DOTALL,
)
_COMPONENT = re.compile(
    r"\\texttt\{(?P<code>(?:[A-Za-z0-9_.= /+()-]|\\_)+)\}"
    r"|\\emph\{(?P<emph>[A-Za-z0-9 -]+)\}"
    r"|\\\((?P<inline>.+?)\\\)|\\\[(?P<display>.+?)\\\]|\$(?P<dollar>[^$\n]+)\$"
    r"|(?P<percent>\\%)|(?P<plain>[\w \n.,:;’'()/%+—-]+)",
    re.DOTALL,
)


class Statement(NamedTuple):
    kind: str
    label: str
    # One text interval on either side of each mathematical expression.
    intervals: tuple[str, ...]
    math: tuple[tuple[str, str], ...]


def _smart(text: str) -> str:
    return text.replace("'", "’")


def parse_statement(raw: str) -> Statement | None:
    """Reject unknown commands or mixed markup rather than erasing a TeX argument."""
    m = _STATEMENT.fullmatch(raw)
    if not m or "\n\n" in m[4]:
        return None
    body = m[4]
    intervals = [f"({_smart(m[2])}). " if m[2] else ". "]
    formulas = []
    pos = 0
    while pos < len(body):
        part = _COMPONENT.match(body, pos)
        if part is None:
            return None
        pos = part.end()
        if part["plain"]:
            plain = part["plain"]
            if "%" in plain or "_" in plain or "--" in plain:
                return None
            intervals[-1] += _smart(plain)
        elif part["code"]:
            intervals[-1] += part["code"].replace(r"\_", "_")
        elif part["emph"]:
            intervals[-1] += part["emph"]
        elif part["percent"]:
            intervals[-1] += "%"
        else:
            tex = (part["inline"] or part["display"] or part["dollar"]).strip()
            if not tex or "$" in tex:
                return None
            formulas.append(("DisplayMath" if part["display"] else "InlineMath", tex))
            intervals.append("")
    return Statement(m[1], m[3] or "", tuple(intervals), tuple(formulas))


def source_statements(sources: tuple[tuple[str, bytes], ...]) -> list[Statement | None]:
    """Retain global numbering even when projecting a single section."""
    return [
        parse_statement(match[0])
        for name, data in sources
        if not name.endswith(".bib") and b"\\begin{" in data
        for match in _STATEMENT.finditer(data.decode("utf-8").replace("\r\n", "\n"))
    ]


def statement_survives(content: list[Any], originals: list[Statement | None]) -> bool:
    """Join a numbered theorem Div to its authored kind, anchor, prose and ordered math."""
    from infrastructure.reporting.native_format_content_contracts import text_tokens

    try:
        (paragraph,) = content[1]
        lead, *body = paragraph["c"]
        kind, space, number = lead["c"]
        if (
            paragraph["t"] != "Para"
            or lead["t"] != "Strong"
            or kind["t"] != "Str"
            or space["t"] != "Space"
            or number["t"] != "Str"
            or not re.fullmatch("[1-9][0-9]{0,4}", number["c"])
        ):
            return False
        original = originals[int(number["c"]) - 1]
        if (
            not original
            or content[0] != [original.label, ["theorem-box", original.kind], []]
            or kind["c"] != original.kind.title()
        ):
            return False
        intervals = [""]
        math = []
        for item in body:
            tag = item["t"]
            if tag in {"Space", "SoftBreak"}:
                intervals[-1] += " "
            elif tag == "Str":
                intervals[-1] += item["c"]
            elif tag == "Code":
                intervals[-1] += item["c"][1]
            elif tag == "Emph":
                for child in item["c"]:
                    if child["t"] not in {"Str", "Space"}:
                        return False
                    intervals[-1] += child.get("c", " ")
            elif tag == "Math":
                math.append((item["c"][0]["t"], item["c"][1]))
                intervals.append("")
            else:
                return False
        return tuple(math) == original.math and [text_tokens(s) for s in intervals] == [
            text_tokens(s) for s in original.intervals
        ]
    except (KeyError, ValueError, IndexError, TypeError):
        return False
