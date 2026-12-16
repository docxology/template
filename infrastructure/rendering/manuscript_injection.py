"""Shared manuscript variable substitution utilities.

Provides the canonical implementation of the ``{{TOKEN}}`` injection pattern
used by every project in this repository to hydrate manuscript markdown with
computed values before PDF rendering.

Usage pattern (project-level)::

    from infrastructure.rendering.manuscript_injection import (
        substitute_manuscript_text,
        write_resolved_manuscript_tree,
    )

    variables: dict[str, str] = {"TOTAL_PAPERS": "42", "QUERY": "fep"}
    resolved, unresolved = substitute_manuscript_text(raw_text, variables)
    write_resolved_manuscript_tree(project_root, variables)

The PDF-rendering pipeline reads from ``output/manuscript/`` when that
directory contains markdown (see
:func:`infrastructure.rendering.pipeline.resolve_manuscript_dir`).
"""

import re
import hashlib
import json
from collections.abc import Callable, Collection
import shutil
from pathlib import Path

from infrastructure.core.files.portability import PUBLICATION_TEXT_SUFFIXES, sanitize_machine_local_text
from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined, unlink_confined
from infrastructure.core.logging.utils import get_logger
from infrastructure.core.project_paths import resolve_source_manuscript_dir

logger = get_logger(__name__)

# Matches ``{{UPPERCASE_KEY}}`` tokens only.
# Requires an uppercase ASCII letter as the first character so Mermaid-diagram
# node labels such as ``KW{{For each keyword}}`` and documentation examples
# such as ``{{CONFIG_*}}`` are never matched.
_TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")

# Markdown files that live in ``manuscript/`` for developer / agent guidance
# only.  They intentionally contain literal ``{{TOKEN}}`` examples and must
# not be substituted or copied to ``output/manuscript/`` where the PDF
# renderer would treat their example tokens as rendering targets.
EXCLUDED_DOC_FILENAMES: frozenset[str] = frozenset({"AGENTS.md", "MANUSCRIPT_STATUS.md", "README.md", "SYNTAX.md"})
# MANUSCRIPT_STATUS.md (2026-08-30 convention): every manuscript directory
# carries a status ledger; it is repository documentation, never a
# rendered section.

# Destination copies live in ``output/manuscript/``, one level below the project
# root, so a source-relative ``../output/<path>`` — correct from ``manuscript/`` —
# names ``output/output/<path>`` there.  The same asset from the destination is
# ``../<path>``.  Only link/image targets and quoted HTML
# ``src``/``href``/``data-slide-manifest`` attributes are rebased: source files
# keep their own relative form, and prose or code spans that document the source
# path are left verbatim.
_MARKDOWN_OUTPUT_TARGET_RE = re.compile(r"(?P<open>\]\()\.\./output/(?P<rest>[^)\s]+)")
_HTML_OUTPUT_ATTR_RE = re.compile(r"(?P<open>\b(?:src|href|data-slide-manifest)=\")\.\./output/(?P<rest>[^\"]+)")


def _rebase_output_links_for_destination(text: str) -> str:
    """Re-express ``../output/<path>`` targets for the ``output/manuscript/`` copy.

    The source manuscript and the destination copy sit at different depths, so a
    path that is correct in the source is not correct in the copy.  Exactly the
    project-``output/`` prefix is rebased; every other relative form — including
    paths that already resolve inside the destination directory — is unchanged.

    Args:
        text: Resolved markdown text on its way to ``output/manuscript/``.

    Returns:
        The text with link/image targets and quoted HTML attributes that begin
        ``../output/`` rewritten to begin ``../``.
    """
    text = _MARKDOWN_OUTPUT_TARGET_RE.sub(lambda match: f"{match.group('open')}../{match.group('rest')}", text)
    return _HTML_OUTPUT_ATTR_RE.sub(lambda match: f"{match.group('open')}../{match.group('rest')}", text)


def substitute_manuscript_text(
    text: str,
    variables: dict[str, str],
) -> tuple[str, list[str]]:
    """Replace ``{{KEY}}`` placeholders in *text* with values from *variables*.

    Args:
        text: Markdown text containing ``{{UPPERCASE_KEY}}`` markers.
        variables: Mapping from plain UPPERCASE_KEY strings (without braces)
            to their replacement values.

    Returns:
        ``(resolved_text, unresolved_keys)`` — *unresolved_keys* lists every
        token name whose ``{{KEY}}`` marker had no matching entry in
        *variables* and was therefore left unchanged in the output.
    """
    unresolved: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in variables:
            return variables[key]
        unresolved.append(key)
        return match.group(0)

    resolved = _TOKEN_RE.sub(_replace, text)
    return resolved, unresolved


def write_resolved_manuscript_tree(
    project_root: Path | str,
    variables: dict[str, str],
) -> Path:
    """Write resolved copies of ``manuscript/*.md`` into ``output/manuscript/``.

    Each ``.md`` file in ``manuscript/`` is written to ``output/manuscript/``
    with all ``{{TOKEN}}`` placeholders replaced from *variables*.
    Files listed in :data:`EXCLUDED_DOC_FILENAMES` are excluded — they contain
    literal token examples that must not be modified.  Auxiliary files
    (``config.yaml``, ``*.bib``) are copied verbatim.

    Unresolved tokens are logged as warnings and preserved literally in the
    output so they remain visible if the rendered PDF is inspected.  Relative
    targets that point into the project's ``output/`` tree (for example
    ``../output/figures/plot.png``) are re-expressed for the copy's location
    (``../figures/plot.png``); the source files keep their own form.

    The PDF-rendering pipeline prefers ``output/manuscript/`` when it contains
    markdown (see :func:`infrastructure.rendering.pipeline.resolve_manuscript_dir`).

    Args:
        project_root: Root directory of the project (contains ``manuscript/``
            and ``output/``).
        variables: Mapping from plain UPPERCASE_KEY strings to replacement
            values.

    Returns:
        Path to the ``output/manuscript/`` directory.
    """
    root = Path(project_root)
    manuscript_dir = resolve_source_manuscript_dir(root)
    out_dir = root / "output" / "manuscript"
    out_dir.mkdir(parents=True, exist_ok=True)

    all_unresolved: list[str] = []
    files_written = 0

    for stale in list(out_dir.glob("*.md")) + list(out_dir.glob("*.bib")):
        stale.unlink()
    for stale_name in ("config.yaml", "preamble.md"):
        stale = out_dir / stale_name
        if stale.exists():
            stale.unlink()

    for md_file in sorted(manuscript_dir.glob("*.md")):
        if md_file.name in EXCLUDED_DOC_FILENAMES:
            logger.debug("Skipping documentation file: %s", md_file.name)
            continue
        text = md_file.read_text(encoding="utf-8")
        resolved, unresolved = substitute_manuscript_text(text, variables)
        resolved = _rebase_output_links_for_destination(resolved)
        if unresolved:
            logger.warning(
                "Unresolved {{TOKEN}} in %s: %s",
                md_file.name,
                ", ".join(unresolved),
            )
            all_unresolved.extend(unresolved)
        out_dir.joinpath(md_file.name).write_text(resolved, encoding="utf-8")
        files_written += 1

    for aux in ("config.yaml", "preamble.md"):
        src = manuscript_dir / aux
        if src.is_file():
            shutil.copy2(src, out_dir / aux)

    for bib in sorted(manuscript_dir.glob("*.bib")):
        shutil.copy2(bib, out_dir / bib.name)

    logger.info(
        "Resolved %d manuscript file(s) to %s%s",
        files_written,
        out_dir,
        f"; {len(all_unresolved)} unresolved token(s)" if all_unresolved else "",
    )

    try:
        from infrastructure.transmission.transmission_bookends import write_transmission_bookends

        repo_root = root.parent.parent if root.parent.name == "projects" else root.parent
        write_transmission_bookends(root, root.name, repo_root=repo_root)
    except Exception as exc:  # noqa: BLE001 — bookends must not block hydration
        logger.warning("Transmission bookend generation skipped: %s", exc)

    return out_dir


_HYDRATION_MANIFEST = "hydration_manifest.json"
_HYDRATION_SCHEMA = "template-hydrated-manuscript/v1"
_HYDRATION_FILE_BYTES = 8 * 1024 * 1024
_HYDRATION_TOTAL_BYTES = 64 * 1024 * 1024
_HYDRATION_MANIFEST_BYTES = 512 * 1024


def _hydration_member(name: str) -> bool:
    """Source code owns numbered sections and these finite rendering auxiliaries."""
    return (
        name in {"config.yaml", "preamble.md", "references.bib"}
        or re.fullmatch(r"[0-9]{2}[a-z]?_.+\.md", name) is not None
    )


def validate_project_selection(project_root: Path, supplied: str) -> Path:
    """Admit only the executing project, never a second project or path traversal."""
    root = project_root.absolute()
    if root.is_symlink() or root.resolve(strict=True) != root:
        raise ValueError("project selection requires its actual regular project root")
    allowed = {root.name, f"{root.parent.name}/{root.name}"}
    if supplied not in allowed:
        raise ValueError(f"this project-local entrypoint only supports {sorted(allowed)!r}; received {supplied!r}")
    return root


def validate_hydration_paths(project_root: Path, *, retain_variables: bool = False) -> None:
    """Refuse linked input/output directories before project variable computation."""
    root = validate_project_selection(project_root, project_root.name)
    source = root / "manuscript"
    if not source.is_dir() or source.is_symlink():
        raise ValueError("hydration requires a regular source manuscript directory")
    entries = list(source.iterdir())
    if len(entries) > 512 or any(path.is_symlink() for path in entries):
        raise ValueError("hydration refuses linked or unbounded manuscript source entries")
    for directory in (root / "output", root / "output" / "manuscript"):
        if directory.is_symlink() or directory.exists() and not directory.is_dir():
            raise ValueError("hydration refuses linked or non-directory output paths")
    if retain_variables:
        variables_path = root / "output/data/manuscript_variables.json"
        parent = variables_path.parent
        if parent.is_symlink() or variables_path.is_symlink():
            raise ValueError("manuscript variables refuse linked output paths")
        if parent.exists() and not parent.is_dir():
            raise ValueError("manuscript variables require a data directory")
        if variables_path.exists() and not variables_path.is_file():
            raise ValueError("manuscript variables require a regular file")


def _hydration_source_bytes(root: Path) -> dict[str, bytes]:
    """Read the same bounded, Source-admitted members for planning and writing."""
    entries = sorted((root / "manuscript").iterdir())
    if len(entries) > 512:
        raise ValueError("hydration source exceeds its file-count budget")
    originals: dict[str, bytes] = {}
    total = 0
    for path in entries:
        if path.is_symlink():
            raise ValueError("hydration refuses linked manuscript source entries")
        if not path.is_file() or path.name in EXCLUDED_DOC_FILENAMES or not _hydration_member(path.name):
            continue
        content = read_bytes_confined(root, path, max_bytes=_HYDRATION_FILE_BYTES)
        total += len(content)
        if total > _HYDRATION_TOTAL_BYTES:
            raise ValueError("hydration exceeds its aggregate byte budget")
        originals[path.name] = content
    return originals


def _stale_hydration_members(
    root: Path,
    source: Path,
    destination: Path,
    current: Collection[str],
) -> list[tuple[Path, str]]:
    """Inspect prior ownership without granting authority beyond Source rules."""
    previous: dict[str, str] = {}
    manifest_path = destination / _HYDRATION_MANIFEST
    stale: list[tuple[Path, str]] = []
    if destination.exists():
        observed = sorted(destination.iterdir())
        if len(observed) > 1024:
            raise ValueError("hydration destination exceeds its file-count budget")
        if any(path.is_symlink() for path in observed):
            raise ValueError("hydration refuses linked destination entries")
        if manifest_path.exists():
            manifest = json.loads(read_bytes_confined(root, manifest_path, max_bytes=_HYDRATION_MANIFEST_BYTES))
            if (
                not isinstance(manifest, dict)
                or set(manifest) != {"schema_version", "files"}
                or manifest["schema_version"] != _HYDRATION_SCHEMA
                or not isinstance(manifest["files"], dict)
                or len(manifest["files"]) > 512
            ):
                raise ValueError("hydration ownership manifest is invalid")
            for name, digest in manifest["files"].items():
                if (
                    not isinstance(name, str)
                    or Path(name).name != name
                    or not _hydration_member(name)
                    or not isinstance(digest, str)
                    or re.fullmatch(r"[0-9a-f]{64}", digest) is None
                ):
                    raise ValueError("hydration ownership manifest contains an invalid file binding")
                previous[name] = digest
        for path in observed:
            if path.name in current or path.name == _HYDRATION_MANIFEST:
                if not path.is_file():
                    raise ValueError("hydration target must be a regular file")
                continue
            if path.is_file() and path.suffix.lower() == ".md" and path.stem[:1].isdigit():
                from infrastructure.transmission.transmission_bookends import (
                    is_transmission_bookend,
                    transmission_bookends_enabled,
                )

                # Enabled reserved bookends stay renderer-owned even if a
                # prior manifest claims them; a receipt cannot transfer ownership.
                if is_transmission_bookend(path) and transmission_bookends_enabled(source / "config.yaml"):
                    continue
                if path.name not in previous:
                    raise ValueError(
                        f"unowned rendered manuscript section {path.name!r}; move it outside "
                        "output/manuscript or restore its matching source section before retrying hydration"
                    )
            if path.name in previous:
                content = read_bytes_confined(root, path, max_bytes=_HYDRATION_FILE_BYTES)
                if hashlib.sha256(content).hexdigest() != previous[path.name]:
                    raise ValueError("stale generated manuscript was edited; refusing removal")
                stale.append((path, previous[path.name]))
    return stale


def _verify_hydration_sources(root: Path, source: Path, originals: dict[str, bytes]) -> None:
    """Repeat fresh no-follow Source reads before returning a plan or writing."""
    for name, content in originals.items():
        if read_bytes_confined(root, source / name, max_bytes=_HYDRATION_FILE_BYTES) != content:
            raise ValueError("manuscript source changed during hydration")


def stale_hydration_paths(project_root: Path) -> tuple[Path, ...]:
    """Return sorted, existing prior-owned members absent from admitted Source.

    This read-only prospective membership uses the writer's path, bounded
    manifest, Source filename and unchanged-byte/no-follow checks. Edited stale
    files, invalid ownership and unowned numbered sections refuse the whole
    observation. Unrelated outputs and enabled renderer-owned bookends are
    never returned. Missing output directories are not created.

    The absolute paths confer no deletion authority: hydration independently
    repeats admission and its pre-write Source and late per-file unlink checks.
    """
    validate_hydration_paths(project_root)
    root = project_root.absolute()
    source = root / "manuscript"
    originals = _hydration_source_bytes(root)
    stale = _stale_hydration_members(root, source, root / "output" / "manuscript", originals)
    _verify_hydration_sources(root, source, originals)
    return tuple(path for path, _digest in stale)


def hydrate_manuscript_tree(
    project_root: Path,
    render: Callable[[str, str], str],
    *,
    dry_run: bool = False,
    variables: dict[str, str] | None = None,
) -> tuple[int, int]:
    """Prepare every source before confined writes; retain unrelated destination files.

    ``render(filename, content)`` owns the project's substitution and strictness.
    Source code admits numbered sections and config.yaml/preamble.md/references.bib;
    a manifest records their prior bytes but cannot grant new deletion authority.
    Only unchanged files bound by the prior ownership manifest can be removed.
    Unowned numbered render inputs refuse admission without modifying their bytes.
    The two enabled transmission bookends belong to the separate render stage.
    When provided, the flat substitution map is retained for native replay
    after successful injection. Dry runs validate it without creating files.
    """
    validate_hydration_paths(project_root, retain_variables=variables is not None)
    root = project_root.absolute()
    variable_bytes = None
    if variables is not None:
        if any(not isinstance(key, str) or not isinstance(value, str) for key, value in variables.items()):
            raise ValueError("manuscript variables require exact string keys and values")
        variable_bytes = (json.dumps(variables, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode(
            "utf-8"
        )
        if len(variable_bytes) > _HYDRATION_FILE_BYTES:
            raise ValueError("manuscript variables exceed the native reader's 8 MiB limit")
    source = root / "manuscript"
    destination = root / "output" / "manuscript"
    originals = _hydration_source_bytes(root)
    prepared: dict[str, bytes] = {}
    changed = injected = total = 0
    for name, content in originals.items():
        path = source / name
        if path.suffix == ".md":
            text = content.decode("utf-8")
            result = render(path.name, text)
            if not isinstance(result, str):
                raise ValueError("manuscript renderer must return text")
            result = sanitize_machine_local_text(result)
            changed += result != text
            injected += len(re.findall(r"\{\{(\w+)\}\}", text)) - len(re.findall(r"\{\{(\w+)\}\}", result))
            content = result.encode("utf-8")
        elif path.suffix.lower() in PUBLICATION_TEXT_SUFFIXES:
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError:
                pass
            else:
                if path.name == "config.yaml":
                    from infrastructure.validation.content.manuscript_config import unresolved_config_text_tokens

                    tokens = unresolved_config_text_tokens(text)
                    if tokens:
                        raise ValueError("unresolved config token(s) before normalization: " + ", ".join(tokens))
                result = sanitize_machine_local_text(text)
                if result != text:
                    content = result.encode("utf-8")
                    changed += 1
        if len(content) > _HYDRATION_FILE_BYTES:
            raise ValueError("hydrated member exceeds its file-size budget")
        total += len(content) + len(originals[path.name])
        if total > _HYDRATION_TOTAL_BYTES:
            raise ValueError("hydration exceeds its aggregate byte budget")
        prepared[path.name] = content
    stale = _stale_hydration_members(root, source, destination, prepared)
    manifest_path = destination / _HYDRATION_MANIFEST
    # Re-read through no-follow descriptors before any mutation, including dry runs.
    _verify_hydration_sources(root, source, originals)
    manifest = {
        "schema_version": _HYDRATION_SCHEMA,
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in sorted(prepared.items())},
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True) + "\n").encode()
    if len(manifest_bytes) > _HYDRATION_MANIFEST_BYTES:
        raise ValueError("hydration ownership manifest exceeds its byte budget")
    if dry_run:
        return changed, injected
    for name, content in prepared.items():
        atomic_write_bytes_confined(root, destination / name, content)
    for path, digest in stale:
        # This retains a late regular-file edit/replacement diagnostic. These
        # per-file writes/deletions are neither a tree transaction nor CAS.
        content = read_bytes_confined(root, path, max_bytes=_HYDRATION_FILE_BYTES)
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError("stale generated manuscript changed before removal")
        unlink_confined(root, path)
    atomic_write_bytes_confined(root, manifest_path, manifest_bytes)
    if variable_bytes is not None:
        atomic_write_bytes_confined(root, root / "output/data/manuscript_variables.json", variable_bytes)
    return changed, injected
