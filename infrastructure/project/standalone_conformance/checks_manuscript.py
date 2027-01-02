"""Manuscript and version-consistency checks for standalone repository conformance."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from infrastructure.project.standalone_conformance.metadata import (
    changelog_versions,
    citation_info,
    codemeta_version,
    is_valid_calver,
    is_valid_version,
    normalize_version,
    package_json_info,
    package_versions,
    planned_calver,
    pyproject_version,
    read_text,
    version_file_info,
    zenodo_version,
)
from infrastructure.project.standalone_conformance.models import (
    RECOMMENDED,
    REQUIRED,
    Check,
    make_check,
    skipped,
)
from infrastructure.project.standalone_conformance.published_sidecars import published_sidecars
from infrastructure.project.standalone_conformance.remote import RepositoryIdentity

_PLACEHOLDER_RE = re.compile(r"\{\{[^}]+\}\}|<<[^>]+>>")


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_manuscript_sources(ms_root: Path, files: object) -> tuple[list[str], list[str]]:
    """Return ``(valid_sources, issues)`` for the ordered ``files`` list."""
    if not isinstance(files, list) or not files:
        return [], ["files must be a non-empty ordered list"]
    valid: list[str] = []
    issues: list[str] = []
    resolved_root = ms_root.resolve()
    for item in files:
        if not isinstance(item, str) or not item.strip():
            issues.append(f"invalid file entry {item!r}")
            continue
        rel = item.strip()
        candidate = ms_root / rel
        try:
            resolved = candidate.resolve()
            resolved.relative_to(resolved_root)
        except (OSError, RuntimeError, ValueError):
            issues.append(f"{rel} escapes {ms_root.name}/")
            continue
        if not candidate.is_file():
            issues.append(f"{rel} is missing")
            continue
        text = read_text(candidate)
        if text is None or not text.strip():
            issues.append(f"{rel} is empty")
            continue
        valid.append(rel)
    return valid, issues


def manuscript_checks(
    root: Path,
    profile: dict[str, Any],
    config_info: dict[str, Any],
) -> list[Check]:
    """Build all manuscript-source and configuration checks."""
    checks: list[Check] = []
    manuscript = profile.get("manuscript", {}) if isinstance(profile.get("manuscript"), dict) else {}
    root_rel = str(manuscript.get("root", "docs/manuscript"))
    bib_rel = str(manuscript.get("bibliography", f"{root_rel}/references.bib"))
    not_planned = bool(manuscript.get("not_planned", False))
    reason = str(manuscript.get("not_planned_reason", "")).strip()
    if not_planned:
        if not reason:
            checks.append(
                make_check(
                    "manuscript.not-planned",
                    "manuscript",
                    REQUIRED,
                    False,
                    "manuscript.not_planned is true but manuscript.not_planned_reason is empty",
                    "Add a non-empty manuscript.not_planned_reason to compliance_profile.yaml.",
                )
            )
        else:
            checks.append(
                skipped("manuscript.scope", "manuscript", REQUIRED, f"manuscript explicitly not planned: {reason}")
            )
        return checks

    ms_root = root / root_rel
    checks.append(
        make_check(
            "manuscript.location",
            "manuscript",
            REQUIRED,
            ms_root.is_dir(),
            f"{root_rel}/ {'exists' if ms_root.is_dir() else 'is missing'}"
            + (
                ""
                if ms_root.is_dir() or not (root / "manuscript").is_dir()
                else "; found legacy root manuscript/ instead"
            ),
            f"Keep manuscript sources under {root_rel}/ (with config.yaml, references.bib, and section files).",
        )
    )
    root_ms = root / "manuscript"
    legacy_root = root_ms.is_dir() and not ms_root.is_dir()
    if legacy_root:
        checks.append(
            make_check(
                "manuscript.path-convention",
                "manuscript",
                REQUIRED,
                False,
                "manuscript sources live at repo-root manuscript/ instead of docs/manuscript/",
                "Move the standalone manuscript sources to docs/manuscript/ and keep output/ generated.",
            )
        )
    else:
        checks.append(make_check("manuscript.path-convention", "manuscript", REQUIRED, True, "docs/ layout convention"))

    if not config_info.get("present"):
        checks.append(
            make_check(
                "manuscript.config",
                "manuscript",
                REQUIRED,
                False,
                f"{config_info.get('path', 'docs/manuscript/config.yaml')} is missing",
                "Add docs/manuscript/config.yaml with paper.title, paper.version, authors, and files.",
            )
        )
        return checks
    data = config_info.get("data")
    parse_error = config_info.get("error")
    checks.append(
        make_check(
            "manuscript.config-parse",
            "manuscript",
            REQUIRED,
            parse_error is None and isinstance(data, dict),
            parse_error or f"{config_info.get('path')} parsed",
            "Fix the YAML syntax in docs/manuscript/config.yaml.",
        )
    )
    if not isinstance(data, dict):
        return checks

    paper = data.get("paper") if isinstance(data.get("paper"), dict) else {}
    checks.append(
        make_check(
            "manuscript.paper.title",
            "manuscript",
            REQUIRED,
            _nonempty(paper.get("title") if isinstance(paper, dict) else None),
            "paper.title is declared"
            if isinstance(paper, dict) and _nonempty(paper.get("title"))
            else "paper.title is missing",
            "Set a non-empty paper.title in docs/manuscript/config.yaml.",
        )
    )
    paper_version = normalize_version(paper.get("version") if isinstance(paper, dict) else None)
    checks.append(
        make_check(
            "manuscript.paper.version",
            "manuscript",
            REQUIRED,
            paper_version is not None,
            f"paper.version={paper_version!r}",
            "Set paper.version to the package version.",
        )
    )
    authors = data.get("authors")
    authors_ok = isinstance(authors, list) and bool(authors) and all(bool(item) for item in authors)
    checks.append(
        make_check(
            "manuscript.authors",
            "manuscript",
            REQUIRED,
            authors_ok,
            f"{len(authors) if isinstance(authors, list) else 0} author entr(ies)",
            "Add at least one author entry to docs/manuscript/config.yaml.",
        )
    )
    listed_files = data.get("files")
    valid_sources, source_issues = _check_manuscript_sources(ms_root, listed_files)
    listed_count = len(listed_files) if isinstance(listed_files, list) else 0
    checks.append(
        make_check(
            "manuscript.files",
            "manuscript",
            REQUIRED,
            isinstance(listed_files, list) and bool(listed_files),
            f"{listed_count} source file(s) listed",
            "Declare an ordered non-empty files: list in docs/manuscript/config.yaml.",
        )
    )
    checks.append(
        make_check(
            "manuscript.sources",
            "manuscript",
            REQUIRED,
            not source_issues,
            "all listed manuscript sources exist and are non-empty"
            if not source_issues
            else "; ".join(source_issues[:6]),
            "Fix the listed files: list so every source exists under docs/manuscript/ and is non-empty.",
        )
    )
    placeholder_hits: list[str] = []
    for rel in valid_sources:
        text = read_text(ms_root / rel) or ""
        for match in _PLACEHOLDER_RE.finditer(text):
            placeholder_hits.append(f"{rel}: {match.group(0)}")
            if len(placeholder_hits) >= 8:
                break
        if len(placeholder_hits) >= 8:
            break
    checks.append(
        make_check(
            "manuscript.placeholders",
            "manuscript",
            REQUIRED,
            not placeholder_hits,
            "no unresolved result placeholders"
            if not placeholder_hits
            else f"unresolved placeholders: {', '.join(placeholder_hits[:5])}",
            "Hydrate or remove unresolved {{token}} / <<TOKEN>> placeholders from manuscript sources.",
        )
    )
    bib_path = root / bib_rel
    bib_text = read_text(bib_path) if bib_path.is_file() else None
    bib_ok = bool(bib_text and bib_text.strip() and "@" in bib_text)
    checks.append(
        make_check(
            "manuscript.bibliography",
            "manuscript",
            REQUIRED,
            bib_ok,
            f"{bib_rel} contains BibTeX entries" if bib_ok else f"{bib_rel} is missing, empty, or has no @entries",
            "Add a non-empty BibTeX bibliography at docs/manuscript/references.bib.",
        )
    )
    publication = data.get("publication")
    checks.append(
        make_check(
            "manuscript.publication",
            "manuscript",
            RECOMMENDED,
            isinstance(publication, dict) and bool(publication),
            "publication block present"
            if isinstance(publication, dict) and publication
            else "publication block missing",
            "Add a publication block with release_status and visibility to config.yaml.",
        )
    )
    release_status = publication.get("release_status") if isinstance(publication, dict) else None
    checks.append(
        make_check(
            "manuscript.publication.release-status",
            "manuscript",
            RECOMMENDED,
            _nonempty(release_status),
            f"publication.release_status={release_status!r}",
            "Declare publication.release_status (for example unreleased or published) in config.yaml.",
        )
    )
    dir_field = data.get("manuscript_dir")
    if dir_field is None and isinstance(data.get("manuscript"), dict):
        dir_field = data["manuscript"].get("dir")
    checks.append(
        make_check(
            "manuscript.dir-field",
            "manuscript",
            RECOMMENDED,
            _nonempty(dir_field),
            f"manuscript_dir={dir_field!r}",
            "Declare manuscript_dir: docs/manuscript in config.yaml for standalone tooling.",
        )
    )
    checks.append(
        make_check(
            "manuscript.figures",
            "manuscript",
            RECOMMENDED,
            (ms_root / "figures").is_dir(),
            f"{root_rel}/figures/ exists" if (ms_root / "figures").is_dir() else f"{root_rel}/figures/ missing",
            "Add docs/manuscript/figures/ (with a registry or README) when figures are used.",
        )
    )
    return checks


def _version_check(
    check_id: str,
    source_label: str,
    primary: str,
    other: tuple[str | None, str | None, bool],
    *,
    missing_level: str = RECOMMENDED,
) -> Check:
    version, error, present = other
    if not present:
        return skipped(check_id, "versioning", REQUIRED, f"{source_label} not present")
    if error:
        return make_check(
            check_id,
            "versioning",
            REQUIRED,
            False,
            error,
            f"Fix {source_label} so its version field is readable.",
        )
    if version is None:
        return make_check(
            check_id,
            "versioning",
            missing_level,
            False,
            f"{source_label} has no version field (primary {primary!r})",
            f"Declare version in {source_label} matching {primary!r}.",
        )
    ok = version == primary
    return make_check(
        check_id,
        "versioning",
        REQUIRED,
        ok,
        f"{source_label} version={version!r} vs primary {primary!r}",
        f"Align {source_label} version with {primary!r} or update every version source together.",
    )


def _npm_calendar_check(version: str | None, primary: str) -> Check:
    """Require the exact npm spelling of a three-component calendar date."""
    expected = None
    if is_valid_calver(primary) and primary.count(".") == 2:
        expected = ".".join(str(int(part)) for part in primary.split("."))
    return make_check(
        "versioning.package-json",
        "versioning",
        REQUIRED,
        expected is not None and version == expected,
        f"package.json version={version!r}, expected npm spelling {expected!r} for {primary!r}",
        "Use a YYYY.MM.DD primary date and the same three numbers without padding in package.json.",
    )


def _unreleased_publication(publication: object, primary: str) -> bool:
    """A planned version must not carry a conflicting manuscript release claim."""
    if publication is None:
        return True
    if not isinstance(publication, dict):
        return False
    return (
        publication.get("release_status", "unreleased") in ("unreleased", "source")
        and not any(publication.get(key) for key in ("doi", "version_doi", "version_record", "date_released"))
        and normalize_version(publication.get("last_published_version")) != primary
        and normalize_version(publication.get("intended_version", primary)) == primary
    )


def versioning_checks(
    root: Path,
    profile: dict[str, Any],
    config_info: dict[str, Any],
    *,
    require_calver: bool = False,
    respect_mirror_publications: bool = False,
    identity: RepositoryIdentity | None = None,
) -> list[Check]:
    """Build version-consistency checks across metadata sources."""
    checks: list[Check] = []
    visibility = str(profile.get("visibility", "public"))
    py_version, py_error, py_present = pyproject_version(root)
    policy = profile.get("versioning")
    declared = isinstance(policy, dict) and "package_json_format" in policy
    pkg_json = package_json_info(root, exact=declared)
    ver_file = version_file_info(root)
    raw_data = config_info.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    raw_paper = data.get("paper")
    paper: dict[str, Any] = raw_paper if isinstance(raw_paper, dict) else {}
    ms_version = normalize_version(paper.get("version"))
    citation = citation_info(root)

    if py_present:
        checks.append(
            make_check(
                "versioning.pyproject",
                "versioning",
                REQUIRED,
                py_version is not None and py_error is None,
                py_error or f"pyproject version={py_version!r}",
                "Set [project].version in pyproject.toml.",
            )
        )
    elif visibility == "public":
        checks.append(
            make_check(
                "versioning.pyproject",
                "versioning",
                REQUIRED,
                False,
                "pyproject.toml is missing",
                "Add pyproject.toml declaring [project].version and dependencies.",
            )
        )
    else:
        checks.append(skipped("versioning.pyproject", "versioning", REQUIRED, "pyproject.toml not present"))

    primary = py_version or pkg_json[0] or ver_file[0] or ms_version
    checks.append(
        make_check(
            "versioning.primary",
            "versioning",
            REQUIRED,
            primary is not None,
            f"primary version={primary!r}",
            "Declare a version in pyproject.toml, package.json, VERSION, or docs/manuscript/config.yaml.",
        )
    )
    checks.append(
        make_check(
            "versioning.format",
            "versioning",
            REQUIRED,
            is_valid_version(primary),
            f"version {primary!r} should be SemVer X.Y.Z or CalVer YYYY.MM.DD[.N]",
            "Use SemVer (X.Y.Z) or CalVer (YYYY.MM.DD[.N]) for the primary version.",
        )
    )
    if require_calver:
        checks.append(
            make_check(
                "versioning.calver",
                "versioning",
                REQUIRED,
                is_valid_calver(primary),
                f"primary version={primary!r}, expected a calendar date YYYY.MM.DD[.N]",
                "Use a real zero-padded date with an optional numeric revision and align all version sources.",
            )
        )
    if primary is None:
        return checks

    missing_level = REQUIRED if require_calver else RECOMMENDED
    if declared:
        if isinstance(policy, dict) and policy.get("scheme") == "calver" and policy.get("package_json_format") == "npm":
            checks.append(_npm_calendar_check(pkg_json[0], primary))
        else:
            checks.append(
                make_check(
                    "versioning.package-json",
                    "versioning",
                    REQUIRED,
                    False,
                    "Invalid package_json_format or versioning scheme.",
                    "Choose the npm format with the calver scheme, or omit the format.",
                )
            )
    else:
        checks.append(
            _version_check("versioning.package-json", "package.json", primary, pkg_json, missing_level=missing_level)
        )
    checks.append(_version_check("versioning.version-file", "VERSION", primary, ver_file))

    if ms_version is not None or config_info.get("present"):
        checks.append(
            make_check(
                "versioning.manuscript",
                "versioning",
                REQUIRED if ms_version is not None else missing_level,
                ms_version == primary,
                f"manuscript paper.version={ms_version!r} vs primary {primary!r}",
                "Align docs/manuscript/config.yaml paper.version with the package version.",
            )
        )

    publication = data.get("publication")
    if require_calver and isinstance(publication, dict) and "intended_version" in publication:
        intended = normalize_version(publication["intended_version"])
        checks.append(
            make_check(
                "versioning.intended",
                "versioning",
                REQUIRED,
                intended == primary,
                f"publication.intended_version={intended!r} vs primary {primary!r}",
                "Align the intended release version with the package version.",
            )
        )

    changelog_path = root / "CHANGELOG.md"
    changelog_text = read_text(changelog_path) or ""
    historical = (
        published_sidecars(root, data, primary, identity=identity)
        if respect_mirror_publications and ms_version == primary
        else {}
    )
    if citation["present"]:
        if visibility == "public":
            missing = citation.get("missing", ())
            planned = (
                missing == ("date-released",)
                and citation.get("version") == primary
                and citation.get("claims_release") is False
                and _unreleased_publication(publication, primary)
                and planned_calver(changelog_text, primary)
            )
            detail = "CITATION.cff required fields present"
            parsed = citation.get("parsed") is True
            if not parsed:
                detail = citation.get("error") or "CITATION.cff must be a valid YAML mapping"
            elif planned:
                detail = f"Planned CalVer {primary} has no release date yet"
            elif missing:
                detail = f"CITATION.cff missing fields: {', '.join(missing)}"
            checks.append(
                make_check(
                    "versioning.citation.fields",
                    "versioning",
                    REQUIRED,
                    parsed and (not missing or planned),
                    detail,
                    "Supply all public citation fields. Omit date-released only for a planned CalVer edition.",
                )
            )
        cited = citation.get("version")
        if (
            visibility == "public"
            and citation.get("parsed") is True
            and citation.get("fields", {}).get("date-released")
            and cited == primary
        ):
            readme = read_text(root / "README.md") or ""
            version_pattern = re.escape(primary)
            status_line = re.compile(
                rf"^Intended release:\s*v?{version_pattern}\s*[—–-]\s*unreleased\.?[ \t]*$",
                re.IGNORECASE | re.MULTILINE,
            )
            pending_edition = re.compile(
                rf"·\s*intended\s+v?{version_pattern}\s*\(unreleased\)",
                re.IGNORECASE,
            )
            if status_line.search(readme) or pending_edition.search(readme):
                checks.append(
                    make_check(
                        "versioning.citation.release-state",
                        "versioning",
                        REQUIRED,
                        False,
                        f"CITATION.cff dates the release of {primary}, which README.md marks as unreleased",
                        "Verify the release record and reconcile README.md and CITATION.cff for this version.",
                    )
                )
        exported = (
            visibility == "public"
            and not citation.get("missing")
            and "CITATION.cff" in historical
            and cited == historical["CITATION.cff"]
            and planned_calver(changelog_text, primary)
        )
        checks.append(
            make_check(
                "versioning.citation",
                "versioning",
                REQUIRED,
                cited == primary or exported,
                f"CITATION.cff matches exported DOI edition {cited!r} (pending version {primary!r})"
                if exported
                else f"CITATION.cff version={cited!r} vs primary {primary!r}",
                "Verify the export inventory, creators and DOI records before changing a historical citation."
                if respect_mirror_publications and visibility == "public"
                else "Align CITATION.cff version with the package version.",
            )
        )
    elif visibility == "public":
        checks.append(
            make_check(
                "versioning.citation",
                "versioning",
                REQUIRED,
                False,
                "CITATION.cff is missing",
                "Add CITATION.cff with CFF 1.2.0 metadata matching the package version.",
            )
        )

    for check_id, filename, info in (
        ("versioning.codemeta", "codemeta.json", codemeta_version(root)),
        ("versioning.zenodo", ".zenodo.json", zenodo_version(root)),
    ):
        if filename in historical and info[0] == historical[filename]:
            checks.append(
                make_check(
                    check_id,
                    "versioning",
                    REQUIRED,
                    True,
                    f"{filename} matches exported DOI edition {info[0]!r} (pending version {primary!r})",
                )
            )
        else:
            checks.append(_version_check(check_id, filename, primary, info, missing_level=missing_level))

    pkg_versions = package_versions(root)
    if pkg_versions:
        selected = pkg_versions if require_calver else pkg_versions[:1]
        mismatches = [(path, value) for path, value in selected if value != primary]
        detail = ", ".join(f"{path} __version__={value!r}" for path, value in mismatches or selected)
        checks.append(
            make_check(
                "versioning.package",
                "versioning",
                REQUIRED,
                not mismatches,
                f"{detail} vs primary {primary!r}",
                "Align the package __version__ with the primary version.",
            )
        )
    else:
        checks.append(skipped("versioning.package", "versioning", RECOMMENDED, "no src package __version__ found"))

    if changelog_path.is_file():
        versions = changelog_versions(root)
        newest = versions[0] if versions else None
        checks.append(
            make_check(
                "versioning.changelog",
                "versioning",
                REQUIRED,
                newest == primary,
                f"newest CHANGELOG version {newest!r} vs primary {primary!r}",
                "Add or update the newest versioned CHANGELOG heading to match the package version.",
            )
        )
        has_unreleased = "## [Unreleased]" in changelog_text or "## Unreleased" in changelog_text
        checks.append(
            make_check(
                "versioning.changelog.unreleased",
                "versioning",
                RECOMMENDED,
                has_unreleased,
                "CHANGELOG keeps an Unreleased section" if has_unreleased else "CHANGELOG has no Unreleased section",
                "Add an Unreleased section to CHANGELOG.md (Keep a Changelog).",
            )
        )
    elif visibility == "public":
        checks.append(
            make_check(
                "versioning.changelog",
                "versioning",
                REQUIRED,
                False,
                "CHANGELOG.md is missing",
                "Add CHANGELOG.md with Keep a Changelog headings matching the package version.",
            )
        )
    return checks


__all__ = ["manuscript_checks", "versioning_checks"]
