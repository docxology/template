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
    runs: tuple[tuple[str, str], ...]

    @property
    def intervals(self) -> tuple[str, ...]:
        """One text interval on either side of each mathematical expression."""
        result = [""]
        for kind, value in self.runs:
            if kind.endswith("Math"):
                result.append("")
            else:
                result[-1] += value
        return tuple(result)

    @property
    def math(self) -> tuple[tuple[str, str], ...]:
        return tuple(run for run in self.runs if run[0].endswith("Math"))


def _plain(runs: list[tuple[str, str]], text: str) -> None:
    if runs and runs[-1][0] == "Text":
        text = runs.pop()[1] + text
    runs.append(("Text", text))


def _normalized(runs: list[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    return tuple((role, re.sub(r"[ \t\n]+", " ", text) if role == "Text" else text) for role, text in runs)


def _smart(text: str) -> str:
    return text.replace("'", "’")


def parse_statement(raw: str) -> Statement | None:
    """Reject unknown commands or mixed markup rather than erasing a TeX argument."""
    m = _STATEMENT.fullmatch(raw)
    if not m or "\n\n" in m[4]:
        return None
    body = m[4].strip()
    runs = [("Text", f" ({_smart(m[2])}). " if m[2] else ". ")]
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
            _plain(runs, _smart(plain))
        elif part["code"]:
            runs.append(("Code", part["code"].replace(r"\_", "_")))
        elif part["emph"]:
            runs.append(("Emph", part["emph"]))
        elif part["percent"]:
            _plain(runs, "%")
        else:
            tex = (part["inline"] or part["display"] or part["dollar"]).strip()
            if not tex or "$" in tex:
                return None
            runs.append(("DisplayMath" if part["display"] else "InlineMath", tex))
    return Statement(m[1], m[3] or "", _normalized(runs))


def statement_texts(sources: tuple[tuple[str, bytes], ...]) -> list[str]:
    """Enumerate exact authored blocks independently of the projected Div roster."""
    return [
        match[0]
        for name, data in sources
        if not name.endswith(".bib") and b"\\begin{" in data
        for match in _STATEMENT.finditer(data.decode("utf-8").replace("\r\n", "\n"))
    ]


def source_statements(sources: tuple[tuple[str, bytes], ...]) -> list[Statement | None]:
    """Retain global numbering even when projecting a single section."""
    return [parse_statement(raw) for raw in statement_texts(sources)]


def statement_ordinal(content: list[Any], originals: list[Statement | None]) -> int | None:
    """Recover a number only for a complete typed rendering of its source statement."""
    try:
        attrs, (paragraph,) = content
        lead, *body = paragraph["c"]
        number = lead["c"][2]["c"]
        if not re.fullmatch("[1-9][0-9]{0,4}", number):
            return None
        original = originals[int(number) - 1]
        if (
            not original
            or attrs != [original.label, ["theorem-box", original.kind], []]
            or paragraph["t"] != "Para"
            or lead
            != {
                "t": "Strong",
                "c": [{"t": "Str", "c": original.kind.title()}, {"t": "Space"}, {"t": "Str", "c": number}],
            }
        ):
            return None
        runs: list[tuple[str, str]] = []
        for item in body:
            tag = item["t"]
            if tag in {"Space", "SoftBreak"}:
                _plain(runs, " ")
            elif tag == "Str":
                _plain(runs, item["c"])
            elif tag == "Code" and item["c"][0] == ["", [], []]:
                runs.append(("Code", item["c"][1]))
            elif tag == "Emph" and all(child["t"] in {"Str", "Space"} for child in item["c"]):
                runs.append(("Emph", "".join(child.get("c", " ") for child in item["c"])))
            elif tag == "Math" and item["c"][0]["t"] in {"InlineMath", "DisplayMath"}:
                runs.append((item["c"][0]["t"], item["c"][1]))
            else:
                return None
        return int(number) if _normalized(runs) == original.runs else None
    except (KeyError, ValueError, IndexError, TypeError):
        return None
