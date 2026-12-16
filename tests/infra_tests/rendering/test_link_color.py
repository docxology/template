"""Project link colors travel through the renderer, never through authored text."""

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from infrastructure.core.config.schema import generate_manuscript_config_schema
from infrastructure.rendering._pdf_combined_latex import postprocess_latex
from infrastructure.rendering._pdf_combined_preamble import inject_latex_preamble
from infrastructure.rendering.config import RenderingConfig
from infrastructure.rendering.pdf_renderer import PDFRenderer
from infrastructure.rendering.web_renderer import WebRenderer


@pytest.mark.parametrize("value", ["#000000", "#174e82", "#Af09Bd", "#FFFFFF"])
def test_project_link_color(value: str) -> None:
    project = yaml.safe_load(f'render:\n  link_color: "{value}"\n')
    Draft202012Validator(generate_manuscript_config_schema()).validate(project)
    assert RenderingConfig.from_project_config(project, env={}).link_color == value.upper()
    assert RenderingConfig(link_color=value).link_color == value.upper()


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        123456,
        ["#FFFFFF"],
        "",
        "red",
        "#abc",
        "123456",
        "#ABCDEF00",
        "#12345g",
        "#FFFFFF\n",
        " #123456",
        r"#123456}\input{file}",
        "#123456;</style>",
    ],
)
def test_reject_invalid_link_color(value: object) -> None:
    project = {"render": {"link_color": value}}
    assert not Draft202012Validator(generate_manuscript_config_schema()).is_valid(project)
    with pytest.raises(ValueError, match=r"render\.link_color"):
        RenderingConfig.from_project_config(project, env={})
    if isinstance(value, str):
        with pytest.raises(ValueError, match=r"render\.link_color"):
            RenderingConfig(link_color=value)


def test_unquoted_hash_is_not_an_omission() -> None:
    assert RenderingConfig.from_project_config({"render": {}}, env={}).link_color is None
    with pytest.raises(ValueError, match=r"render\.link_color"):
        RenderingConfig.from_project_config(yaml.safe_load("render:\n  link_color: #174E82"), env={})


def test_color_applies_after_preamble_and_preserves_pdf_body(tmp_path: Path) -> None:
    (tmp_path / "preamble.md").write_text("```latex\n\\hypersetup{allcolors=blue}\n```\n", encoding="utf-8")
    tex = postprocess_latex(
        r"\documentclass{article}\hypersetup{hidelinks,}"
        "\n"
        r"\begin{document}"
        "\n"
        r"\textcolor{red}{red} \url{https://example.org/red}\end{document}"
    )
    original = inject_latex_preamble(tex, tmp_path)
    changed = inject_latex_preamble(tex, tmp_path, link_color="#174e82")
    assert "linkcolor=red" in original and "TemplateLinkColor" not in original
    preamble, body = changed.split(r"\begin{document}")
    assert body == original.split(r"\begin{document}")[1]
    definition = r"\definecolor{TemplateLinkColor}{HTML}{174E82}"
    setup = r"\hypersetup{colorlinks=true,allcolors=TemplateLinkColor}"
    assert preamble.index("allcolors=blue") < preamble.index(definition) < preamble.index(setup)


@pytest.mark.requires_latex
@pytest.mark.slow
@pytest.mark.timeout(60)
def test_combined_pdf_uses_project_color(tmp_path: Path, skip_if_no_latex: None) -> None:
    if not shutil.which("pandoc") or not shutil.which("xelatex"):
        pytest.skip("The combined PDF requires Pandoc and XeLaTeX")
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    source = manuscript / "01_intro.md"
    source.write_text("# Links\n\n[Reference](https://example.org/red)\n", encoding="utf-8")
    pdf_dir = tmp_path / "output" / "pdf"
    pdf_dir.mkdir(parents=True)
    config = RenderingConfig.from_project_config({"render": {"link_color": "#174e82"}}, env={})
    renderer = PDFRenderer(
        replace(
            config, manuscript_dir=str(manuscript), pdf_dir=str(pdf_dir), figures_dir=str(pdf_dir.parent / "figures")
        )
    )
    pdf = renderer.render_combined([source], manuscript)
    assert pdf.read_bytes().startswith(b"%PDF")
    tex = (pdf_dir / "_combined_manuscript.tex").read_text(encoding="utf-8")
    assert r"\definecolor{TemplateLinkColor}{HTML}{174E82}" in tex
    assert "https://example.org/red" in tex


@pytest.mark.timeout(60)
@pytest.mark.skipif(not shutil.which("pandoc"), reason="HTML rendering needs Pandoc")
def test_color_reaches_html_index_sections_and_preview(tmp_path: Path) -> None:
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    source = manuscript / "01_intro.md"
    source.write_text("# Links\n\n[Reference](https://example.org/red)\n", encoding="utf-8")
    assets = tmp_path / "output"
    config = RenderingConfig.from_project_config({"render": {"link_color": "#174e82"}}, env={})
    renderer = WebRenderer(
        replace(config, manuscript_dir=str(manuscript), output_dir=str(assets), web_dir=str(assets / "web"))
    )
    index = renderer.render_combined([source], manuscript)
    section = index.with_name("manuscript__01_intro.html").read_text(encoding="utf-8")
    preview = renderer.render(source).read_text(encoding="utf-8")
    for html in (index.read_text(encoding="utf-8"), section, preview):
        assert 'href="https://example.org/red"' in html
        assert "a, a:visited, .toc a, #TOC a { color: #174E82; }" in html
        assert ".skip-link:visited" in html and "a:focus-visible" in html


def test_styles_validate_direct_inputs_and_keep_default_css(tmp_path: Path) -> None:
    page = tmp_path / "index.html"
    page.write_text("<html><head></head><body></body></html>", encoding="utf-8")
    with pytest.raises(ValueError, match=r"render\.link_color"):
        WebRenderer._embed_css(page, link_color="#123456;</style>")
    with pytest.raises(ValueError, match=r"render\.link_color"):
        inject_latex_preamble("preamble\n\\begin{document}", tmp_path, link_color=r"#123456}\input{x}")
    WebRenderer._embed_css(page)
    html = page.read_text(encoding="utf-8")
    assert "#b91c1c" in html and "#8f1d1d" in html
    assert "a, a:visited, .toc a, #TOC a {" not in html
