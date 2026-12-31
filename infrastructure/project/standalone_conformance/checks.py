"""Repository-wide conformance audit for standalone docxology repositories."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from infrastructure.project.standalone_conformance.checks_content import (
    _api_checks,
    _docs_checks,
    _file_checks,
    _layout_checks,
)
from infrastructure.project.standalone_conformance.checks_manuscript import manuscript_checks, versioning_checks
from infrastructure.project.standalone_conformance.checks_repository import repository_checks
from infrastructure.project.standalone_conformance.checks_runtime import (
    _ci_checks,
    _hygiene_checks,
    _links_checks,
    _test_suite,
    _tests_checks,
)
from infrastructure.project.standalone_conformance.metadata import manuscript_config, profile_markdown_files
from infrastructure.project.standalone_conformance.models import (
    FLEET_SCHEMA,
    REQUIRED,
    SKIP,
    Check,
    ExemptionRecord,
    make_check,
    report_dict,
)
from infrastructure.project.standalone_conformance.profile import (
    ExemptionRule,
    exemption_matches,
    load_profile,
    parse_exemptions,
)
from infrastructure.project.standalone_conformance.remote import RepositoryIdentity, is_git_checkout


def parse_as_of(value: str | None) -> date:
    """Parse ``YYYY-MM-DD`` or default to today."""
    if value is None or not value.strip():
        return date.today()
    return date.fromisoformat(value.strip())


def _apply_exemptions(
    checks: list[Check],
    rules: list[ExemptionRule],
    errors: list[str],
    as_of: date,
) -> tuple[list[Check], list[ExemptionRecord]]:
    records: list[ExemptionRecord] = []
    invalid_details = list(errors)
    for rule in rules:
        if not rule.valid:
            records.append(ExemptionRecord(rule.check_id, rule.reason, rule.raw_expires, "invalid", rule.error))
            invalid_details.append(f"{rule.check_id or 'exemption'}: {rule.error}")
            continue
        if rule.expires is not None and rule.expires < as_of:
            detail = f"expired on {rule.expires.isoformat()}"
            records.append(ExemptionRecord(rule.check_id, rule.reason, rule.raw_expires, "expired", detail))
            invalid_details.append(f"{rule.check_id}: {detail}")
            continue
        applied = False
        matched = False
        for index, item in enumerate(checks):
            if not exemption_matches(item.id, rule):
                continue
            matched = True
            if item.status in {"fail", "warn"}:
                checks[index] = Check(
                    id=item.id,
                    section=item.section,
                    level=item.level,
                    status=SKIP,
                    detail=f"exempted ({rule.reason}); was: {item.detail}",
                )
                applied = True
        status = "applied" if applied else ("active" if matched else "unused")
        detail = (
            f"applied to failing check matching {rule.check_id}"
            if applied
            else (f"matched passing check(s) for {rule.check_id}" if matched else f"no check matched {rule.check_id}")
        )
        records.append(ExemptionRecord(rule.check_id, rule.reason, rule.raw_expires, status, detail))
    ok = not invalid_details
    checks.append(
        make_check(
            "exemptions.valid",
            "hygiene",
            REQUIRED,
            ok,
            "no invalid or expired exemptions" if ok else "; ".join(invalid_details[:6]),
            "Fix or remove invalid/expired entries in compliance_profile.yaml exemptions.",
        )
    )
    return checks, records


def audit_repo(
    root: Path | str,
    *,
    visibility: str | None = None,
    profile_path: Path | str | None = None,
    as_of: date | None = None,
    check_gh: bool = False,
    require_calver: bool = False,
    respect_mirror_publications: bool = False,
) -> dict[str, Any]:
    """Audit one repository and return the machine-readable report."""
    original = Path(root)
    display_name = original.name if original.name not in {"", ".", ".."} else original.resolve().name
    resolved = original.resolve()
    audit_date = as_of or date.today()
    profile = load_profile(resolved, visibility=visibility, profile_path=profile_path)
    effective_visibility = str(profile.get("visibility", "public"))
    load_error = profile.get("_load_error")
    checks: list[Check] = [
        make_check(
            "profile.valid",
            "profile",
            REQUIRED,
            not load_error,
            load_error or f"profile loaded from {profile.get('_source', 'built-in')}",
            "Fix compliance_profile.yaml so it is a valid YAML mapping.",
        )
    ]
    if effective_visibility not in {"public", "private"}:
        checks.append(
            make_check(
                "profile.visibility",
                "profile",
                REQUIRED,
                False,
                f"invalid visibility {effective_visibility!r}",
                "Set visibility to public or private.",
            )
        )
    test_suite = _test_suite(resolved, profile)
    _file_checks(resolved, profile, checks)
    _layout_checks(resolved, profile, checks, test_suite)
    _docs_checks(resolved, profile, checks, effective_visibility)
    _api_checks(resolved, profile, checks)
    config_info = manuscript_config(resolved, profile)
    checks.extend(manuscript_checks(resolved, profile, config_info))
    _tests_checks(resolved, profile, checks, test_suite)
    _ci_checks(resolved, profile, checks, check_gh=check_gh)
    identity = RepositoryIdentity(resolved)
    checks.extend(
        versioning_checks(
            resolved,
            profile,
            config_info,
            require_calver=require_calver,
            respect_mirror_publications=respect_mirror_publications,
            identity=identity,
        )
    )
    markdown = profile_markdown_files(resolved, profile)
    _links_checks(resolved, profile, checks, markdown=markdown)
    _hygiene_checks(resolved, profile, checks, markdown=markdown)
    repository_checks(resolved, profile, config_info, checks, markdown=markdown, identity=identity)
    rules, exemption_errors = parse_exemptions(profile)
    checks, records = _apply_exemptions(checks, rules, exemption_errors, audit_date)
    return report_dict(
        repo=display_name,
        root=str(resolved),
        visibility=effective_visibility,
        as_of=audit_date.isoformat(),
        checks=checks,
        exemptions=records,
        profile_source=str(profile.get("_source", "built-in")),
    )


def _looks_like_repo(path: Path) -> bool:
    if (path / ".git").exists():
        return True
    manifests = ("pyproject.toml", "package.json", "setup.py", "setup.cfg", "Cargo.toml")
    return (path / "README.md").is_file() and any((path / name).is_file() for name in manifests)


def audit_fleet(
    base: Path | str,
    *,
    visibility: str | None = None,
    as_of: date | None = None,
    check_gh: bool = False,
    require_calver: bool = False,
    respect_mirror_publications: bool = False,
) -> dict[str, Any]:
    """Audit every standalone repository directly under *base*."""
    base_path = Path(base).resolve()
    audit_date = as_of or date.today()
    reports: list[dict[str, Any]] = []
    if base_path.is_dir():
        for child in sorted(base_path.iterdir()):
            if not child.is_dir() or child.is_symlink():
                continue
            if child.name.startswith(".") and not (child.name == ".github" and is_git_checkout(child)):
                continue
            if _looks_like_repo(child):
                reports.append(
                    audit_repo(
                        child,
                        visibility=visibility,
                        as_of=audit_date,
                        check_gh=check_gh,
                        require_calver=require_calver,
                        respect_mirror_publications=respect_mirror_publications,
                    )
                )
    passed = sum(1 for report in reports if report["ok"])
    failed = len(reports) - passed
    strict_passed = sum(1 for report in reports if report["strict_ok"])
    required_failures = sum(int(report["score"]["required_failed"]) for report in reports)
    warnings = sum(int(report["score"]["recommended_warnings"]) for report in reports)
    ok = bool(reports) and failed == 0
    strict_ok = bool(reports) and strict_passed == len(reports)
    payload: dict[str, Any] = {
        "schema": FLEET_SCHEMA,
        "base": str(base_path),
        "visibility": visibility or "profile-or-public",
        "as_of": audit_date.isoformat(),
        "repo_count": len(reports),
        "ok": ok,
        "strict_ok": strict_ok,
        "passed": passed,
        "failed": failed,
        "strict_passed": strict_passed,
        "required_failures": required_failures,
        "recommended_warnings": warnings,
        "reports": reports,
    }
    if not base_path.is_dir():
        payload["error"] = f"fleet base is not a directory: {base_path}"
    elif not reports:
        payload["error"] = "no repositories discovered directly under fleet base"
    return payload


__all__ = ["audit_fleet", "audit_repo", "parse_as_of"]
