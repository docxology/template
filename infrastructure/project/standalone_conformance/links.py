"""Relative Markdown link checks for standalone repositories."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

from infrastructure.project.standalone_conformance.metadata import read_text, tracked_markdown_files

_LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_PLACEHOLDER_RE = re.compile(r"\{\{|<<|filename\.(?:png|jpe?g|svg|pdf)|<[A-Za-z0-9_ -]+>")


@dataclass(frozen=True)
class LinkIssue:
    """One unresolved or non-portable relative link."""

    path: str
    line: int
    target: str
    kind: str
    detail: str


def _strip_code(text: str) -> list[str]:
    """Return lines with fenced blocks blanked and inline code removed, preserving line numbers."""
    lines: list[str] = []
    in_fence = False
    fence_marker = ""
    for line in text.splitlines():
        match = _FENCE_RE.match(line) if "```" in line or "~~~" in line else None
        if match:
            marker = match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            lines.append("")
            continue
        if in_fence:
            lines.append("")
        else:
            lines.append(_INLINE_CODE_RE.sub("", line) if "`" in line else line)
    return lines


def iter_links(text: str) -> list[tuple[int, str]]:
    """Return ``(line_number, raw_target)`` pairs for Markdown links outside code."""
    found: list[tuple[int, str]] = []
    for line_no, line in enumerate(_strip_code(text), start=1):
        # Removing inline code can join a label and target. Check the stripped line.
        if "](" not in line or "[" not in line:
            continue
        for match in _LINK_RE.finditer(line):
            found.append((line_no, match.group(1)))
    return found


def clean_target(raw: str) -> str:
    """Strip Markdown link titles and angle brackets from a raw target."""
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        return target[1 : target.index(">")].strip()
    if not target:
        return ""
    return target.split()[0]


def _path_has_prefix(rel: str, prefix: str) -> bool:
    normalized = prefix.strip().lstrip("./")
    if not normalized:
        return False
    if normalized.endswith("/"):
        return rel.startswith(normalized)
    return rel == normalized or rel.startswith(normalized + "/")


def check_markdown_file(
    root: Path,
    markdown_path: Path,
    *,
    generated_prefixes: tuple[str, ...] = ("output/",),
) -> list[LinkIssue]:
    """Check one Markdown file's relative links against the filesystem."""
    resolved_root = root.resolve()
    try:
        rel_path = markdown_path.resolve().relative_to(resolved_root).as_posix()
    except ValueError:
        rel_path = markdown_path.name
    text = read_text(markdown_path)
    if text is None:
        return []
    issues: list[LinkIssue] = []
    for line_no, raw in iter_links(text):
        target = clean_target(raw)
        if not target or target.startswith("#") or target.startswith("//") or _SCHEME_RE.match(target):
            continue
        if _PLACEHOLDER_RE.search(target):
            issues.append(
                LinkIssue(rel_path, line_no, target, "placeholder", f"unresolved placeholder link target: {target}")
            )
            continue
        if target.startswith("/"):
            issues.append(
                LinkIssue(
                    rel_path,
                    line_no,
                    target,
                    "absolute",
                    f"root-relative link is not portable: {target}",
                )
            )
            continue
        cleaned = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not cleaned:
            continue
        try:
            candidate = (markdown_path.parent / cleaned).resolve()
        except (OSError, RuntimeError):
            issues.append(LinkIssue(rel_path, line_no, target, "broken", f"cannot resolve link target: {target}"))
            continue
        try:
            rel_target = candidate.relative_to(resolved_root).as_posix()
        except ValueError:
            issues.append(
                LinkIssue(rel_path, line_no, target, "escape", f"link target escapes repository root: {target}")
            )
            continue
        if candidate.exists():
            continue
        if any(_path_has_prefix(rel_target, prefix) for prefix in generated_prefixes):
            issues.append(
                LinkIssue(
                    rel_path,
                    line_no,
                    target,
                    "generated",
                    f"generated target {rel_target} is absent in a clean checkout; regenerate before render",
                )
            )
            continue
        issues.append(LinkIssue(rel_path, line_no, target, "broken", f"missing link target {rel_target}"))
    return issues


def find_link_issues(
    root: Path | str,
    *,
    exclude_prefixes: tuple[str, ...] = (),
    generated_prefixes: tuple[str, ...] = ("output/",),
) -> list[LinkIssue]:
    """Check all tracked Markdown files under *root* for relative-link issues."""
    resolved_root = Path(root).resolve()
    files = tuple(tracked_markdown_files(resolved_root, exclude_prefixes))
    return link_issues_for_files(resolved_root, files, generated_prefixes)


def link_issues_for_files(root: Path, files: tuple[Path, ...], generated_prefixes: tuple[str, ...]) -> list[LinkIssue]:
    """Check a prefiltered inventory without asking Git for it again."""
    issues: list[LinkIssue] = []
    for markdown_path in files:
        issues.extend(check_markdown_file(root, markdown_path, generated_prefixes=generated_prefixes))
    return sorted(issues, key=lambda item: (item.path, item.line, item.target, item.kind))


__all__ = [
    "LinkIssue",
    "check_markdown_file",
    "clean_target",
    "find_link_issues",
    "iter_links",
    "link_issues_for_files",
]
