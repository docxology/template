"""Internal helpers for directory cleanup.

Contains selective-clean, log-archival, and content-removal helpers
used by the public clean_output_directories function.

Part of the infrastructure layer (Layer 1) - reusable across all projects.
"""

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from infrastructure.core.exceptions import FileOperationError
from infrastructure.core.files.git_tracked import tracked_files_under
from infrastructure.core.logging.utils import get_logger

logger = get_logger(__name__)


def remove_output_entry(item: Path) -> None:
    """Remove one output child without following a directory symlink."""
    if item.is_symlink() or item.is_file():
        item.unlink(missing_ok=True)
        return
    if item.is_dir():
        shutil.rmtree(item)


def clean_dir_preserving(
    dir_path: Path,
    output_dir: Path,
    preserved_relative_paths: set[Path],
    log: Any,
) -> None:
    """Remove all files inside *dir_path* except those in *preserved_relative_paths*.

    Paths in *preserved_relative_paths* are relative to *output_dir*.
    After removing files, any empty directories are cleaned up bottom-up.
    """
    if dir_path.is_symlink():
        raise FileOperationError(f"Refusing to clean symlinked output directory: {dir_path}")
    preserved_count = 0
    removed_count = 0

    for file_path in list(dir_path.rglob("*")):
        if not file_path.is_symlink() and not file_path.is_file():
            continue
        rel = file_path.relative_to(output_dir)
        if rel in preserved_relative_paths:
            log.info(f"  Preserving file for incremental processing: {rel}")
            preserved_count += 1
        else:
            file_path.unlink()
            removed_count += 1

    # Clean up empty directories bottom-up
    for sub in sorted(dir_path.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if not sub.is_symlink() and sub.is_dir() and not any(sub.iterdir()):
            sub.rmdir()

    if preserved_count:
        log.info(f"  Selectively cleaned {dir_path.name}/: removed {removed_count} files, preserved {preserved_count}")


def archive_output_logs(output_dir: Path) -> None:
    """Archive all .log files in output_dir/logs/ to output_dir/logs/archive/.

    Best-effort: failures are logged as warnings and do not raise.
    """
    logs_dir = output_dir / "logs"
    if not logs_dir.exists():
        return

    archive_dir = logs_dir / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)

    log_files = list(logs_dir.glob("*.log"))
    if not log_files:
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archived_count = 0
    for log_file in log_files:
        try:
            archive_path = archive_dir / f"{log_file.stem}_{timestamp}{log_file.suffix}"
            shutil.copy2(log_file, archive_path)
            archived_count += 1
            logger.debug(f"  Archived log file: {log_file.name} -> {archive_path.name}")
        except (OSError, shutil.Error) as e:  # noqa: BLE001 -- archive is best-effort; continue with remaining files
            logger.warning(f"  Failed to archive log file {log_file.name}: {e}")

    if archived_count > 0:
        logger.info(f"  Archived {archived_count} log file(s) to logs/archive/")


def clean_output_dir_contents(
    output_dir: Path,
    preserved_relative_paths: set[Path],
    preserved_subtree_names: frozenset[str] = frozenset(),
) -> list[Path]:
    """Remove all contents of output_dir except tracked, checkpoint, and preserved paths.

    Paths in preserved_relative_paths are relative to output_dir.
    The .checkpoints directory is always kept to support pipeline resume.
    Git-tracked files (committed release artifacts such as PDFs, SHA256SUMS,
    and manifests) are never destroyed: before any deletion, one batched
    ``git ls-files`` enumerates them, they join the preserved set, and every
    skipped path is returned to the caller for reporting. When git cannot be
    consulted inside a repository, the consultation raises and nothing is
    deleted (fail-closed).

    Args:
        output_dir: Directory whose contents are removed.
        preserved_relative_paths: Paths (relative to output_dir) kept across
            runs to support incremental processing.
        preserved_subtree_names: Top-level subdirectory names (e.g. ``"data"``)
            to skip wholesale, same treatment as ``.checkpoints``. For a
            project whose test suite treats output/ as a committed
            golden-fixture snapshot rather than disposable pipeline output
            (declared via a project-local preserve manifest — see
            ``clean_output_directories``), this avoids a fresh pipeline run
            silently deleting fixtures the test suite expects to find.

    Returns:
        Sorted tracked paths (relative to output_dir) that were skipped.
    """
    if output_dir.is_symlink():
        raise FileOperationError(f"Refusing to clean symlinked output directory: {output_dir}")
    tracked = tracked_files_under(output_dir)
    skipped = sorted(rel for rel in tracked if (output_dir / rel).is_file())
    protected = preserved_relative_paths | set(tracked)

    for item in output_dir.iterdir():
        if item.is_symlink():
            # A protected descendant does not confer ownership of the link target.
            if (
                Path(item.name) not in protected
                and item.name not in preserved_subtree_names
                and item.name != ".checkpoints"
            ):
                item.unlink()
            continue
        if item.is_dir():
            # Preserve .checkpoints directory to maintain pipeline resume capability
            if item.name == ".checkpoints":
                logger.debug(f"  Preserving {item.name}/ directory for checkpoint resume")
                continue

            if item.name in preserved_subtree_names:
                logger.debug(f"  Preserving {item.name}/ directory (project preserve manifest)")
                continue

            # Check if this subdirectory contains any preserved or tracked files
            has_protected = any(p.parts[0] == item.name for p in protected)
            if has_protected:
                # Selectively clean: remove everything except protected files
                clean_dir_preserving(item, output_dir, protected, logger)
            else:
                remove_output_entry(item)
        else:
            # Root-level files: preserve if in the preserve set (incremental pipeline)
            if Path(item.name) in protected:
                logger.debug(f"  Preserving file for incremental processing: {item.name}")
            else:
                item.unlink()

    return skipped
