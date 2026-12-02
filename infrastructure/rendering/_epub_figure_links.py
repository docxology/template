"""Restore the chapter component of unambiguous Pandoc EPUB figure links."""

from __future__ import annotations

import os
import stat
import tempfile
import zipfile
from copy import copy
from pathlib import Path

from infrastructure.rendering._epub_package_validation import (
    _XHTML_NAMESPACE,
    _BrokenFigureLink,
    _epub_package_link_issues,
)


def _replace_figure_hrefs(payload: bytes, repairs: dict[int, _BrokenFigureLink]) -> bytes:
    """Change exact parsed XHTML anchor attributes while retaining XML namespaces."""
    from defusedxml.common import DefusedXmlException
    from defusedxml.minidom import parseString

    try:
        parsed = parseString(payload)
    except (DefusedXmlException, Exception) as exc:
        if isinstance(exc, (MemoryError, RecursionError)):
            raise
        raise ValueError(f"cannot rewrite malformed EPUB figure links: {exc}") from exc

    with parsed as document:
        anchors = document.getElementsByTagNameNS(_XHTML_NAMESPACE, "a")
        for ordinal, issue in repairs.items():
            if ordinal >= len(anchors) or anchors[ordinal].getAttribute("href") != issue.href:
                raise ValueError(f"EPUB figure link differs from its parsed source: {issue.member}")
            assert issue.replacement is not None
            anchors[ordinal].setAttribute("href", issue.replacement)
        try:
            return bytes(document.toxml(encoding="utf-8"))
        except UnicodeError as exc:
            raise ValueError(f"cannot rewrite malformed EPUB figure links: {exc}") from exc


def apply_epub_figure_links(epub_path: Path) -> None:
    """Validate the private package structure and apply unique figure relocations.

    Only chapters with actual repairs are rewritten. Unknown destinations and
    ambiguous or chapter-qualified figure mistakes cannot produce a repair.
    The caller independently validates the resulting package after finalization.
    """
    if epub_path.is_symlink():
        raise ValueError(f"refusing to rewrite EPUB through symlink: {epub_path}")
    original_mode = stat.S_IMODE(epub_path.stat().st_mode)
    temporary_path: Path | None = None
    try:
        with zipfile.ZipFile(epub_path) as source:
            repairs: dict[str, dict[int, _BrokenFigureLink]] = {}
            for issue in _epub_package_link_issues(source):
                if issue.replacement is None:
                    raise issue.error()
                pending = repairs.setdefault(issue.member, {})
                if pending.setdefault(issue.ordinal, issue) != issue:
                    raise ValueError(f"EPUB packages disagree on a figure link in {issue.member}")
            if not repairs:
                return

            with tempfile.NamedTemporaryFile(
                prefix=f".{epub_path.name}.", suffix=".figure-links", dir=epub_path.parent, delete=False
            ) as handle:
                temporary_path = Path(handle.name)
            with zipfile.ZipFile(temporary_path, "w") as destination:
                destination.comment = source.comment
                for info in source.infolist():
                    payload = b"" if info.is_dir() else source.read(info)
                    if info.filename in repairs:
                        payload = _replace_figure_hrefs(payload, repairs[info.filename])
                    target_info = copy(info)
                    destination.writestr(target_info, payload)
                    target_info.external_attr = info.external_attr
        temporary_path.chmod(original_mode)
        os.replace(temporary_path, epub_path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
