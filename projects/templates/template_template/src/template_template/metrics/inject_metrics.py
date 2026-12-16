"""Manuscript metrics injection for template/.

Reads a ``metrics.json`` file produced by ``generate_manuscript_metrics.py``
and performs ``${variable}`` substitution in every numbered manuscript chapter,
writing the rendered versions to a specified output directory.

The pipeline hook in ``scripts/pipeline/stage_03_render.py`` automatically picks up the
rendered files from ``output/manuscript/`` if that directory is populated.

Public API:
    load_metrics        -- deserialise metrics.json
    render_chapter      -- process one chapter file with variable substitution
    render_all_chapters -- process all numbered chapters and copy ancillary files
    validate_all_resolved -- post-render check that no ${...} tokens remain
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from string import Template
from typing import Any

from infrastructure.core.files.secure_write import read_bytes_confined, unlink_confined
from infrastructure.core.logging.utils import get_logger

logger = get_logger(__name__)

# Pattern for manuscript chapters: starts with one or more digits
_CHAPTER_PATTERN = re.compile(r"^\d")

# Non-chapter files to copy verbatim (preamble, bib, etc.)
_ANCILLARY_EXTENSIONS = {".bib", ".tex", ".yaml", ".yml"}


def load_metrics(metrics_path: Path) -> dict[str, Any]:
    """Load and validate a metrics JSON file.

    Args:
        metrics_path: Path to the ``metrics.json`` file.

    Returns:
        Dictionary of metric name → value, flat (nested keys are flattened
        into underscore-joined names, e.g. ``projects_template_code_project_test_count``).

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not valid JSON.
    """
    if not metrics_path.is_file():
        raise FileNotFoundError(f"Metrics file not found: {metrics_path}")

    try:
        with open(metrics_path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {metrics_path}: {exc}") from exc

    # Build a flat dict for Template substitution
    flat: dict[str, str] = {}
    _flatten(raw, "", flat)

    logger.info(f"Loaded {len(flat)} metric variables from {metrics_path.name}")
    return flat


def _flatten(obj: object, prefix: str, out: dict[str, str]) -> None:
    """Recursively flatten a nested dict into ``prefix_key`` → str entries."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            new_key = f"{prefix}_{k}" if prefix else k
            _flatten(v, new_key, out)
    elif isinstance(obj, (list, tuple)):
        out[prefix] = str(len(obj))  # lists → their length as a string
    else:
        out[prefix] = str(obj) if obj is not None else ""


def render_chapter(source_md: Path, metrics: dict[str, Any], output_dir: Path) -> Path:
    """Substitute ``${variable}`` tokens in a chapter file using *metrics*.

    Uses :class:`string.Template` ``safe_substitute`` so that any unrecognised
    ``${...}`` tokens are left intact rather than raising an error.

    Args:
        source_md: Path to the source Markdown file (may contain ``${var}``).
        metrics:   Flat dict of variable name → string value.
        output_dir: Directory where the rendered file will be written.

    Returns:
        Path of the written rendered file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    dest = output_dir / source_md.name

    try:
        source_text = source_md.read_text(encoding="utf-8")
    except OSError as exc:
        logger.error(f"Cannot read {source_md}: {exc}")
        raise

    rendered = Template(source_text).safe_substitute(metrics)

    # Warn about any unresolved tokens that remain.
    #
    # The regex must mirror ``string.Template``'s own ``idpattern``
    # (identifier-shaped names), otherwise LaTeX math expressions like
    # ``${(\beta \circ \alpha)}`` — which ``safe_substitute`` correctly
    # leaves untouched because ``(`` is not a valid identifier start —
    # would be falsely flagged as unresolved placeholders.
    remaining = re.findall(r"\$\{([_a-zA-Z][_a-zA-Z0-9]*)\}", rendered)
    if remaining:
        logger.warning(
            f"{source_md.name}: {len(remaining)} unresolved token(s): "
            + ", ".join(f"${{{t}}}" for t in sorted(set(remaining)))
        )

    dest.write_text(rendered, encoding="utf-8")
    logger.debug(f"Rendered {source_md.name} → {dest}")
    return dest


def _retired_chapters(source: Path, destination: Path) -> list[Path]:
    """Select only unmodified, previously composed output chapters with no source."""
    root = source.parent
    if source.name != "manuscript" or destination != root / "output/manuscript":
        return []
    # Never grant a directory listing authority to delete generated files.
    # The last actual composition must identify every removed chapter.
    from infrastructure.rendering.manuscript_composition import COMPOSITION_RELATIVE_PATH, read_manuscript_composition
    from infrastructure.transmission.transmission_bookends import is_transmission_bookend

    receipt = root / COMPOSITION_RELATIVE_PATH
    if not receipt.exists():
        return []
    if source.is_symlink() or receipt.is_symlink() or receipt.parent.is_symlink():
        raise ValueError("Refusing aliased manuscript or composition evidence")
    if not any(p.is_file() and not p.is_symlink() for p in source.glob("[0-9]*.md")):
        raise ValueError("Cannot retire chapters without an active manuscript")
    previous = read_manuscript_composition(receipt)
    if previous.project != "templates/template_template" or previous.input_root_kind != "hydrated":
        return []
    retired = []
    for entry in previous.ordered_inputs:
        relative = Path(entry.path)
        target = root / relative
        if (
            relative.parent != Path("output/manuscript")
            or relative.suffix != ".md"
            or not _CHAPTER_PATTERN.match(relative.name)
            or is_transmission_bookend(relative)
            or os.path.lexists(source / relative.name)
            or not os.path.lexists(target)
        ):
            continue
        data = read_bytes_confined(root, target, max_bytes=4 * 1024 * 1024)
        if len(data) != entry.size_bytes or hashlib.sha256(data).hexdigest() != entry.sha256:
            raise ValueError(f"Retired chapter differs from its last composition: {relative}")
        retired.append(target)
    return retired


def render_all_chapters(manuscript_dir: Path, metrics: dict[str, Any], output_dir: Path) -> list[Path]:
    """Process all numbered chapter files and copy ancillary files.

    Numbered chapters (filenames starting with a digit) undergo variable
    substitution.  All other files (``references.bib``, ``preamble.md``,
    ``config.yaml``, etc.) are copied verbatim so that the output directory
    is a self-contained, fully renderable manuscript directory.

    Args:
        manuscript_dir: Source manuscript directory (contains ``NN_*.md`` files).
        metrics:        Flat dict of variable name → string value.
        output_dir:     Destination directory for rendered files.

    Returns:
        List of paths of all written files (rendered + copied).
    """
    if not manuscript_dir.is_dir():
        raise FileNotFoundError(f"Manuscript directory not found: {manuscript_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    retired = _retired_chapters(manuscript_dir, output_dir)
    written: list[Path] = []

    for item in sorted(manuscript_dir.iterdir()):
        if item.is_dir():
            continue  # skip subdirectories

        if _CHAPTER_PATTERN.match(item.name) and item.suffix == ".md":
            # Numbered chapter — apply substitution
            dest = render_chapter(item, metrics, output_dir)
            written.append(dest)
        else:
            # Ancillary file — copy verbatim
            dest = output_dir / item.name
            shutil.copy2(item, dest)
            written.append(dest)
            logger.debug(f"Copied ancillary file: {item.name}")

    if retired and retired != _retired_chapters(manuscript_dir, output_dir):
        raise ValueError("Retired chapter set changed during rendering")
    for chapter in retired:
        unlink_confined(manuscript_dir.parent, chapter)

    logger.info(f"render_all_chapters: {len(written)} files written to {output_dir}")

    # Post-render validation: check for unresolved tokens
    issues = validate_all_resolved(output_dir)
    if issues:
        logger.warning(
            f"Token validation: {len(issues)} unresolved token(s) found across "
            f"rendered manuscripts. Run validate_all_resolved() for details."
        )
    else:
        logger.info("Token validation: all ${...} tokens resolved successfully")

    return written


def validate_all_resolved(output_dir: Path) -> list[str]:
    """Scan rendered manuscript files for unresolved ``${...}`` tokens.

    This implements the recommended pre-PDF dry-run validation step.
    Call after ``render_all_chapters()`` to verify that every ``${variable}``
    token in the rendered output has been substituted with a computed value.

    Args:
        output_dir: Directory containing rendered ``*.md`` files.

    Returns:
        List of human-readable issue strings.  An empty list means all
        tokens were fully resolved.
    """
    if not output_dir.is_dir():
        logger.warning(f"Output directory not found: {output_dir}")
        return [f"Output directory not found: {output_dir}"]

    issues: list[str] = []
    # Match only tokens that ``string.Template`` would actually substitute:
    # identifier-shaped names per its default ``idpattern``. This prevents
    # false positives on LaTeX math like ``${(\beta \circ \alpha)}``.
    token_pattern = re.compile(r"\$\{([_a-zA-Z][_a-zA-Z0-9]*)\}")

    for md_file in sorted(output_dir.glob("*.md")):
        if not _CHAPTER_PATTERN.match(md_file.name):
            continue  # skip non-chapter files (AGENTS.md, README.md, etc.)

        try:
            content = md_file.read_text(encoding="utf-8")
        except OSError:
            issues.append(f"{md_file.name}: could not read file")
            continue

        tokens = token_pattern.findall(content)
        if tokens:
            unique = sorted(set(tokens))
            issues.append(
                f"{md_file.name}: {len(tokens)} unresolved token(s): " + ", ".join(f"${{{t}}}" for t in unique)
            )

    if issues:
        logger.warning("Unresolved tokens found:\n  " + "\n  ".join(issues))
    else:
        logger.info("All manuscript tokens resolved — zero unresolved ${...} tokens")

    return issues
