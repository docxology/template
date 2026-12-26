"""Place source-owned MCIDs without letting them alter SDK Beamer pagination."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from infrastructure.rendering._slides_crossref import _read_brace_group
from infrastructure.rendering._slides_framebreaks import split_long_slide_frames

_OPEN = r"\special{pdf:code /Span <</MCID "
_CLOSE = r"\special{pdf:code EMC}"
_MARK = re.compile(r"\\special\{pdf:code (?:/Span <</MCID ([0-9]+)>> BDC|EMC)\}")
_ATOM = re.compile(rf"{_MARK.pattern}|\\(?:texttt|breaktt)\b|\[(?:fragile,)?allowframebreaks\]|[^ \n\r\t]")
_GRAPHIC = re.compile(r"\\includegraphics\s*(?:\[(?:(?!\\includegraphics).)*?\]\s*)?\{([^{}]+)\}", re.DOTALL)
_HIGHLIGHT_END_DEFINITION = r"\providecommand{\templateSlideMarkEnd}{\special{pdf:code EMC}}"
_HIGHLIGHT_START = r"\templateSlideMarkStart"
_HIGHLIGHT_END = r"\templateSlideMarkEnd"
_HIGHLIGHTED_CODE = re.compile(
    r"(?P<open>" + re.escape(_OPEN) + r"(?P<mcid>[0-9]+)>> BDC\})"
    r"\\begin\{Shaded\}\n\\begin\{Highlighting\}(?P<options>\[[^\]]*\])\n"
    r"(?P<body>.*?)\n\\end\{Highlighting\}\n\\end\{Shaded\}"
    r"(?P<close>" + re.escape(_CLOSE) + r")",
    re.DOTALL,
)


def _unmarked(tex: str) -> str:
    return _MARK.sub("", tex)


def _visible_titles(tex: str) -> str:
    # RawInline markers make Pandoc add a PDF bookmark fallback even
    # to a plain title. Only unwrap a verbatim duplicate of its visible arm.
    prefix = r"\texorpdfstring"
    result: list[str] = []
    cursor = 0
    for match in re.finditer(re.escape(prefix) + r"(?=\{)", tex):
        if match.start() < cursor:
            continue
        title = _read_brace_group(tex, match.end())
        bookmark = _read_brace_group(tex, title[1]) if title else None
        if title and bookmark and _MARK.search(title[0]):
            if _unmarked(title[0]).split() == bookmark[0].split():
                result.extend((tex[cursor : match.start()], title[0]))
                cursor = bookmark[1]
    return "".join((*result, tex[cursor:]))


def _atoms(tex: str) -> Iterator[tuple[str, int, int]]:
    for match in _ATOM.finditer(tex):
        token = match[0]
        # Pandoc can make a frame fragile solely because of the RawInline
        # wrappers. Long texttt normalization can also depend on line wraps.
        if token == r"\breaktt":
            token = r"\texttt"
        elif token == "[fragile,allowframebreaks]":
            token = "[allowframebreaks]"
        yield token, match.start(), match.end()


def _images(tex: str, bindings: tuple[dict[str, Any], ...]) -> str:
    images = [row for row in bindings if row["kind"] == "image"]
    if not images:
        return tex
    result: list[str] = []
    cursor = 0
    for match, image in zip(_GRAPHIC.finditer(tex), images, strict=True):
        if Path(match[1]).name != Path(image["target"]).name:
            raise ValueError("archive source marker does not match its ordered graphic")
        result.extend((tex[cursor : match.start()], _OPEN + str(image["mcid"]) + ">> BDC}", match[0], _CLOSE))
        cursor = match.end()
    return "".join((*result, tex[cursor:]))


def align_archive_markers(plain: str, tagged: str, bindings: tuple[dict[str, Any], ...]) -> str:
    """Restore source line breaks, then paginate using only the original writer text.

    RawInline text can force a line break after every word. Transfer markers
    only across an exact ordered token match and require byte equality once
    stripped. The two independent PDF compilations still have to agree.
    """
    if r"\special{pdf:code" in plain:
        raise ValueError("source writer already contains PDF evidence commands")
    tagged = _images(_visible_titles(tagged), bindings)
    expected = {row["mcid"] for row in bindings}
    seen = set()
    original = _atoms(plain)
    result: list[str] = []
    cursor = last = 0
    pending = None
    marked = False
    for token, _, _ in _atoms(tagged):
        if token.startswith(_OPEN):
            mcid = int(token[len(_OPEN) :].split(">", 1)[0])
            if mcid not in expected or marked or pending:
                raise ValueError("source writer nested or invented a slide evidence marker")
            pending = token
            seen.add(mcid)
        elif token == _CLOSE:
            if not marked:
                raise ValueError("slide evidence marker has no paint or no matching start")
            result.extend((plain[cursor:last], token))
            cursor = last
            marked = False
        else:
            value = next(original, None)
            if value is None or value[0] != token:
                raise ValueError(f"marked Beamer writer changed content at original offset {last}")
            _, start, last = value
            if pending:
                result.extend((plain[cursor:start], pending))
                cursor = start
                pending = None
                marked = True
    if next(original, None) or pending or marked or seen != expected:
        raise ValueError("marked Beamer writer omitted a source occurrence or changed content")
    aligned = "".join((*result, plain[cursor:]))
    projected = split_long_slide_frames(aligned, measure=_unmarked)[0]
    if _unmarked(projected) != split_long_slide_frames(plain)[0]:
        raise ValueError("slide instrumentation changed the original Beamer pagination")
    # A vertical-mode whatsit before or after a full-page code block makes
    # Beamer emit an extra empty continuation frame. Highlighting is a
    # commandchars Verbatim environment, so its first/last source line can
    # carry the marker in horizontal mode without changing line geometry.
    moved_highlight_markers = 0
    highlight_definitions: list[str] = []

    def marker_suffix(index: int) -> str:
        suffix = ""
        while True:
            suffix = chr(ord("A") + index % 26) + suffix
            index = index // 26 - 1
            if index < 0:
                return suffix

    def inside_highlighting(match: re.Match[str]) -> str:
        nonlocal moved_highlight_markers
        body = match["body"]
        if not body or body.endswith("\n"):
            return match[0]
        suffix = marker_suffix(moved_highlight_markers)
        moved_highlight_markers += 1
        # Literal ``<``/``>``, digits and template arguments are active inside
        # fancyvrb/Highlighting; execute the special through a zero-argument
        # preamble macro so the MCID never expands through FancyVerb breaks.
        start = _HIGHLIGHT_START + suffix
        highlight_definitions.append(
            f"\\providecommand{{\\{start[1:]}}}{{\\special{{pdf:code /Span <</MCID {match['mcid']}>> BDC}}}}"
        )
        return (
            "\\begin{Shaded}\n\\begin{Highlighting}"
            + match["options"]
            + "\n"
            + start
            + body
            + _HIGHLIGHT_END
            + "\n\\end{Highlighting}\n\\end{Shaded}"
        )

    projected = _HIGHLIGHTED_CODE.sub(inside_highlighting, projected)
    if moved_highlight_markers:
        if r"\begin{document}" not in projected:
            raise ValueError("slide writer lacks its original document boundary for highlight markers")
        definitions = "\n".join((_HIGHLIGHT_END_DEFINITION, *highlight_definitions)) + "\n"
        projected = projected.replace(r"\begin{document}", definitions + r"\begin{document}", 1)
    # A vertical-mode special may be left on the previous page when Beamer
    # breaks immediately before a paragraph. Keep its start on the first line.
    inline = {row["mcid"] for row in bindings if row["kind"] in {"text", "code", "reference"}}

    def attach(match: re.Match[str]) -> str:
        # FancyVerb scans through the end of the terminator line. Give its
        # closing special a line of its own after pagination, inside the frame.
        if not match[1] and projected.endswith(r"\end{verbatim}", 0, match.start()):
            return "\n" + match[0]
        if (
            match[1]
            and int(match[1]) in inline
            and projected[max(0, match.start() - 2) : match.start()] == "\n\n"
            and not projected.startswith((r"\begin{verbatim}", r"\begin{Shaded}"), match.end())
        ):
            return r"\leavevmode" + match[0]
        return match[0]

    return _MARK.sub(attach, projected)
