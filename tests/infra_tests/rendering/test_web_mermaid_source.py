"""Real Pandoc controls for position-bound Web Mermaid source selection."""

from __future__ import annotations

from hashlib import sha256
import shutil
import subprocess

import pytest

from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, portable_mermaid_figure_markdown
from infrastructure.rendering._web_mermaid_source import project_web_mermaid_figures, web_mermaid_sources
from infrastructure.rendering._web_source_context import compose_web_source_context, split_canonical_html

_CANONICAL = "markdown+tex_math_dollars+raw_tex+header_attributes"
_POSITIONED = "commonmark_x+sourcepos"
_DSL = "graph TD\nA --> B"
_DEMO = f"````markdown\n```mermaid\n{_DSL}\n```\n````"
_DIAGRAM = (
    f"```mermaid\n{_DSL}\n```\n"
    '<!-- alt: One "source" node connects to the reader. -->\n\n'
    "*Visible **diagram** caption.*"
)


@pytest.fixture
def pandoc() -> str:
    executable = shutil.which("pandoc")
    if executable is None:
        pytest.skip("requires Pandoc Markdown and CommonMark source positions")
    return executable


def _parse(pandoc: str, content: str, dialect: str = _CANONICAL, output: str = "json") -> bytes:
    return subprocess.check_output((pandoc, "-f", dialect, "-t", output), input=content.encode(), timeout=20)


def test_uses_exact_position_when_literal_example_has_the_same_dsl(pandoc: str) -> None:
    docs = (
        f"# Démonstration\n\n{_DEMO}\n".encode(),
        f"# Reader\n\n::: {{#diagram-owner}}\n\n{_DIAGRAM}\n\n:::\n".encode(),
    )
    content = compose_web_source_context(docs)
    canonical, positioned = _parse(pandoc, content), _parse(pandoc, content, _POSITIONED)
    [source] = web_mermaid_sources(content, canonical, positioned)
    key = sha256(_DSL.encode()).hexdigest()
    target = f"../figures/mermaid_inline/web/inline_mermaid_0002_{key[:12]}.png"

    assert source.producer_ordinal == 2
    assert source.source_range == (content.index(_DIAGRAM), content.index(_DIAGRAM) + len(_DIAGRAM))
    assert source.original_dsl_sha256 == source.normal_dsl_sha256 == key
    assert source.input_sha256 == sha256(content.encode()).hexdigest()
    assert source.raster_uri == target
    projected = project_web_mermaid_figures(content, canonical, positioned, {source: target})
    assert _DEMO in projected and _DIAGRAM not in projected

    old_lexical = _MERMAID_BLOCK_RE.sub(lambda match: portable_mermaid_figure_markdown(match, "legacy.png"), content)
    assert _DEMO not in old_lexical
    rendered = subprocess.check_output(
        (pandoc, "-f", _CANONICAL, "-t", "html5", "--standalone", "--metadata=title:Fixture"),
        input=projected.encode(),
        timeout=20,
    ).decode()
    combined, (unrelated, owner) = split_canonical_html(rendered, docs)
    assert f'src="{target}"' not in unrelated
    for output in (combined, owner):
        assert output.count(f'src="{target}"') == 1
        assert "<figure>" in output and "<figcaption>" in output
        assert "Visible <strong>diagram</strong> caption." in output
        assert 'alt="One &quot;source&quot; node connects to the reader."' in output
    assert 'id="diagram-owner"' in owner


def test_repeat_assets_and_fallbacks_remain_distinct(pandoc: str) -> None:
    first = _DIAGRAM.replace("Visible", "First")
    second = _DIAGRAM.replace("Visible", "Second")
    content = f"{first}\n\n{second}\n"
    canonical, positioned = _parse(pandoc, content), _parse(pandoc, content, _POSITIONED)
    a, b = web_mermaid_sources(content, canonical, positioned)

    assert a.original_dsl_sha256 == b.original_dsl_sha256 and a.source_range != b.source_range
    assert a.raster_uri != b.raster_uri
    assert project_web_mermaid_figures(content, canonical, positioned, {}) == content
    partial = project_web_mermaid_figures(content, canonical, positioned, {b: b.raster_uri})
    assert partial.startswith(first) and a.raster_uri not in partial
    assert second not in partial and partial.count(b.raster_uri) == 1
    with pytest.raises(ValueError, match="exact current source"):
        project_web_mermaid_figures(content, canonical, positioned, {b: a.raster_uri})


@pytest.mark.parametrize("uri", ["../../secret.png", "https://example.com/diagram.png", "../figures/unbound.png"])
def test_refuses_other_raster_uris(pandoc: str, uri: str) -> None:
    content = _DIAGRAM + "\n"
    canonical, positioned = _parse(pandoc, content), _parse(pandoc, content, _POSITIONED)
    [source] = web_mermaid_sources(content, canonical, positioned)
    with pytest.raises(ValueError, match="exact current source"):
        project_web_mermaid_figures(content, canonical, positioned, {source: uri})


def test_refuses_a_source_position_parse_from_different_bytes(pandoc: str) -> None:
    content = _DIAGRAM + "\n"
    canonical = _parse(pandoc, content)
    positioned = _parse(pandoc, content.replace("A --> B", "A --> C"), _POSITIONED)
    with pytest.raises(ValueError, match="Mermaid roster"):
        web_mermaid_sources(content, canonical, positioned)


def test_prefixed_fence_and_literal_example_remain_source(pandoc: str) -> None:
    quoted = "\n".join(f"> {line}" for line in _DIAGRAM.splitlines())
    for content in (_DEMO + "\n", quoted + "\n"):
        canonical, positioned = _parse(pandoc, content), _parse(pandoc, content, _POSITIONED)
        assert web_mermaid_sources(content, canonical, positioned) == ()
        assert project_web_mermaid_figures(content, canonical, positioned, {}) == content
