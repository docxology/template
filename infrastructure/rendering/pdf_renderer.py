"""PDF Rendering module."""

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import yaml

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._paper_frontmatter import PaperLayout, admit_paper_layout
from infrastructure.rendering._paper_frontmatter_render import place_frontmatter_latex
from infrastructure.core.logging.constants import BANNER_WIDTH
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._pdf_combined_pandoc import build_pandoc_tex_command, run_pandoc_conversion
from infrastructure.rendering._pdf_combined_bibliography import discover_manuscript_bib_paths, inject_bibliography
from infrastructure.rendering._pdf_combined_latex import fix_starred_section_nameref_labels, postprocess_latex
from infrastructure.rendering._pdf_combined_preamble import inject_latex_preamble
from infrastructure.rendering._pdf_combined_markdown import preprocess_combined_markdown
from infrastructure.rendering._pdf_combined_prevalidate import (
    prevalidate_markdown,
    prevalidate_for_render,
    verify_figure_references,
)
from infrastructure.rendering._pdf_graphical_abstract import graphical_abstract_markdown
from infrastructure.transmission.transmission_bookends import transmission_bookends_enabled
from infrastructure.rendering._pdf_figure_paths import fix_figure_paths
from infrastructure.rendering._pdf_latex_pipeline import (
    compile_latex_manuscript,
)
from infrastructure.rendering._pdf_markdown_combine import combine_manuscript_markdown_sections
from infrastructure.rendering._pdf_figure_alts import apply_pdf_figure_alts
from infrastructure.rendering._pdf_svg_graphics import (
    normalize_svg_includes,
    project_svg_graphics,
    prune_svg_derivatives,
)
from infrastructure.rendering._pdf_title_page_config import (
    _graphical_abstract_options,
    _load_render_config,
    _rendering_options,
)
from infrastructure.rendering.config import RenderingConfig
from infrastructure.rendering.latex_utils import compile_latex
from infrastructure.rendering.security import subprocess_options
from infrastructure.validation.content.figure_validator import (
    validate_configured_cover_accessibility,
)

logger = get_logger(__name__)


def _pdf_tagging_options(manuscript_dir: Path) -> tuple[bool, str]:
    config_path = manuscript_dir / "config.yaml"
    if not config_path.is_file():
        return False, "en"
    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return False, "en"
    metadata = config.get("metadata") if isinstance(config, dict) else None
    if not isinstance(metadata, dict):
        return False, "en"
    language = str(metadata.get("language") or "en")
    if re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language) is None:
        language = "en"
    return bool(metadata.get("tagged_pdf", False)), language


def _combined_latex_compiler(configured: str, *, tagged_pdf: bool) -> str:
    return "lualatex" if tagged_pdf else configured


class PDFRenderer:
    """Handles PDF generation logic."""

    def __init__(
        self,
        config: RenderingConfig,
        *,
        executable_resolver: Callable[[str], str | None] = shutil.which,
        process_runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    ):
        """Initialize the PDF renderer with configuration."""
        self.config = config
        self.executable_resolver = executable_resolver
        self.process_runner = process_runner

    def _markdown_pdf_engines(self) -> list[str]:
        candidates = [self.config.latex_compiler, "xelatex", "lualatex", "pdflatex"]
        engines: list[str] = []
        for engine in candidates:
            if engine and engine not in engines and self.executable_resolver(engine):
                engines.append(engine)
        return engines

    def render(self, source_file: Path, output_name: str | None = None) -> Path:
        """Render manuscript to PDF.

        This assumes source_file is a LaTeX file or Markdown file to be converted.
        For this implementation, we focus on LaTeX compilation.
        """
        if source_file.suffix == ".tex":
            return compile_latex(
                source_file,
                Path(self.config.pdf_dir),
                compiler=self.config.latex_compiler,
                security_profile=self.config.security(),
            )

        # Use Markdown rendering for .md files
        if source_file.suffix == ".md":
            return self.render_markdown(source_file)

        raise RenderingError(
            f"Unsupported file format for rendering: {source_file.suffix}",
            context={"source_file": str(source_file), "supported_formats": [".tex", ".md"]},
        )

    def render_markdown(self, source_file: Path, output_name: str | None = None) -> Path:
        """Render a single markdown file to PDF using Pandoc.

        Args:
            source_file: Path to markdown file
            output_name: Optional custom output filename

        Returns:
            Path to generated PDF file

        Raises:
            RenderingError: If Pandoc rendering fails
        """
        profile = self.config.security()
        if profile.untrusted:
            raise RenderingError("Untrusted PDF rendering requires an operating-system filesystem sandbox")

        output_dir = Path(self.config.pdf_dir)
        output_file = output_dir / (output_name or f"{source_file.stem}.pdf")
        profile.validate_output(output_file)
        profile.validate_source(source_file)
        profile.prepare_output_directory(output_dir)

        # Build resource paths to help pandoc find figures
        resource_paths = []
        manuscript_dir = Path(self.config.manuscript_dir)
        figures_dir = Path(self.config.figures_dir)

        if manuscript_dir.exists():
            resource_paths.extend(["--resource-path", str(manuscript_dir)])
        if figures_dir.exists():
            resource_paths.extend(["--resource-path", str(figures_dir)])

        logger.debug(f"Rendering markdown to PDF: {source_file.name} -> {output_file.name}")

        if self.executable_resolver(self.config.pandoc_path) is None:
            raise RenderingError(
                f"Pandoc not found: {self.config.pandoc_path}",
                context={"source": str(source_file), "target": str(output_file)},
            )

        engines = self._markdown_pdf_engines()
        if not engines:
            raise RenderingError(
                "No LaTeX PDF engine found for markdown rendering",
                context={"source": str(source_file), "target": str(output_file)},
            )

        errors: list[str] = []
        timeout = 8 if os.environ.get("PYTEST_CURRENT_TEST") else 600
        for engine in engines:
            if output_file.exists():
                output_file.unlink()
            cmd = [
                self.config.pandoc_path,
                str(source_file),
                "-o",
                str(output_file),
                f"--pdf-engine={engine}",
                "--standalone",
            ]
            cmd.extend(resource_paths)
            try:
                self.process_runner(  # nosec B603
                    cmd,
                    check=True,
                    capture_output=True,
                    text=True,
                    **subprocess_options(profile, timeout),
                )
                return output_file
            except subprocess.CalledProcessError as e:
                errors.append(f"{engine}: {e.stderr.strip() if e.stderr else 'unknown error'}")

        raise RenderingError(
            "Failed to render markdown to PDF with available engines",
            context={"source": str(source_file), "target": str(output_file), "engines": engines, "errors": errors},
        )

    def render_combined(
        self,
        source_files: list[Path],
        manuscript_dir: Path,
        project_name: str = "project",
        *,
        paper_layout: PaperLayout | None = None,
    ) -> Path:
        """Render multiple markdown files as a combined PDF.

        Combines all source files, applies preamble, and generates a single PDF.

        Args:
            source_files: List of markdown files in order
            manuscript_dir: Directory containing manuscript files
            project_name: Name of the project for filename generation

        Returns:
            Path to generated combined PDF

        Raises:
            RenderingError: If combination or rendering fails
        """

        if self.config.security().untrusted:
            raise RenderingError("Combined PDF rendering requires the trusted-local profile")

        layout = admit_paper_layout(manuscript_dir, tuple(source_files), paper_layout)
        source_files = list(layout.complete)

        logger.info("\n" + "=" * BANNER_WIDTH)
        logger.info("COMBINED MANUSCRIPT RENDERING")
        logger.info("=" * BANNER_WIDTH)
        logger.info(f"Combining {len(source_files)} section(s):")
        for i, md_file in enumerate(source_files, 1):
            size_kb = md_file.stat().st_size / 1024
            logger.info(f"  [{i:>2}/{len(source_files)}] {md_file.name:<40} ({size_kb:>6.1f} KB)")

        total_size_kb = sum(f.stat().st_size for f in source_files) / 1024
        logger.info(f"  {'Total input size:':<48} ({total_size_kb:>6.1f} KB)")
        logger.info("=" * BANNER_WIDTH + "\n")

        output_dir = Path(self.config.pdf_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        project_basename = Path(project_name).name
        output_file = output_dir / f"{project_basename}_combined.pdf"

        project_config, project_config_file = _load_render_config(manuscript_dir)
        tagged_pdf, language = _pdf_tagging_options(manuscript_dir)
        cover_accessibility_issues = validate_configured_cover_accessibility(
            project_config,
            required=tagged_pdf,
        )
        if cover_accessibility_issues:
            raise RenderingError(
                "; ".join(cover_accessibility_issues),
                context={
                    "config": str(project_config_file or manuscript_dir / "config.yaml"),
                    "tagged_pdf": tagged_pdf,
                },
            )

        graphical_abstract = _graphical_abstract_options(project_config, project_config_file)
        if graphical_abstract is not None:
            logger.info("✓ Declared graphical abstract admitted as the first front-matter figure")

        # All manuscript *.bib files: pre-render citation gate unions them when
        # bib_file=None; LaTeX/BibTeX use \bibliography{stem1,stem2,...}.
        bib_paths = discover_manuscript_bib_paths(manuscript_dir)
        bib_exists = bool(bib_paths)
        bib_stems = ",".join(p.stem for p in bib_paths) if bib_paths else "references"

        combined_tex = output_dir / "_combined_manuscript.tex"
        combined_md = output_dir / "_combined_manuscript.md"
        rendering_options = _rendering_options(project_config)
        combined_content = combine_manuscript_markdown_sections(
            source_files,
            section_breaks=rendering_options["section_breaks"],
            paper_layout=layout,
            front_matter_figure=(
                graphical_abstract_markdown(graphical_abstract, project_config_file)
                if graphical_abstract is not None and project_config_file is not None
                else None
            ),
        )

        # Write combined markdown atomically. Any failure (disk full, encoding
        # error, race between write and replace) must still remove the partial
        # .tmp file before re-raising, so the broad catch is intentional.
        _tmp = combined_md.with_suffix(combined_md.suffix + ".tmp")
        try:
            _tmp.write_text(combined_content, encoding="utf-8")
            _tmp.replace(combined_md)
        except Exception:  # noqa: BLE001 — atomic-write cleanup; re-raised below
            _tmp.unlink(missing_ok=True)
            raise
        logger.debug(f"Combined markdown written to: {combined_md} ({len(combined_content)} characters)")

        # Step 1: Preprocess markdown (Mermaid, figure paths, optional manuscript_vars.yaml)
        combined_content, n_mermaid, n_fig_paths, n_vars = preprocess_combined_markdown(
            combined_content, manuscript_dir=manuscript_dir
        )
        if n_fig_paths or n_mermaid or n_vars:
            combined_md.write_text(combined_content, encoding="utf-8")

        # Step 2: Pre-validate markdown — first the source set (hard gate
        # for Pandoc-pitfall patterns and undefined citations), then the
        # combined file (brace balance).
        prevalidate_for_render(
            source_files,
            bib_file=None,
        )
        logger.info("Converting combined markdown to LaTeX...")
        logger.debug(f"Combined markdown file: {combined_md}")
        _validation_errors, md_content = prevalidate_markdown(combined_md)

        # Step 3: Run Pandoc markdown→LaTeX conversion
        pandoc_cmd = build_pandoc_tex_command(self.config, combined_md, combined_tex, manuscript_dir)
        run_pandoc_conversion(pandoc_cmd, combined_md, source_files, md_content)

        # Step 4: Post-process LaTeX (lmodern, hidelinks, math delimiters)
        tex_content = normalize_svg_includes(combined_tex.read_text(encoding="utf-8"))
        latex_compiler = _combined_latex_compiler(
            self.config.latex_compiler,
            tagged_pdf=tagged_pdf,
        )
        if shutil.which(latex_compiler) is None:
            raise RenderingError(
                f"LaTeX compiler not found: {latex_compiler}",
                context={"tagged_pdf": tagged_pdf, "source": str(combined_tex)},
            )
        tex_content = postprocess_latex(
            tex_content,
            tagged_pdf=tagged_pdf,
            language=language,
            figure_height_fraction=rendering_options["figure_height_fraction"],
            front_matter_figure_height_fraction=(
                rendering_options["front_matter_figure_height_fraction"] if graphical_abstract is not None else None
            ),
        )

        # Step 5: Fix figure paths for LaTeX compilation
        tex_content = fix_figure_paths(tex_content, manuscript_dir, output_dir)
        tex_content = apply_pdf_figure_alts(
            tex_content,
            Path(self.config.figures_dir) / "figure_registry.json",
            tagged_pdf=tagged_pdf,
        )

        # Step 6: Inject preamble and title page
        config_path = manuscript_dir / "config.yaml"
        bookends_enabled = transmission_bookends_enabled(config_path) if config_path.is_file() else False
        tex_content = inject_latex_preamble(
            tex_content,
            manuscript_dir,
            skip_title_page=bookends_enabled,
            paper_frontmatter=bool(layout.frontmatter),
            link_color=self.config.link_color,
        )
        if layout.frontmatter:
            tex_content = place_frontmatter_latex(
                tex_content, layout, rendering_options["front_matter_figure_height_fraction"]
            )

        # Step 7: Inject bibliography
        tex_content = inject_bibliography(
            tex_content,
            bib_exists,
            bib_stems=bib_stems,
            before_end_transmission=bookends_enabled,
        )

        # Step 8: Repair starred-section \\nameref titles after preamble injection
        # (titlesec from preamble.md must be present before the guard runs).
        tex_content, _nameref_fixes = fix_starred_section_nameref_labels(tex_content)

        # Figure metadata is keyed to the authored path. Bind it before
        # adapting SVG includes to native graphics for the LaTeX toolchain.
        figures_dir = Path(self.config.figures_dir)
        verify_figure_references(tex_content, figures_dir)
        tex_content = project_svg_graphics(
            tex_content,
            output_dir,
            (manuscript_dir, figures_dir, output_dir.parent / "audit_figures"),
        )

        # Write final .tex file atomically. Any failure (disk full, encoding
        # error, race between write and replace) must still remove the partial
        # .tmp file before re-raising, so the broad catch is intentional.
        _tmp = combined_tex.with_suffix(combined_tex.suffix + ".tmp")
        try:
            _tmp.write_text(tex_content, encoding="utf-8")
            _tmp.replace(combined_tex)
        except Exception:  # noqa: BLE001 — atomic-write cleanup; re-raised below
            _tmp.unlink(missing_ok=True)
            raise

        # Step 9: Compile LaTeX to PDF with the selected multi-pass engine
        pdf = compile_latex_manuscript(
            combined_tex=combined_tex,
            combined_md=combined_md,
            output_dir=output_dir,
            output_file=output_file,
            bib_files=bib_paths,
            bib_exists=bib_exists,
            source_files=source_files,
            latex_compiler=latex_compiler,
        )
        prune_svg_derivatives(tex_content, output_dir)
        return pdf
