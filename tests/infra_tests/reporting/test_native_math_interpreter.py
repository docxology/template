"""Real source-only TeX interpretation and ordered PDF marker controls."""

from __future__ import annotations

import json
import os
import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas

from infrastructure.reporting.native_format_scientific_math import (
    ScientificMath,
    _math_body,
    _math_template_ast,
    reference_math_glyphs,
    scientific_math_from_ast,
)
from infrastructure.reporting.native_pdf_whole_semantic_references import _math_blockers


@pytest.mark.timeout(90)  # Both Pandoc calls and XeTeX must report before the outer test expires.
def test_declared_template_keeps_context_and_equation_markers_on_short_pages(tmp_path: Path) -> None:
    # Parse the same raw LaTeX declaration that must load before the declared
    # preamble uses setspace. Unrelated metadata and source prose stay out.
    source = r"""---
title: Unrelated
header-includes:
  - |
    ```{=latex}
    \usepackage{setspace}
    ```
---

# Heading $5^2$

#### Run-in $5^2$

Body $5^2$.[^one]

[^one]: Note $5^2$.

"""
    source += "Body $5^2$.\n\n$$\\frac{2_1}{3^4}$$\n\n" * 5
    ast = subprocess.run(
        ["pandoc", "--from=markdown+tex_math_dollars+raw_tex", "--to=json"],
        input=source.encode(),
        capture_output=True,
        check=True,
        timeout=15,
    ).stdout
    nodes = scientific_math_from_ast(ast)
    assert len(nodes) == 14
    assert _math_blockers(ast) == []
    template = _math_template_ast(json.loads(ast))
    assert set(json.loads(template)["meta"]) == {"header-includes"}
    assert json.loads(template)["blocks"] == []
    projected = subprocess.run(
        ["pandoc", "--from=json", "--to=latex", "--standalone"],
        input=template,
        capture_output=True,
        check=True,
        timeout=15,
    ).stdout
    header = projected.decode().split(r"\begin{document}", 1)[0]
    tex = (
        header
        + "\\setstretch{1.15}\n\\setlength{\\textheight}{160pt}\n\\begin{document}\n\\pagestyle{empty}\n"
        + _math_body(nodes)
        + "\\end{document}\n"
    )
    (tmp_path / "equations.tex").write_text(tex)
    subprocess.run(
        ["xelatex", "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "equations.tex"],
        cwd=tmp_path,
        env={**os.environ, "openin_any": "p", "openout_any": "p"},
        capture_output=True,
        check=True,
        timeout=20,
    )
    rows = reference_math_glyphs((tmp_path / "equations.pdf").read_bytes(), nodes)
    assert [row["identity"] for row in rows] == [node.identity for node in nodes]
    assert len({row["page"] for row in rows}) > 1
    for node, row in zip(nodes, rows, strict=True):
        expected = "52" if node.mode == "InlineMath" else "2134"
        assert "".join(glyph["text"] for glyph in row["glyphs"]) == expected
    heading, _, body, note = (max(g["size"] for g in row["glyphs"]) for row in rows[:4])
    assert heading > body > note


def test_template_refuses_an_extra_command_in_an_otherwise_admitted_header() -> None:
    header = {"t": "RawBlock", "c": ["latex", r"\usepackage{setspace}\newcommand\X{1}"]}
    value = {"t": "MetaList", "c": [{"t": "MetaBlocks", "c": [header]}]}
    equation = {"t": "Math", "c": [{"t": "InlineMath"}, "x"]}
    blocks = [{"t": "Para", "c": [equation, {"t": "Space"}, equation]}]
    document = {"pandoc-api-version": [1, 23, 1], "meta": {"header-includes": value}, "blocks": blocks}
    with pytest.raises(ValueError, match="unsupported header-includes"):
        _math_template_ast(document)
    # Every occurrence remains accounted for even when template preparation is unsupported.
    assert _math_blockers(json.dumps(document).encode()) == [
        f"blocks/0/c/{i}: independent equation Source interpretation unsupported: "
        "source math template has unsupported header-includes"
        for i in (0, 2)
    ]
    assert _math_blockers(json.dumps({**document, "blocks": []}).encode()) == []
    with pytest.raises(ValueError, match="metadata is invalid"):
        _math_blockers(json.dumps({**document, "meta": []}).encode())
    with pytest.raises(ValueError, match="header-includes is malformed"):
        _math_blockers(json.dumps({**document, "meta": {"header-includes": None}}).encode())


def _pdf(*pages: tuple[str, ...]) -> bytes:
    output = BytesIO()
    canvas = Canvas(output)
    for lines in pages:
        for index, line in enumerate(lines):
            canvas.drawString(48, 740 - 30 * index, line)
        canvas.showPage()
    canvas.save()
    return output.getvalue()


_FIRST = ("NATIVEBEGIN000000", "x", "NATIVEEND000000")
_SECOND = ("NATIVEBEGIN000001", "x", "NATIVEEND000001")


@pytest.mark.parametrize(
    "pages",
    [
        (_FIRST,),
        (_FIRST, _SECOND, (_FIRST[0],)),
        (_FIRST, _SECOND, _FIRST),
        (_SECOND + _FIRST,),
        (_FIRST + _SECOND[:2], _SECOND[2:]),
        (_FIRST + (_SECOND[0], _SECOND[2]),),
        ((_FIRST[0], *_SECOND, _FIRST[1], _FIRST[2]),),
    ],
    ids=["missing", "stray-start", "duplicate", "reordered", "split", "empty", "nested"],
)
def test_ambiguous_or_incomplete_equation_markers_are_rejected(pages: tuple[tuple[str, ...], ...]) -> None:
    nodes = tuple(ScientificMath(f"blocks/{i}", "x", "InlineMath", "body", "", "") for i in range(2))
    with pytest.raises(ValueError, match="source math reference"):
        reference_math_glyphs(_pdf(*pages), nodes)


def test_out_of_sequence_glyph_painted_in_the_equation_is_rejected() -> None:
    output = BytesIO()
    canvas = Canvas(output)
    canvas.drawString(60, 710, "+1")
    for index, line in enumerate(_FIRST):
        canvas.drawString(48, 740 - 30 * index, line)
    canvas.save()
    node = ScientificMath("blocks/0", "x", "InlineMath", "body", "", "")
    with pytest.raises(ValueError, match="unowned paint"):
        reference_math_glyphs(output.getvalue(), (node,))
