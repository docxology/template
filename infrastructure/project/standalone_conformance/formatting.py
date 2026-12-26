"""Human-readable formatting and deterministic JSON serialization for audits."""

from __future__ import annotations

import json
from typing import Any


def json_dump(payload: object) -> str:
    """Serialize a report or fleet aggregate deterministically."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def format_report(report: dict[str, Any]) -> str:
    """Render a single-repository report as concise Markdown."""
    score = report["score"]
    verdict = "PASS" if report["ok"] else "FAIL"
    strict = "PASS" if report["strict_ok"] else "FAIL"
    lines = [
        f"## docxology standalone repository conformance — `{report['repo']}`",
        "",
        f"Visibility **{report['visibility']}** · Standard **{report['standard']} {report['standard_version']}**",
        f"Required: **{verdict}** ({score['required_passed']}/{score['required_total']} passed, "
        f"{score['required_failed']} failed, {score['required_skipped']} skipped)",
        f"Recommended/strict: **{strict}** ({score['recommended_passed']}/{score['recommended_total']} passed, "
        f"{score['recommended_warnings']} warnings, {score['recommended_skipped']} skipped)",
        "",
    ]
    failures = [item for item in report["checks"] if item["status"] == "fail"]
    warnings = [item for item in report["checks"] if item["status"] == "warn"]
    for title, rows in (("Failures (required)", failures), ("Warnings (recommended)", warnings)):
        if not rows:
            continue
        lines.append(f"### {title}")
        for item in rows:
            line = f"- `{item['id']}` — {item['detail']}"
            if item.get("remediation"):
                line += f" _Fix:_ {item['remediation']}"
            lines.append(line)
        lines.append("")
    skipped = [item for item in report["checks"] if item["status"] == "skip"]
    if skipped:
        lines.append(f"Skipped checks: {len(skipped)}")
        for item in skipped:
            lines.append(f"- `{item['id']}` — {item['detail']}")
        lines.append("")
    exemptions = report.get("exemptions", [])
    if exemptions:
        lines.append("### Exemptions")
        for record in exemptions:
            lines.append(f"- `{record['id']}` [{record['status']}] — {record['detail']} ({record['reason']})")
        lines.append("")
    lines.append(
        "All required checks passed." if report["ok"] else "Resolve required failures before release or audit."
    )
    return "\n".join(lines)


def format_fleet_report(fleet: dict[str, Any]) -> str:
    """Render a fleet aggregate as concise Markdown."""
    lines = [
        "## docxology standalone repository conformance — fleet",
        "",
        f"Base: `{fleet['base']}`",
        f"Repositories: **{fleet['repo_count']}** ({fleet['passed']} passing, {fleet['failed']} failing; "
        f"{fleet['required_failures']} required failure(s), {fleet['recommended_warnings']} warning(s))",
        f"Strict: **{'PASS' if fleet['strict_ok'] else 'FAIL'}** "
        f"({fleet['strict_passed']}/{fleet['repo_count']} strict-clean)",
        "",
    ]
    if fleet.get("error"):
        lines.extend([f"Error: {fleet['error']}", ""])
    failing = [report for report in fleet.get("reports", []) if not report["ok"]]
    if failing:
        lines.append("### Failing repositories")
        for report in failing:
            failed_ids = [item["id"] for item in report["checks"] if item["status"] == "fail"]
            preview = ", ".join(failed_ids[:8]) + ("…" if len(failed_ids) > 8 else "")
            lines.append(
                f"- `{report['repo']}` ({report['visibility']}): {len(failed_ids)} required failure(s): {preview}"
            )
        lines.append("")
    warning_only = [report for report in fleet.get("reports", []) if report["ok"] and not report["strict_ok"]]
    if warning_only:
        lines.append("### Passing with recommendations")
        for report in warning_only:
            warn_ids = [item["id"] for item in report["checks"] if item["status"] == "warn"]
            preview = ", ".join(warn_ids[:8]) + ("…" if len(warn_ids) > 8 else "")
            lines.append(f"- `{report['repo']}`: {len(warn_ids)} warning(s): {preview}")
        lines.append("")
    lines.append("Fleet passes required checks." if fleet["ok"] else "Fleet has failing repositories or no discovery.")
    return "\n".join(lines)


__all__ = ["format_fleet_report", "format_report", "format_stub_result", "json_dump"]


def format_stub_result(result: dict[str, list[str]]) -> str:
    """Render the created/skipped/suggested stub summary."""
    lines = ["## Stub generation (non-destructive)", ""]
    lines.append("Created: " + (", ".join(result["created"]) if result["created"] else "none"))
    lines.append(
        "Skipped existing: " + (", ".join(result["skipped_existing"]) if result["skipped_existing"] else "none")
    )
    if result["suggestions"]:
        lines.extend(["", "Suggestions:"] + [f"- {item}" for item in result["suggestions"]])
    return "\n".join(lines)
