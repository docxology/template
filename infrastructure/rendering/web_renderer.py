"""Web/HTML rendering module."""

import hashlib
import os
import re
import secrets
import shutil
import stat
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._paper_frontmatter import PaperLayout, admit_paper_layout
from infrastructure.rendering._paper_frontmatter_render import place_frontmatter_html
from infrastructure.core.files.secure_write import atomic_write_text_confined
from infrastructure.core.logging.constants import BANNER_WIDTH
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._bibliography import pandoc_bibliography_args, resolve_bibliography
from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE
from infrastructure.rendering._web_mermaid_source import web_mermaid_parser_arguments
from infrastructure.rendering._web_mermaid_writer import prepare_web_mermaid_writer
from infrastructure.rendering.manuscript_composition import write_manuscript_composition
from infrastructure.rendering._pandoc_filters import combined_html_lua_filters, formalism_filter_args
from infrastructure.rendering._untrusted_web import PreparedWeb, prepare_web_sources, render_prepared_web
from infrastructure.rendering.config import RenderingConfig
from infrastructure.rendering.combined_native_commands import html_combined_command, html_metadata_arguments
from infrastructure.rendering.native_render_custody import native_render_custody
from infrastructure.rendering.security import subprocess_options
import infrastructure.rendering._web_postprocess as web_postprocess
from infrastructure.rendering._web_markdown_preprocess import (
    html_safe_markdown,
    html_theorem_blocks,
)
from infrastructure.rendering._web_source_context import (
    WEB_PAPER_SOURCE_ALGORITHM,
    WEB_SOURCE_ALGORITHM,
    compose_web_source_context,
    split_canonical_html,
)
from infrastructure.transmission.transmission_bookends import is_transmission_bookend

logger = get_logger(__name__)

_MATHJAX_URL = web_postprocess.MATHJAX_URL
_MATHJAX_INTEGRITY = web_postprocess.MATHJAX_INTEGRITY
_MATHJAX_FONT_URL = web_postprocess.MATHJAX_FONT_URL
_MATHJAX_DYNAMIC_PREFIX = web_postprocess.MATHJAX_DYNAMIC_PREFIX


class WebRenderer:
    """Handles HTML generation."""

    def __init__(self, config: RenderingConfig):
        """Initialize the web renderer with configuration."""
        self.config = config

    def render(self, source_file: Path) -> Path:
        """Render markdown to HTML."""
        output_dir = Path(self.config.web_dir)
        output_file = self._output_file_for_source(source_file)
        profile = self.config.security()
        if profile.untrusted:
            prepared = prepare_web_sources(Path(self.config.manuscript_dir), (source_file,), bibliographies=False)
            return render_prepared_web(self.config, prepared, (output_file,))
        profile.validate_output(output_file)
        profile.validate_source(source_file)
        profile.prepare_output_directory(output_dir)

        # Apply the same web-only markdown pass used for the combined build so
        # per-section HTML resolves Pandoc ``[@key]`` citations and raw-LaTeX
        # spans instead of emitting them literally (the HTML writer, unlike the
        # citeproc PDF path, leaves them untouched).
        with TemporaryDirectory(prefix=".web-source-", dir=output_dir) as temporary_dir:
            safe_source = Path(temporary_dir) / (source_file.name + ".web.tmp")
            try:
                safe_source.write_text(
                    self._html_safe_markdown(
                        source_file.read_text(encoding="utf-8"),
                        preserve_crossrefs=True,
                    ),
                    encoding="utf-8",
                )
            except OSError as exc:
                raise RenderingError(
                    f"Failed to prepare HTML source: {exc}",
                    context={"source": str(source_file)},
                ) from exc

            # Pandoc writes the final published page directly; render to an
            # exclusive temporary target and publish by rename so a crash or
            # a planted symlink cannot leave truncated or redirected output.
            render_target = output_dir / f".{output_file.stem}.{secrets.token_hex(12)}.html.tmp"
            cmd = [
                self.config.pandoc_path,
                str(safe_source),
                "-t",
                "html5",
                "-o",
                str(render_target),
                "--standalone",
                f"--mathjax={_MATHJAX_URL}",
                # This API renders a standalone source. Final project pages are
                # replaced from the globally resolved combined edition below.
                *formalism_filter_args(),
            ]

            logger.info(f"Generating HTML from {source_file}")

            try:
                try:
                    subprocess.run(cmd, check=True, capture_output=True, text=True, **subprocess_options(profile, 600))
                    if output_file.exists():
                        os.chmod(render_target, stat.S_IMODE(output_file.stat().st_mode))
                    try:
                        os.replace(render_target, output_file)
                    except OSError as exc:
                        raise RenderingError(
                            f"Failed to publish rendered page: {exc}",
                            context={"source": str(source_file), "target": str(output_file)},
                        ) from exc
                finally:
                    render_target.unlink(missing_ok=True)
                if output_file.exists():
                    self._harden_mathjax_script(output_file, asset_mode=self.config.web_asset_mode)
                    self._embed_favicon(output_file)
                    self._write_favicon_file(output_file.parent)
                    # Per-section pages must receive the same reading-width and
                    # figure-detail styling as the combined publication page.
                    self._embed_css(output_file, link_color=self.config.link_color)
                    self._normalize_figure_paths_in_file(output_file)
                    self._enhance_accessibility(
                        output_file,
                        registry_path=Path(self.config.figures_dir) / "figure_registry.json",
                    )
                    self._add_full_resolution_figure_links(output_file)
                    self._add_responsive_image_variants(output_file)
                    self._rewrite_repository_links(output_file, {source_file: output_file.name})
                return output_file

            except subprocess.CalledProcessError as e:
                raise RenderingError(
                    f"Failed to render HTML: {e.stderr}",
                    context={"source": str(source_file)},
                ) from e

    def _output_file_for_source(self, source_file: Path) -> Path:
        """Bind nested and sanitized section names to their complete Source path."""
        output_dir = Path(self.config.web_dir)
        source = Path(os.path.abspath(source_file))
        manuscript = Path(os.path.abspath(self.config.manuscript_dir))
        try:
            identity = source.relative_to(manuscript)
            nested = len(identity.parts) > 1
        except ValueError:
            identity = source
            nested = True
        parent_name = source.parent.name
        raw_stem = f"{parent_name}__{source.stem}" if parent_name else source.stem
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_stem).strip("-._") or "section"
        if nested or safe_stem != raw_stem:
            # The reserved separator cannot occur in an unhashed safe name.
            digest = hashlib.sha256(identity.as_posix().encode("utf-8")).hexdigest()
            safe_stem = f"{safe_stem[:160]}~{digest}"
        return output_dir / f"{safe_stem}.html"

    def render_combined(
        self,
        source_files: list[Path],
        manuscript_dir: Path,
        project_name: str = "project",
        *,
        paper_layout: PaperLayout | None = None,
    ) -> Path:
        """Render multiple markdown files as a combined HTML document.

        Combines all source files, applies CSS styling, and generates a single index.html
        with table of contents and embedded CSS.

        Args:
            source_files: List of markdown files in order
            manuscript_dir: Directory containing manuscript files
            project_name: Name of the project for filename generation

        Returns:
            Path to generated combined HTML file (index.html)

        Raises:
            RenderingError: If combination or rendering fails
        """
        if self.config.security().untrusted:
            if paper_layout is not None:
                raise RenderingError("Untrusted HTML does not admit an authored paper layout")
            prepared = prepare_web_sources(manuscript_dir, tuple(source_files), bibliographies=True)
            return self._render_untrusted_combined(prepared)

        layout = admit_paper_layout(manuscript_dir, tuple(source_files), paper_layout)
        source_files = list(layout.complete)

        logger.info("\n" + "=" * BANNER_WIDTH)
        logger.info("COMBINED HTML RENDERING")
        logger.info("=" * BANNER_WIDTH)
        logger.info(f"Combining {len(source_files)} section(s):")
        for i, md_file in enumerate(source_files, 1):
            size_kb = md_file.stat().st_size / 1024
            logger.info(f"  [{i:>2}/{len(source_files)}] {md_file.name:<40} ({size_kb:>6.1f} KB)")

        total_size_kb = sum(f.stat().st_size for f in source_files) / 1024
        logger.info(f"  {'Total input size:':<48} ({total_size_kb:>6.1f} KB)")
        logger.info("=" * BANNER_WIDTH + "\n")

        output_dir = Path(self.config.web_dir)
        output_file = output_dir / "index.html"
        profile = self.config.security()
        profile.validate_output(output_file)
        for source_file in source_files:
            profile.validate_source(source_file)
        profile.prepare_output_directory(output_dir)

        # Capture the existing page's mode before removing it so the
        # replacement preserves restrictive permissions (e.g. 0600).
        existing_mode: int | None = None
        if output_file.exists():
            existing_mode = stat.S_IMODE(output_file.stat().st_mode)
            output_file.unlink()
            logger.debug(f"Removed existing output file: {output_file.name}")

        # Boundaries carry source ownership through the one canonical global
        # formalism/Crossref/citeproc run; they do not resolve references.
        combined_md = output_dir / "_combined_manuscript.md"
        try:
            source_bodies = tuple(source.read_bytes() for source in source_files)
            combined_content = self._html_safe_markdown(
                compose_web_source_context(source_bodies, len(layout.frontmatter)),
                render_citations=False,
            )
        except (OSError, UnicodeError) as exc:
            raise RenderingError("Failed to prepare complete HTML manuscript") from exc
        atomic_write_text_confined(output_dir, combined_md, combined_content)
        logger.debug(f"Combined markdown written to: {combined_md} ({len(combined_content)} characters)")
        write_manuscript_composition(
            output_dir.parents[1],
            project_name,
            source_files,
            combined_md,
            algorithm=WEB_PAPER_SOURCE_ALGORITHM if layout.frontmatter else WEB_SOURCE_ALGORITHM,
        )

        # Build pandoc command for HTML conversion
        figures_dir = Path(self.config.figures_dir)

        # The combined page is the authoritative HTML edition; publish the
        # pandoc output by rename from an exclusive temporary target.
        render_target = output_dir / f".{output_file.stem}.{secrets.token_hex(12)}.html.tmp"
        metadata = self._pandoc_metadata_args(manuscript_dir)
        crossref = shutil.which("pandoc-crossref")
        lua_filters = combined_html_lua_filters(Path(__file__).parent, has_crossref=crossref is not None)
        if crossref:
            logger.info("Using pandoc-crossref at %s for combined HTML", crossref)
        else:
            logger.warning(
                "pandoc-crossref not on PATH; @sec:/@tbl:/@fig:/@eq: will not resolve in combined HTML. "
                "Install: https://github.com/lierdakil/pandoc-crossref (e.g. brew install pandoc-crossref)"
            )

        bibliographies = resolve_bibliography(manuscript_dir)
        # The existing bibliography selector preserves ordered, unique, existing paths.
        bibliography_arguments = pandoc_bibliography_args(bibliographies)
        selected_bibliographies = [Path(value.removeprefix("--bibliography=")) for value in bibliography_arguments]
        custody = native_render_custody("native-origin rendering lacks its actual independently admitted Source owner")
        options = subprocess_options(profile, 600)
        asts: tuple[bytes, bytes] | None = None
        if _MERMAID_BLOCK_RE.search(combined_content):
            if custody is not None:
                asts = custody.web_mermaid_parser_launcher()(combined_md)
            else:
                try:
                    canonical_args, positioned_args = web_mermaid_parser_arguments()
                    parser_options = subprocess_options(profile, 60)
                    parser_input = combined_content.encode()
                    asts = (
                        subprocess.run(
                            [self.config.pandoc_path, *canonical_args],
                            input=parser_input,
                            check=True,
                            capture_output=True,
                            **parser_options,
                        ).stdout,
                        subprocess.run(
                            [self.config.pandoc_path, *positioned_args],
                            input=parser_input,
                            check=True,
                            capture_output=True,
                            **parser_options,
                        ).stdout,
                    )
                except (OSError, subprocess.SubprocessError):
                    logger.warning("Inline Mermaid source retained in HTML because the Pandoc source parse failed")
        writer_md = prepare_web_mermaid_writer(
            combined_md, combined_content, manuscript_dir, figures_dir, asts, native=custody is not None
        )
        resource_paths = [path for path in (manuscript_dir, figures_dir) if path.exists()]
        cmd = html_combined_command(
            self.config.pandoc_path,
            writer_md,
            render_target,
            _MATHJAX_URL,
            metadata,
            resource_paths,
            lua_filters,
            crossref,
            selected_bibliographies,
        )

        logger.info("Converting combined markdown to HTML...")
        logger.debug(f"Combined markdown file: {writer_md}")

        try:
            if custody is None or not custody.pandoc_launcher()(
                cmd, writer_md, source_files, writer="html", environment=options["env"], web_source=combined_md
            ):
                subprocess.run(cmd, check=True, capture_output=True, text=True, **options)
            if existing_mode is not None:
                os.chmod(render_target, existing_mode)
            try:
                os.replace(render_target, output_file)
            except OSError as exc:
                raise RenderingError(
                    f"Failed to publish combined HTML: {exc}",
                    context={"source": str(combined_md), "target": str(output_file)},
                ) from exc
        except subprocess.CalledProcessError as e:
            error_msg = "Failed to convert markdown to HTML"
            all_output = ""
            if e.stderr:
                all_output += f"STDERR:\n{e.stderr}\n"
            if e.stdout:
                all_output += f"STDOUT:\n{e.stdout}\n"

            if all_output:
                error_msg += f"\n\nFull Pandoc output:\n{all_output}"

            raise RenderingError(
                error_msg,
                context={"source": str(combined_md), "target": str(output_file)},
                suggestions=[
                    "Verify all markdown files are valid",
                    "Check for special characters or encoding issues",
                    f"Review Pandoc command: {' '.join(cmd)}",
                ],
            ) from e
        finally:
            render_target.unlink(missing_ok=True)

        # Publish each final section from the actual resolved global HTML, not
        # a second local parse or a guessed reference-label substitution.
        canonical_html, section_html = split_canonical_html(output_file.read_text(encoding="utf-8"), source_bodies)
        atomic_write_text_confined(output_dir, output_file, canonical_html)
        for source_file, content in zip(source_files, section_html, strict=True):
            if is_transmission_bookend(source_file):
                continue
            section_file = self._output_file_for_source(source_file)
            profile.validate_output(section_file)
            mode = stat.S_IMODE(section_file.stat().st_mode) if section_file.exists() else 0o644
            atomic_write_text_confined(output_dir, section_file, content, mode=mode)
            self._harden_mathjax_script(section_file, asset_mode=self.config.web_asset_mode)
            self._embed_favicon(section_file)
            self._embed_css(section_file, link_color=self.config.link_color)
            self._normalize_figure_paths_in_file(section_file)
            self._enhance_accessibility(
                section_file,
                language=self._manuscript_language(manuscript_dir),
                registry_path=figures_dir / "figure_registry.json",
            )
            self._add_full_resolution_figure_links(section_file)
            self._add_responsive_image_variants(section_file)

        # Embed CSS styling in the generated HTML
        if output_file.exists():
            self._harden_mathjax_script(output_file, asset_mode=self.config.web_asset_mode)
            self._embed_favicon(output_file)
            self._write_favicon_file(output_file.parent)
            self._embed_css(output_file, link_color=self.config.link_color)
            self._normalize_figure_paths_in_file(output_file)
            self._enhance_accessibility(
                output_file,
                language=self._manuscript_language(manuscript_dir),
                registry_path=figures_dir / "figure_registry.json",
            )
            self._add_full_resolution_figure_links(output_file)
            self._add_responsive_image_variants(output_file)
            rendered_sources = {
                source_file: self._output_file_for_source(source_file).name for source_file in source_files
            }
            if self._rewrite_repository_links(output_file, rendered_sources):
                for source_file in source_files:
                    section_file = self._output_file_for_source(source_file)
                    if section_file.is_file() and section_file != output_file:
                        self._rewrite_repository_links(section_file, rendered_sources)
                link_issues = web_postprocess.deployed_web_link_issues(output_dir)
                if link_issues:
                    raise RenderingError(
                        "Combined web rendering produced invalid deployed links",
                        context={"web_dir": str(output_dir), "issues": list(link_issues)},
                    )
            logger.info(f"✓ Embedded CSS styling in {output_file.name}")

        if layout.frontmatter:
            place_frontmatter_html(output_file, layout)
        web_postprocess.resolve_split_page_fragments(
            output_file,
            tuple(self._output_file_for_source(source_file) for source_file in source_files),
        )
        logger.info(f"✅ Generated combined HTML: {output_file.name}")
        return output_file

    def _render_untrusted_combined(
        self, prepared: PreparedWeb, *, project_anchor: tuple[Path, tuple[int, int]] | None = None
    ) -> Path:
        outputs = tuple(
            None if is_transmission_bookend(source) else self._output_file_for_source(source)
            for source, _ in prepared.sources
        )
        return render_prepared_web(
            self.config,
            prepared,
            outputs,
            index=Path(self.config.web_dir) / "index.html",
            project_anchor=project_anchor,
        )

    @staticmethod
    def _pandoc_metadata_args(manuscript_dir: Path) -> list[str]:
        config_path = manuscript_dir / "config.yaml"
        if not config_path.exists():
            return []
        try:
            config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            logger.warning("Could not read HTML metadata from %s: %s", config_path, exc)
            return []
        return html_metadata_arguments(config)

    @staticmethod
    def _manuscript_language(manuscript_dir: Path) -> str:
        config_path = manuscript_dir / "config.yaml"
        if not config_path.exists():
            return "en"
        try:
            config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            return "en"
        metadata = config.get("metadata") if isinstance(config, dict) else None
        if not isinstance(metadata, dict):
            return "en"
        return str(metadata.get("language") or "en")

    @classmethod
    def _html_safe_markdown(
        cls,
        content: str,
        *,
        render_citations: bool = True,
        preserve_crossrefs: bool = True,
    ) -> str:
        """Convert PDF-only raw-LaTeX inline spans into readable HTML text."""
        return html_safe_markdown(
            content,
            render_citations=render_citations,
            preserve_crossrefs=preserve_crossrefs,
        )

    @classmethod
    def _html_theorem_blocks(cls, content: str) -> str:
        """Rewrite raw-LaTeX theorem-like environments into numbered Divs."""
        return html_theorem_blocks(content)

    @staticmethod
    def _normalize_figure_paths(content: str) -> str:
        return web_postprocess.normalize_figure_paths(content)

    @staticmethod
    def _normalize_figure_paths_in_file(html_file: Path) -> None:
        web_postprocess.normalize_figure_paths_in_file(html_file)

    @staticmethod
    def _enhance_accessibility(
        html_file: Path,
        *,
        language: str = "en",
        registry_path: Path | None = None,
    ) -> None:
        web_postprocess.enhance_accessibility(
            html_file,
            language=language,
            registry_path=registry_path,
        )

    @staticmethod
    def _replace_figure_alts(content: str, *, registry_path: Path | None = None) -> str:
        return web_postprocess.replace_figure_alts(content, registry_path=registry_path)

    @staticmethod
    def _add_responsive_image_variants(html_file: Path) -> None:
        web_postprocess.add_responsive_image_variants(html_file)

    @staticmethod
    def _add_full_resolution_figure_links(html_file: Path) -> None:
        web_postprocess.add_full_resolution_figure_links(html_file)

    @staticmethod
    def _rewrite_repository_links(html_file: Path, rendered_sources: dict[Path, str]) -> bool:
        """Rewrite public-checkout links and skip private/isolated renders."""
        try:
            repository_root = web_postprocess.repository_root_for(html_file)
            for source_file in rendered_sources:
                source_file.resolve(strict=True).relative_to(repository_root)
        except (OSError, RenderingError, ValueError) as exc:
            logger.debug("Skipping public repository-link rewrite for %s: %s", html_file, exc)
            return False
        web_postprocess.rewrite_repository_links(
            html_file,
            repository_root=repository_root,
            rendered_sources=rendered_sources,
        )
        return True

    @staticmethod
    def _write_if_changed(path: Path, content: str) -> None:
        web_postprocess.write_if_changed(path, content)

    @staticmethod
    def _harden_mathjax_script(html_file: Path, *, asset_mode: str = "cdn") -> None:
        web_postprocess.harden_mathjax_script(html_file)
        if asset_mode == "local":
            from infrastructure.rendering._web_assets import install_local_mathjax_assets

            install_local_mathjax_assets(html_file, repo_root=Path(__file__).resolve().parents[2])

    @staticmethod
    def _embed_favicon(html_file: Path) -> None:
        web_postprocess.embed_favicon(html_file)

    @staticmethod
    def _write_favicon_file(output_dir: Path) -> None:
        web_postprocess.write_favicon_file(output_dir)

    @staticmethod
    def _embed_css(html_file: Path, *, link_color: str | None = None) -> None:
        web_postprocess.embed_css(html_file, Path(__file__).parent / "ide_style.css", link_color=link_color)
