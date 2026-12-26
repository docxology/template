"""Typed report models and helpers for standalone repository conformance audits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SCHEMA = "docxology-standalone-conformance/v1"
FLEET_SCHEMA = "docxology-standalone-conformance-fleet/v1"
STANDARD_NAME = "docxology-standalone-conformance-standard"
STANDARD_VERSION = "1.0.0"

REQUIRED = "required"
RECOMMENDED = "recommended"
LEVELS: tuple[str, ...] = (REQUIRED, RECOMMENDED)

PASS = "pass"
FAIL = "fail"
WARN = "warn"
SKIP = "skip"
STATUSES: tuple[str, ...] = (PASS, FAIL, WARN, SKIP)


@dataclass(frozen=True)
class Check:
    """One deterministic conformance check result."""

    id: str
    section: str
    level: str
    status: str
    detail: str
    remediation: str = ""

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-safe check record."""
        payload = {
            "id": self.id,
            "section": self.section,
            "level": self.level,
            "status": self.status,
            "detail": self.detail,
        }
        if self.remediation:
            payload["remediation"] = self.remediation
        return payload


@dataclass(frozen=True)
class ExemptionRecord:
    """One declared profile exemption and its parsed validity."""

    check_id: str
    reason: str
    expires: str
    status: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-safe exemption record."""
        return {
            "id": self.check_id,
            "reason": self.reason,
            "expires": self.expires,
            "status": self.status,
            "detail": self.detail,
        }


def outcome_status(ok: bool, level: str) -> str:
    """Return ``pass`` when *ok*, otherwise fail for required and warn for recommended."""
    if ok:
        return PASS
    return FAIL if level == REQUIRED else WARN


def make_check(
    check_id: str,
    section: str,
    level: str,
    ok: bool,
    detail: str,
    remediation: str = "",
) -> Check:
    """Build a check with the standard pass/fail/warn status mapping."""
    return Check(
        id=check_id,
        section=section,
        level=level,
        status=outcome_status(ok, level),
        detail=detail,
        remediation="" if ok else remediation,
    )


def skipped(check_id: str, section: str, level: str, detail: str) -> Check:
    """Build a skipped check (exemption, private-only rule, or offline remote check)."""
    return Check(id=check_id, section=section, level=level, status=SKIP, detail=detail)


def counts_by_status(checks: list[Check]) -> dict[str, dict[str, int]]:
    """Count statuses per section in deterministic check order."""
    sections: dict[str, dict[str, int]] = {}
    for item in checks:
        bucket = sections.setdefault(item.section, {PASS: 0, FAIL: 0, WARN: 0, SKIP: 0})
        bucket[item.status] += 1
    return sections


def score(checks: list[Check]) -> dict[str, int]:
    """Compute required/recommended totals, passes, failures, warnings, and skips."""
    required = [item for item in checks if item.level == REQUIRED]
    recommended = [item for item in checks if item.level == RECOMMENDED]
    required_failed = sum(1 for item in required if item.status == FAIL)
    recommended_warnings = sum(1 for item in recommended if item.status == WARN)
    return {
        "required_total": len(required),
        "required_passed": sum(1 for item in required if item.status == PASS),
        "required_failed": required_failed,
        "required_skipped": sum(1 for item in required if item.status == SKIP),
        "recommended_total": len(recommended),
        "recommended_passed": sum(1 for item in recommended if item.status == PASS),
        "recommended_warnings": recommended_warnings,
        "recommended_skipped": sum(1 for item in recommended if item.status == SKIP),
    }


def report_dict(
    *,
    repo: str,
    root: str,
    visibility: str,
    as_of: str,
    checks: list[Check],
    exemptions: list[ExemptionRecord],
    profile_source: str,
) -> dict[str, Any]:
    """Assemble the stable single-repository JSON report."""
    computed = score(checks)
    return {
        "schema": SCHEMA,
        "standard": STANDARD_NAME,
        "standard_version": STANDARD_VERSION,
        "repo": repo,
        "root": root,
        "visibility": visibility,
        "as_of": as_of,
        "profile_source": profile_source,
        "ok": computed["required_failed"] == 0,
        "strict_ok": computed["required_failed"] == 0 and computed["recommended_warnings"] == 0,
        "score": computed,
        "sections": counts_by_status(checks),
        "exemptions": [record.to_dict() for record in exemptions],
        "checks": [item.to_dict() for item in checks],
    }


__all__ = [
    "FAIL",
    "FLEET_SCHEMA",
    "LEVELS",
    "PASS",
    "RECOMMENDED",
    "REQUIRED",
    "SCHEMA",
    "SKIP",
    "STANDARD_NAME",
    "STANDARD_VERSION",
    "STATUSES",
    "WARN",
    "Check",
    "ExemptionRecord",
    "counts_by_status",
    "make_check",
    "outcome_status",
    "report_dict",
    "score",
    "skipped",
]
