"""Preserve complete whole-PDF diagnostic DATA without granting native authority.

The producer calls this after actual observations. The current reader calls it
only after genuine original admission and fresh complete Source replay. Every
residual occurrence and full structured unsupported row is retained in order.
"""

from __future__ import annotations

import json
from typing import Any


def hydration_residuals(hydration: dict[str, Any]) -> list[str]:
    """Keep dynamic gaps here. The separate lineage and native axes check the general obligations."""
    from infrastructure.reporting.native_hydration_reconstruction import REMAINING as HYDRATION_LIMITS

    return [reason for reason in hydration["unresolved_edges"] if reason not in HYDRATION_LIMITS]


def pdf_writer_suite(scope: str, artifact_id: str) -> str | None:
    """Only exact PDF roles from the Source contract have dedicated suites."""
    if artifact_id.startswith("section:") and artifact_id.endswith(":slides") and artifact_id[8:-7]:
        return "manuscript_slides"
    if scope == "templates/template_pitch_deck" and artifact_id in {
        "pitch:short:pdf",
        "pitch:medium:pdf",
        "pitch:long:pdf",
    }:
        return "configured_pitch"
    if (scope, artifact_id) in {
        ("templates/template_storybook", "storybook:print:pdf"),
        ("templates/template_newspaper", "newspaper:edition:pdf"),
    }:
        return "configured_print"
    return None


def writer_controls(scope: str, identity: dict[str, str]) -> dict[str, Any]:
    """Bind the distinct writer suite, never a fictitious manuscript child."""
    suite = pdf_writer_suite(scope, identity["id"])
    return {
        **identity,
        "role": suite or "unsupported-writer",
        "requirements": {"suite": suite} if suite else None,
        "baseline_artifact": None,
        "children": [],
        "unsupported": []
        if suite
        else [identity["id"] + ": complete original/current Source-writer reference is unimplemented"],
    }


def pdf_status(rows: list[dict[str, Any]], residuals: list[str]) -> str:
    """Report only this component's observations, leaving qualification to the axes."""
    if not rows:
        raise ValueError("whole PDF status requires a nonempty artifact roster")
    if any(row.get("findings") for row in rows):
        return "fail"
    if residuals or any(row.get("unsupported") or row.get("blockers") for row in rows):
        return "blocked"
    return "pass"


def manuscript_control_residuals(
    predicates: dict[str, Any], control_row: dict[str, Any], *, current: bool
) -> tuple[str, ...]:
    """Join the cohort's selection to the actual parent and replayed child results."""
    from infrastructure.core.pipeline.fingerprints import canonical_digest

    requirements = predicates.get("control_requirements")
    children = control_row.get("children")
    if not isinstance(requirements, dict) or not isinstance(children, list) or not children:
        return ("PDF actual complete Source control execution is unavailable",)
    witness = predicates["witness"]
    plan = predicates["source_plan"]
    batches = requirements["batches"]
    if (
        control_row.get("role") != "whole-manuscript-source-controls"
        or not control_row.get("baseline_artifact")
        or control_row.get("requirements") != requirements
        or requirements["source_plan_digest"] != canonical_digest(plan)
        or requirements["pdf_sha256"] != witness["pdf_sha256"]
        or requirements["ordered_pages"] != [row["page"] for row in witness["literal"]["pages"]]
        or requirements["content_digest"]
        != canonical_digest({k: v for k, v in requirements.items() if k != "content_digest"})
        or not batches
        or batches[0]["members"] != ["baseline"]
        or len(batches) != len(children)
    ):
        raise ValueError("whole PDF actual controls changed complete Source or native membership")
    missing = [row for row in requirements["controls"] if row["unsupported"] is not None]
    supported = [row["identity"] for row in requirements["controls"] if row["unsupported"] is None]
    if (
        len(supported) < 2
        or control_row["unsupported"] != missing
        or sorted(supported) != sorted(name for batch in batches for name in batch["members"])
    ):
        raise ValueError("whole PDF batch membership omits required Source occurrences")
    for batch, child in zip(batches, children, strict=True):
        if (
            child["name"] != batch["identity"]
            or type(child["original_exit_code"]) is not int
            or child["original_exit_code"] != int(batch["intended_diagnostic"] is not None)
        ):
            raise ValueError("whole PDF batch changed its genuine signed OS outcome")
        if current:
            if (
                child["selected_control"] != batch
                or [row["identity"] for row in child["outcomes"]] != batch["members"]
                or any(row["observed_diagnostic"] != batch["intended_diagnostic"] for row in child["outcomes"])
            ):
                raise ValueError("whole PDF replay omitted a selected native effect or diagnostic")
        elif any(
            not child.get(key) for key in ("artifact", "process_artifact", "specification_artifact", "closure_artifact")
        ):
            raise ValueError("whole PDF batch lacks the original authenticated worker and process")
    return tuple(row["identity"] + ": " + row["unsupported"] for row in missing)


def projection_digest(predicates: dict[str, Any], reference: dict[str, Any]) -> str:
    """Compare all observed fields across independent Original and Current renders.

    The two actual reference containers and citation process ledgers can have
    different byte digests. Check each digest against its own authenticated
    binding first. Retain all native geometry, pixels, tokens and diagnostics.
    """
    from infrastructure.core.pipeline.fingerprints import canonical_digest

    witness = dict(predicates["witness"])
    refs = reference["references"]
    semantic = reference["semantic_references"]

    def bind(key: str, field: str, digest: str) -> None:
        row = dict(witness[key])
        if row.pop(field) != digest:
            raise ValueError("whole PDF predicates substituted independently authenticated reference bytes")
        witness[key] = row

    bind("source_reference_literal", "pdf_sha256", refs["uninstrumented"]["pdf"]["sha256"])
    bind("whole_page_parity", "reference_sha256", refs["uninstrumented"]["pdf"]["sha256"])
    if witness["citations"] is not None:
        bind("citations", "reference_digest", canonical_digest(semantic["citations"]))
    if witness["equations"] is not None:
        bind("equations", "instrumented_pdf_sha256", refs["instrumented"]["math_trace_pdf"]["sha256"])
        bind("equations", "interpreted_pdf_sha256", semantic["mathematics"]["reference"]["pdf"]["sha256"])
    return canonical_digest({**predicates, "witness": witness})


def check_pdf_source_join(
    scientific: dict[str, Any], preliminary: dict[str, Any], predicates: dict[str, Any]
) -> tuple[str, ...]:
    """A complete citation-aware observation must bind the same preliminary Source and candidate."""
    from infrastructure.core.pipeline.fingerprints import canonical_digest

    if not predicates or not preliminary or not scientific.get("semantic_plan"):
        return ("PDF actual Source-to-complete-semantic witness join is unavailable",)
    source_plan, full = scientific["semantic_plan"], predicates["source_plan"]
    witness = predicates["witness"]
    if preliminary.get("findings"):
        raise ValueError("whole PDF preliminary Source observation has native findings")
    if not preliminary.get("pdf_sha256") or scientific.get("assets") is None:
        return tuple(preliminary.get("blockers", [])) or ("PDF preliminary native bindings are missing",)
    if (
        preliminary.get("source_plan_digest") != canonical_digest(source_plan)
        or any(
            canonical_digest(source_plan[key]) != canonical_digest(full[key])
            for key in ("artifact_id", "source_ast_sha256", "sources")
        )
        or any(preliminary.get(key) != witness.get(key) for key in ("pdf_sha256", "raster_sha256"))
        or scientific["assets"] != predicates["assets"]
    ):
        raise ValueError("whole PDF semantic evidence substituted another Source, candidate or asset")
    return ()


def _reason(value: object) -> str:
    if isinstance(value, str) and value:
        return value
    if isinstance(value, dict) and value:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    raise ValueError("whole PDF diagnostics require complete nonempty original reasons")


def whole_pdf_diagnostics(
    observation: dict[str, Any], *, control_suite: bool
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Project every validated residual/finding; these DATA never create an owner."""
    label = "Whole PDF controls" if control_suite else "Whole PDF cohort"
    remaining, rows = observation.get("remaining"), observation.get("artifacts")
    if not isinstance(remaining, list) or not isinstance(rows, list) or not rows:
        raise ValueError("whole PDF diagnostics lack their complete residual/artifact roster")
    blockers: list[dict[str, str]] = []
    findings: list[dict[str, str]] = []
    for reason in remaining:
        if not isinstance(reason, str) or not reason:
            raise ValueError("whole PDF residual is missing its complete Source reason")
        blockers.append({"tool": label, "reason": reason})
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"] or row["id"] in seen:
            raise ValueError("whole PDF diagnostic artifact identities are absent or duplicate")
        seen.add(row["id"])
        tool = label + " " + row["id"]
        reasons = row.get("unsupported" if control_suite else "blockers")
        if not isinstance(reasons, list):
            raise ValueError("whole PDF diagnostic artifact omits its original residual list")
        for reason in reasons:
            if (
                control_suite
                and isinstance(reason, dict)
                and (not isinstance(reason.get("unsupported"), str) or not reason["unsupported"])
            ):
                raise ValueError("whole PDF unsupported control lost its complete Source reason")
            blockers.append({"tool": tool, "reason": _reason(reason)})
        if not control_suite:
            actual_findings = row.get("findings")
            if not isinstance(actual_findings, list):
                raise ValueError("whole PDF cohort omitted its actual native findings")
            for finding in actual_findings:
                diagnostic = {"tool": tool, "reason": _reason(finding)}
                blockers.append(diagnostic)
                findings.append(diagnostic)
    if observation.get("status") != pdf_status(rows, remaining):
        raise ValueError("whole PDF component status conceals actual native findings or residuals")
    if not blockers:
        for row in rows:
            suite = pdf_writer_suite(observation["scope"], row["id"])
            if suite is not None and row["role"] == suite:
                continue  # The domain suite is mandatory in the final axis join.
            if row["id"] != "manuscript:pdf" or not (
                row.get("children") and row.get("requirements") and row.get("baseline_artifact")
                if control_suite
                else row.get("whole_reference") and row.get("source_predicates") and row.get("every_page_parity")
            ):
                raise ValueError("whole PDF observation omitted its required complete native evidence")
    return blockers, findings
