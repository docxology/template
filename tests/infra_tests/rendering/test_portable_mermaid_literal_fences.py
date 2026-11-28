"""Portable Mermaid rendering keeps tutorial fences and indented code literal."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, replace_inline_mermaid
from infrastructure.rendering.chrome import resolve_chrome_executable

_EXAMPLE = "````markdown\n```mermaid\ngraph TD\nDocExample --> DocSyntax\n```\n````\n"
_INDENTED_EXAMPLE = "    ```mermaid\n    graph TD\n    Indented --> Code\n    ```\n"
_DIAGRAM = "\n```MERMAID\ngraph TD\nAuthor --> Reader\n```\n\n*Actual diagram.*\n"


@pytest.mark.parametrize("line_end", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_only_known_literal_mermaid_examples_are_excluded_from_portable_projection(line_end: str) -> None:
    from infrastructure.rendering._pdf_mermaid import _portable_literal_code_ranges

    source = (_EXAMPLE + "\n" + _INDENTED_EXAMPLE + "\n" + _DIAGRAM).replace("\n", line_end)
    ranges = _portable_literal_code_ranges(source)
    starts = [match.start() for match in _MERMAID_BLOCK_RE.finditer(source)]
    assert len(starts) == 3
    assert [any(start <= match < end for start, end in ranges) for match in starts] == [True, True, False]


def test_unclosed_commonmark_fence_does_not_claim_a_portable_literal_range() -> None:
    from infrastructure.rendering._pdf_mermaid import _portable_literal_code_ranges

    assert _portable_literal_code_ranges(_EXAMPLE.removesuffix("````\n")) == ()


def test_portable_projection_keeps_mermaid_tutorial_literal_and_native_ordinals(tmp_path: Path) -> None:
    chrome = resolve_chrome_executable()
    if chrome is None or shutil.which("mmdc") is None or shutil.which("node") is None:
        pytest.skip("requires real Mermaid CLI, Node and Chrome")
    manuscript = tmp_path / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / ".puppeteer.json").write_text(json.dumps({"executablePath": str(chrome)}), encoding="utf-8")

    source = _EXAMPLE + _DIAGRAM
    native = replace_inline_mermaid(source, manuscript)
    projected = replace_inline_mermaid(source, manuscript, include_portable=True)
    pngs = sorted((tmp_path / "output/figures/mermaid_inline").glob("inline_mermaid_*.png"))
    assert len(pngs) == native.diagrams_rendered == projected.diagrams_rendered == 2
    assert projected.content == native.content
    assert projected.portable_content is not None and projected.portable_content.startswith(_EXAMPLE)
    assert pngs[0].name.startswith("inline_mermaid_0001_") and pngs[0].name not in projected.portable_content
    assert pngs[1].name.startswith("inline_mermaid_0002_") and pngs[1].name in projected.portable_content
    assert projected.diagram_png_sha256 == (hashlib.sha256(pngs[1].read_bytes()).hexdigest(),)
