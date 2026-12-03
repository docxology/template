"""Real pandoc tests for convert_latex_images.lua.

Follows No Mocks Policy - all tests invoke the real pandoc binary and Lua filter.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._web_postprocess import replace_figure_alts

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FILTER_PATH = REPO_ROOT / "infrastructure" / "rendering" / "convert_latex_images.lua"
PANDOC_FORMAT = "markdown+tex_math_dollars+raw_tex+header_attributes"


def _pandoc_path() -> str:
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("pandoc not available on PATH")
    return pandoc


def _filter_path() -> Path:
    override = os.environ.get("TEMPLATE_TEST_LATEX_IMAGE_FILTER")
    if override:
        return Path(override)
    return DEFAULT_FILTER_PATH


def _run_pandoc(markdown: str) -> str:
    filter_path = _filter_path()
    assert filter_path.exists(), f"Lua filter not found: {filter_path}"

    cmd = [
        _pandoc_path(),
        "--from",
        PANDOC_FORMAT,
        "-t",
        "html5",
        f"--lua-filter={filter_path}",
    ]
    result = subprocess.run(
        cmd,
        input=markdown,
        text=True,
        capture_output=True,
        check=True,
        cwd=REPO_ROOT,
    )
    return result.stdout


FIGURE_FORMS = ("block", "inline", "paragraph")
FIGURE_IMAGE = r"\includegraphics[width=0.7\textwidth]{figures/plot.png}"


def _figure_markdown(form: str, label_commands: str, *, caption: bool = False) -> str:
    commands = [FIGURE_IMAGE]
    if caption:
        commands.append(r"\caption{A test caption.}")
    if label_commands:
        commands.append(label_commands)
    if form == "inline":
        return f"Before `{''.join(commands)}`{{=tex}} after.\n"
    commands = [r"\begin{figure}", *commands, r"\end{figure}"]
    if form == "paragraph":
        return " ".join(f"`{command}`{{=tex}}" for command in commands) + "\n"
    return "\n".join(commands) + "\n"


@pytest.fixture
def figure_registry(tmp_path: Path) -> Path:
    path = tmp_path / "figure_registry.json"
    path.write_text(
        json.dumps({"fig:plot": {"filename": "plot.png", "alt_text": "Registered plot alternative."}}),
        encoding="utf-8",
    )
    return path


class TestConvertLatexImagesFilter:
    """Exercise the real pandoc Lua filter without mocks."""

    @pytest.mark.parametrize(
        ("width_expr", "expected_width"),
        [
            ("0.8\\textwidth", "80%"),
            ("0.9\\textwidth", "90%"),
            ("0.7\\textwidth", "70%"),
            ("0.55\\textwidth", "55%"),
            ("0.625\\textwidth", "62.5%"),
            ("\\textwidth", "100%"),
            ("bogus\\textwidth", "100%"),
        ],
    )
    def test_raw_inline_textwidth_widths_emit_single_percent(self, width_expr: str, expected_width: str) -> None:
        markdown = f"`\\includegraphics[width={width_expr}]{{figures/plot.png}}`{{=tex}}\n"

        html = _run_pandoc(markdown)

        assert f"max-width: {expected_width};" in html
        assert "%%" not in html

    def test_raw_inline_caption_in_same_node_emits_figure_with_cleaned_caption(self) -> None:
        markdown = (
            "Prefix "
            "`\\includegraphics[width=0.55\\textwidth]{figures/plot.png}"
            "\\caption{Inline cap with \\eqref{eq:x} and \\ref{fig:y}}`{=tex} "
            "suffix\n"
        )

        html = _run_pandoc(markdown)

        assert '<figure class="figure"><img ' in html
        assert "max-width: 55%;" in html
        assert "<figcaption>Inline cap with (Equation) and (Ref)</figcaption>" in html
        assert "%%" not in html

    def test_raw_block_figure_with_caption_emits_figcaption_and_cleaned_refs(self) -> None:
        markdown = (
            "\\begin{figure}\n"
            "\\centering\n"
            "\\includegraphics[width=0.7\\textwidth]{figures/plot.png}\n"
            "\\caption{A test caption with \\eqref{eq:one} and \\ref{fig:two}.}\n"
            "\\label{fig:plot}\n"
            "\\end{figure}\n"
        )

        html = _run_pandoc(markdown)

        assert '<figure id="fig:plot" class="figure"><img ' in html
        assert "max-width: 70%;" in html
        assert "<figcaption>A test caption with (Equation) and (Ref).</figcaption>" in html
        assert '<div class="figure">' not in html
        assert "%%" not in html

    def test_raw_block_standalone_image_keeps_bare_div_output(self) -> None:
        markdown = f"```{{=tex}}\n{FIGURE_IMAGE}\n```\n"

        html = _run_pandoc(markdown)

        assert '<div class="figure"><img ' in html
        assert "max-width: 70%;" in html
        assert "<figcaption>" not in html

    @pytest.mark.parametrize("form", FIGURE_FORMS)
    @pytest.mark.parametrize("caption", (False, True))
    def test_authored_figure_id_binds_registry_alt(self, figure_registry: Path, form: str, caption: bool) -> None:
        markdown = _figure_markdown(form, r"\label{fig:plot}", caption=caption)

        html = _run_pandoc(markdown)
        validated = replace_figure_alts(html, registry_path=figure_registry)

        assert validated.count('<figure id="fig:plot"') == 1
        assert 'alt="Registered plot alternative."' in validated
        assert ("<figcaption>A test caption.</figcaption>" in validated) == caption
        if form == "inline":
            assert "<p>Before</p>" in validated
            assert "<p>after.</p>" in validated

    def test_latex_raw_inline_without_options_keeps_its_figure_id(self) -> None:
        markdown = "`\\includegraphics{figures/plot.png}\\label {fig:plot}`{=latex}\n"

        html = _run_pandoc(markdown)

        assert '<figure id="fig:plot" class="figure">' in html
        assert "max-width: 100%;" in html
        assert "<figcaption>" not in html

    @pytest.mark.parametrize("form", FIGURE_FORMS)
    @pytest.mark.parametrize(("label", "reported"), (("fig:wrong", "fig:wrong"), ("fig:bad label", "unlabeled")))
    def test_registry_rejects_mismatched_or_malformed_label(
        self, figure_registry: Path, form: str, label: str, reported: str
    ) -> None:
        html = _run_pandoc(_figure_markdown(form, rf"\label{{{label}}}"))

        with pytest.raises(RenderingError, match=f"Rendered figure label/path mismatch: {reported} != fig:plot"):
            replace_figure_alts(html, registry_path=figure_registry)

    def test_registry_rejects_uncaptioned_figure_with_missing_label(self, figure_registry: Path) -> None:
        html = _run_pandoc(_figure_markdown("block", ""))

        with pytest.raises(RenderingError, match="Rendered figure label/path mismatch: unlabeled != fig:plot"):
            replace_figure_alts(html, registry_path=figure_registry)

    @pytest.mark.parametrize("form", FIGURE_FORMS)
    def test_rejects_multiple_labels_in_one_figure(self, form: str) -> None:
        markdown = _figure_markdown(form, r"\label{fig:plot}\label{fig:second}")

        with pytest.raises(subprocess.CalledProcessError) as error:
            _run_pandoc(markdown)

        assert "Multiple authored labels in one LaTeX figure" in error.value.stderr

    @pytest.mark.parametrize(
        ("first", "second"),
        (
            ("block", "block"),
            ("inline", "inline"),
            ("paragraph", "paragraph"),
            ("block", "inline"),
            ("inline", "paragraph"),
            ("paragraph", "block"),
        ),
    )
    def test_rejects_duplicate_label_across_figure_forms(self, first: str, second: str) -> None:
        label = r"\label{fig:plot}"
        markdown = _figure_markdown(first, label) + "\n" + _figure_markdown(second, label)

        with pytest.raises(subprocess.CalledProcessError) as error:
            _run_pandoc(markdown)

        assert "Duplicate authored LaTeX figure label: fig:plot" in error.value.stderr
