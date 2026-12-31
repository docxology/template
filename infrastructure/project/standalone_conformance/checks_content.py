"""File, layout, docs, and API content checks for standalone conformance."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt

from infrastructure.project.standalone_conformance.metadata import read_text
from infrastructure.project.standalone_conformance.models import (
    RECOMMENDED,
    REQUIRED,
    Check,
    make_check,
    skipped,
)

_API_STUB = re.compile(
    r"\b(?:todo|tbd|placeholders?|lorem\s+ipsum|coming\s+soon|to\s+be\s+written)\b|filename\.png|\{\{",
    re.IGNORECASE,
)
# Keep scanning the link label, directory, fragment and title.
_BACKLOG_PATH = re.compile(
    r"((?:\]\(|^ {0,3}\[[^\]\r\n]+\]:)[ \t]*<?(?:[^\s()<>\[\]]*/)?)TODO\.md(?=[?#>)]|[ \t]|$)",
    re.IGNORECASE | re.MULTILINE,
)
_TOKEN_EXAMPLE = r"`(?:\{\{TOKEN\}\}|<<TOKEN>>)`"
_API_TERMS = re.compile(
    rf"\b(?:literal|syntax|pattern)[ \t]+{_TOKEN_EXAMPLE}"
    rf"|{_TOKEN_EXAMPLE}(?=[ \t]+(?:templates?|values?|syntax|notation|markers?|patterns?)\b)"
    r"|\b(?:synthetic|sample|example)[ \t]+placeholders?\b"
    r"|\bplaceholder[ \t]+(?:option|attribute|parameter)\b",
    re.IGNORECASE,
)
# A closing delimiter on the same operand can signal an unresolved
# <<field>>, but a separate right shift after a parenthesis is independent.
_SHIFT = re.compile(r"(?<=[\w)\]])[ \t]*<<(?=[ \t]*(?:\w|\())(?![^()<>\r\n]*>>)")


def _has_api_stub(text: str) -> bool:
    """Allow arithmetic shifts only inside code and check rendered emphasis."""
    if _API_STUB.search(text):
        return True
    remaining = text.count("<<")
    if not remaining and not re.search(r"(?<!\w)_(?=\S)", text):
        return False
    for token in MarkdownIt("commonmark").parse(text):
        if token.type in {"fence", "code_block"}:
            remaining -= len(_SHIFT.findall(token.content))
        for child in token.children or ():
            if child.type == "code_inline":
                remaining -= len(_SHIFT.findall(child.content))
            elif child.type == "text" and _API_STUB.search(child.content):
                return True
    return remaining != 0


def _nonempty(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _license_declared_elsewhere(root: Path) -> str | None:
    candidates: list[Path] = []
    for name in ("NOTICE.md", "NOTICE", "COPYING", "LICENSE.md", "LICENSE.txt", "LICENSE-APACHE"):
        candidates.append(root / name)
    candidates.extend(sorted(root.glob("LICENSE.*")))
    for candidate in candidates:
        if candidate.name == "LICENSE" or not _nonempty(candidate):
            continue
        text = (read_text(candidate) or "").lower()
        if candidate.name.startswith(("LICENSE", "COPYING")):
            return candidate.name
        if "licen" in text:
            return candidate.name
    return None


def _is_placeholder_content(text: str) -> bool:
    stripped = text.strip()
    if len("".join(stripped.split())) < 40:
        return True
    prose = _API_TERMS.sub(" ", _BACKLOG_PATH.sub(r"\1", stripped))
    if _has_api_stub(prose):
        return True
    body_lines = [line.strip() for line in stripped.splitlines() if line.strip() and not line.strip().startswith("#")]
    return not body_lines


def _file_checks(
    root: Path,
    profile: dict[str, Any],
    checks: list[Check],
) -> None:
    manuscript = profile.get("manuscript", {}) if isinstance(profile.get("manuscript"), dict) else {}
    manuscript_root = str(manuscript.get("root", "docs/manuscript")).rstrip("/")
    not_planned = bool(manuscript.get("not_planned", False))
    not_planned_reason = str(manuscript.get("not_planned_reason", "")).strip()
    for rel in [str(item) for item in profile.get("required_files", [])]:
        check_id = f"files.required.{rel}"
        if not_planned and (rel == manuscript_root or rel.startswith(manuscript_root + "/")):
            checks.append(
                skipped(
                    check_id, "files", REQUIRED, f"manuscript not planned: {not_planned_reason or 'reason missing'}"
                )
            )
            continue
        target = root / rel
        if rel == "LICENSE" and not _nonempty(target):
            alternate = _license_declared_elsewhere(root)
            ok = alternate is not None
            detail = f"license declared in {alternate}" if alternate else "LICENSE missing or empty"
            remediation = "Add LICENSE (Apache-2.0 by default) or document the license in NOTICE.md."
        else:
            ok = _nonempty(target)
            detail = f"{rel} present" if ok else f"{rel} missing or empty"
            remediation = f"Add a non-empty {rel} file."
        checks.append(make_check(check_id, "files", REQUIRED, ok, detail, remediation))
    for rel in [str(item) for item in profile.get("recommended_files", [])]:
        check_id = f"files.recommended.{rel}"
        target = root / rel
        ok = _nonempty(target)
        checks.append(
            make_check(
                check_id,
                "files",
                RECOMMENDED,
                ok,
                f"{rel} present" if ok else f"recommended {rel} missing",
                f"Add {rel} to match the reference standard.",
            )
        )


def _layout_checks(
    root: Path,
    profile: dict[str, Any],
    checks: list[Check],
    test_suite: tuple[list[Path], str | None, int],
) -> None:
    manuscript = profile.get("manuscript", {}) if isinstance(profile.get("manuscript"), dict) else {}
    ci = profile.get("ci", {}) if isinstance(profile.get("ci"), dict) else {}
    not_planned = bool(manuscript.get("not_planned", False))
    local_only = bool(ci.get("local_only", False)) and bool(str(ci.get("local_only_reason", "")).strip())
    for rel in [str(item) for item in profile.get("required_directories", [])]:
        check_id = f"dirs.required.{rel}"
        if rel == "docs/manuscript" and not_planned:
            checks.append(skipped(check_id, "layout", REQUIRED, "manuscript not planned"))
            continue
        if rel == ".github/workflows" and local_only:
            checks.append(skipped(check_id, "layout", REQUIRED, "CI local-only policy declared"))
            continue
        if rel == "tests" and test_suite[1] == "test":
            checks.append(make_check(check_id, "layout", REQUIRED, True, "alternate test/ directory carries the suite"))
            continue
        ok = (root / rel).is_dir()
        checks.append(
            make_check(
                check_id,
                "layout",
                REQUIRED,
                ok,
                f"{rel}/ present" if ok else f"{rel}/ missing",
                f"Create the {rel}/ directory.",
            )
        )


def _docs_checks(root: Path, profile: dict[str, Any], checks: list[Check], visibility: str) -> None:
    readme_text = (read_text(root / "README.md") or "").lower()
    tokens = ["docs/", "test", "license"] + (["citation"] if visibility == "public" else [])
    for token in tokens:
        ok = token in readme_text
        checks.append(
            make_check(
                f"readme.{token.strip('/')}",
                "docs",
                REQUIRED,
                ok,
                f"README mentions {token!r}" if ok else f"README does not mention {token!r}",
                f"Mention {token!r} in README.md.",
            )
        )
    guides_dir = root / "docs" / "guides"
    guides = (
        sorted(path for path in guides_dir.glob("*.md") if path.name != "README.md" and _nonempty(path))
        if guides_dir.is_dir()
        else []
    )
    checks.append(
        make_check(
            "docs.guides",
            "docs",
            REQUIRED,
            len(guides) >= 2,
            f"{len(guides)} guide(s) under docs/guides/",
            "Add at least two task-oriented guides under docs/guides/.",
        )
    )
    releases_dir = root / "docs" / "releases"
    releases = sorted(path for path in releases_dir.glob("*.md") if _nonempty(path)) if releases_dir.is_dir() else []
    checks.append(
        make_check(
            "docs.releases",
            "docs",
            RECOMMENDED,
            bool(releases),
            f"{len(releases)} release note(s) under docs/releases/",
            "Add dated release notes under docs/releases/.",
        )
    )
    agents_text = (read_text(root / "AGENTS.md") or "").lower()
    if agents_text:
        guardrail_tokens = ("secret", "force", "tag", "generated")
        missing = [token for token in guardrail_tokens if token not in agents_text]
        checks.append(
            make_check(
                "agents.guardrails",
                "docs",
                RECOMMENDED,
                not missing,
                "AGENTS.md covers secrets/force-push/tags/generated artifacts"
                if not missing
                else f"AGENTS.md guardrails missing keywords: {', '.join(missing)}",
                "Add guardrails banning secrets, force-pushes, moved tags, and hand-edited generated artifacts.",
            )
        )
    else:
        checks.append(
            make_check("agents.guardrails", "docs", RECOMMENDED, False, "AGENTS.md missing", "Add AGENTS.md.")
        )


def _api_checks(root: Path, profile: dict[str, Any], checks: list[Check]) -> None:
    api = profile.get("api_docs", {}) if isinstance(profile.get("api_docs"), dict) else {}
    api_dir = root / str(api.get("directory", "docs/api"))
    readme_rel = str(api.get("readme", "docs/api/README.md"))
    index_rel = str(api.get("generated_index", "docs/api/index.md"))
    agents_rel = str(api.get("agents", "docs/api/AGENTS.md"))
    readme_path = root / readme_rel
    index_path = root / index_rel
    readme_text = read_text(readme_path) if readme_path.is_file() else None
    index_text = read_text(index_path) if index_path.is_file() else None
    extra_entries: list[tuple[str, str]] = []
    if api_dir.is_dir():
        for path in sorted(api_dir.glob("*.md")):
            rel = path.relative_to(root).as_posix()
            if rel in {readme_rel, index_rel}:
                continue
            text = read_text(path)
            if text is not None:
                extra_entries.append((rel, text))
    entries: list[tuple[str, str]] = []
    if readme_text is not None:
        entries.append((readme_rel, readme_text))
    if index_text is not None:
        entries.append((index_rel, index_text))
    entries.extend(extra_entries)
    nonempty_entries = [(rel, text) for rel, text in entries if text.strip()]
    checks.append(
        make_check(
            "api.docs",
            "api",
            REQUIRED,
            api_dir.is_dir() and bool(nonempty_entries),
            f"{len(nonempty_entries)} non-empty API doc file(s)"
            if nonempty_entries
            else "docs/api/ has no substantive documentation",
            "Add docs/api/README.md describing the API and how it is generated.",
        )
    )
    placeholders = [rel for rel, text in entries if _is_placeholder_content(text)]
    if not nonempty_entries:
        checks.append(
            make_check(
                "api.placeholder",
                "api",
                REQUIRED,
                False,
                "no API documentation content to validate",
                "Write real docs/api/README.md content (or generate docs/api/index.md).",
            )
        )
    else:
        checks.append(
            make_check(
                "api.placeholder",
                "api",
                REQUIRED,
                not placeholders,
                "API docs are substantive"
                if not placeholders
                else f"placeholder content in: {', '.join(placeholders)}",
                "Replace placeholder API docs with real module/function documentation.",
            )
        )
    index_ok = index_text is not None and index_rel not in placeholders
    checks.append(
        make_check(
            "api.index",
            "api",
            RECOMMENDED,
            index_ok,
            f"{index_rel} generated index present" if index_ok else f"{index_rel} missing or placeholder",
            "Add a reproducible generated API index at docs/api/index.md.",
        )
    )
    checks.append(
        make_check(
            "api.agents",
            "api",
            RECOMMENDED,
            _nonempty(root / agents_rel),
            f"{agents_rel} present" if _nonempty(root / agents_rel) else f"{agents_rel} missing",
            "Add docs/api/AGENTS.md describing how agents regenerate API docs.",
        )
    )


__all__ = [
    "_api_checks",
    "_docs_checks",
    "_file_checks",
    "_layout_checks",
    "_nonempty",
]
