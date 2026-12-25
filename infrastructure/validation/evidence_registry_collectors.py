"""Artifact collectors for :mod:`infrastructure.validation.evidence_registry`."""

from __future__ import annotations

import csv
import json
import re
import tomllib
from pathlib import Path
from typing import Any, Iterable

import yaml

from infrastructure.core.determinism import is_deterministic_requested
from infrastructure.core.project_paths import resolve_source_manuscript_dir
from infrastructure.core.pipeline.artifacts import (
    STABLE_OUTPUT_INVENTORY_MODE,
    OutputInventoryMode,
    collect_stable_output_inventory,
)
from infrastructure.rendering._bibliography import resolve_bibliography
from infrastructure.validation.content.formalism_labels import formalism_targets
from infrastructure.validation.evidence_registry import (
    ClaimOccurrence,
    EvidenceFact,
    VerifiedEvidenceRegistry,
    _canonical_number_token,
    _csv_source_field,
    _evidence_checked_at,
    _is_numeric_cell,
    _normalize_occurrence_path,
    _number_to_string,
)
from infrastructure.validation.rendered_snapshot import declared_generated_manuscript_inputs

_BIBTEX_KEY_RE = re.compile(r"@[A-Za-z]+\s*\{\s*([^,\s]+)")
_FIGURE_LABEL_RE = re.compile(r"#(fig:[A-Za-z0-9_:-]+)")
_TABLE_LABEL_RE = re.compile(r"#(tbl:[A-Za-z0-9_:-]+)")
_SECTION_LABEL_RE = re.compile(r"#(sec:[A-Za-z0-9_:-]+)")
_EQUATION_LABEL_RE = re.compile(r"#(eq:[A-Za-z0-9_:-]+)")
_LISTING_LABEL_RE = re.compile(r"#(lst:[A-Za-z0-9_:-]+)")
_LATEX_EQUATION_LABEL_RE = re.compile(r"\\label\{(eq:[A-Za-z0-9_:-]+)\}")
_VERSION_NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)+(?![\w.])")
_SHA256_HEX_RE = re.compile(r"[0-9a-f]{64}")
_CONTROL_REPORT_NAMES = frozenset(
    {
        "artifact_manifest.json",
        "evidence_registry.json",
        "evidence_registry_full.json",
        "figure_registry.json",
        "validation_report.json",
        "validation_report.md",
    }
)
# Raw matrices, token arrays, and corpus-like JSON lists are data artifacts, not
# manuscript-facing scalar evidence. Walking every numeric leaf in those
# structures multiplies each value into rounded variants and can turn a fast
# publication audit into an unbounded scan. Projects should expose scalar
# summaries, CSV tables, or explicit claim ledgers for values used in prose.
_MAX_EVIDENCE_JSON_LIST_ITEMS = 256


def register_all_project_facts(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    *,
    output_inventory_mode: OutputInventoryMode = STABLE_OUTPUT_INVENTORY_MODE,
) -> None:
    """Register facts from all known project-local artifact surfaces."""
    project_root = project_root.resolve()
    output_inventory = collect_stable_output_inventory(
        project_root / "output",
        inventory_mode=output_inventory_mode,
    )
    if output_inventory.issues:
        raise ValueError("unstable evidence output inventory: " + "; ".join(output_inventory.issues))
    generated_inputs = declared_generated_manuscript_inputs(project_root)
    if generated_inputs is None:
        manuscript_dir = resolve_source_manuscript_dir(project_root)
        label_files = _iter_existing(manuscript_dir, "*.md")
        bibliography_files = _iter_existing(manuscript_dir, "*.bib")
    else:
        # An owned generated roster replaces the authored roster for rendering,
        # but does not turn arbitrary output Markdown into evidence. Retain the
        # caller's stable-output admission policy for every generated fact.
        admitted_outputs = set(output_inventory.files)
        label_files = (
            path for path in generated_inputs if path in admitted_outputs and path.suffix.lower() in {".md", ".rmd"}
        )
        generated_root = project_root / "output" / "manuscript"
        bibliography_files = (path for path in resolve_bibliography(generated_root) if path in admitted_outputs)
    _register_config_numbers(project_root, registry)
    _register_json_numbers(project_root, registry, output_files=output_inventory.files)
    _register_tabular_numbers(project_root, registry, output_files=output_inventory.files)
    _register_claim_ledgers(project_root, registry, output_files=output_inventory.files)
    _register_bibtex_citations(project_root, registry, bibliography_files)
    _register_markdown_labels(project_root, registry, label_files)
    _register_output_artifacts(project_root, registry, output_files=output_inventory.files)


def _register_config_numbers(project_root: Path, registry: VerifiedEvidenceRegistry) -> None:
    """Register numeric facts from manuscript-facing project configuration."""
    manuscript_dir = resolve_source_manuscript_dir(project_root)
    config_paths = {
        project_root / "figures.yaml",
        project_root / "tracks.yaml",
        manuscript_dir / "config.yaml",
        manuscript_dir / "sheaf" / "tracks.yaml",
        manuscript_dir / "sheaf" / "manifest.yaml",
        manuscript_dir / "sheaf" / "coverage.yaml",
    }
    for root in (project_root / "content", project_root / "data"):
        for pattern in ("*.yaml", "*.yml"):
            config_paths.update(_iter_existing(root, pattern))
    for yaml_path in sorted(config_paths):
        _register_numbers_from_yaml(yaml_path, project_root, registry)
    for toml_path in (project_root / "pyproject.toml", manuscript_dir / "config.toml"):
        _register_numbers_from_toml(toml_path, project_root, registry)


def _register_numbers_from_yaml(
    yaml_path: Path,
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
) -> None:
    if not yaml_path.exists():
        return
    try:
        payload = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return
    if _is_claim_ledger_path(yaml_path):
        claims = payload.get("claims", payload) if isinstance(payload, dict) else payload
        if isinstance(claims, list):
            claims[:] = [None if isinstance(row, dict) and "manuscript_occurrences" in row else row for row in claims]
    relative = _relative_to_project(yaml_path, project_root)
    for value_path, value in _walk_json(payload):
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            registry.add(
                EvidenceFact(
                    kind="number",
                    value=_number_to_string(value),
                    source=f"{relative}:{value_path}",
                    source_path=str(relative),
                    source_field=value_path,
                    source_tier="configuration",
                )
            )


def _register_numbers_from_toml(
    toml_path: Path,
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
) -> None:
    """Register numeric policy values and the declared Python version."""
    if not toml_path.exists():
        return
    try:
        payload = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return
    relative = _relative_to_project(toml_path, project_root)
    for value_path, value in _walk_json(payload):
        values: list[str] = []
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            values.append(_number_to_string(value))
        elif value_path == "$.project.requires-python" and isinstance(value, str):
            values.extend(_VERSION_NUMBER_RE.findall(value))
        for numeric_value in values:
            registry.add(
                EvidenceFact(
                    kind="number",
                    value=numeric_value,
                    source=f"{relative}:{value_path}",
                    source_path=str(relative),
                    source_field=value_path,
                    source_tier="configuration",
                )
            )


def _register_json_numbers(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    *,
    output_files: Iterable[Path],
) -> None:
    for json_path in _iter_existing(project_root / "data", "*.json"):
        if _is_claim_ledger_path(json_path):
            continue
        _register_numbers_from_json(json_path, project_root, registry)
    output_dir = project_root / "output"
    for json_path in sorted(path for path in output_files if path.suffix == ".json"):
        if _is_claim_ledger_path(json_path) or not _is_output_evidence_json(json_path, output_dir):
            continue
        _register_numbers_from_json(json_path, project_root, registry)


def _is_output_evidence_json(path: Path, output_dir: Path) -> bool:
    """Return whether an output JSON file is a domain artifact, not a control report."""
    try:
        relative = path.relative_to(output_dir)
    except ValueError:
        return False
    # The root prose diagnostic remains an artifact. Its structural counts
    # support numeric claims only when a project explicitly registers them.
    return (
        relative != Path("manuscript_report.json")
        and relative != Path("reports/manuscript_composition.json")
        and ".pipeline" not in relative.parts
        and path.name not in _CONTROL_REPORT_NAMES
    )


def _register_claim_ledgers(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    *,
    output_files: Iterable[Path],
) -> None:
    manuscript_dir = resolve_source_manuscript_dir(project_root)
    for root in (project_root / "data", manuscript_dir):
        for ledger_path in _iter_existing(root, "*claim*ledger*.json"):
            _register_claim_ledger(ledger_path, project_root, registry)
        for ledger_path in _iter_existing(root, "*claim*ledger*.yaml"):
            _register_claim_ledger(ledger_path, project_root, registry)
        for ledger_path in _iter_existing(root, "*claim*ledger*.yml"):
            _register_claim_ledger(ledger_path, project_root, registry)
    for ledger_path in sorted(path for path in output_files if _is_claim_ledger_path(path)):
        if ledger_path.suffix.lower() in {".json", ".yaml", ".yml"}:
            _register_claim_ledger(ledger_path, project_root, registry)


def _parse_claim_occurrences(raw: Any) -> tuple[ClaimOccurrence, ...] | None:
    if not isinstance(raw, list) or not raw:
        return None
    parsed: list[ClaimOccurrence] = []
    for entry in raw:
        if not isinstance(entry, dict):
            return None
        raw_path = entry.get("path")
        raw_hash = entry.get("line_sha256")
        count = entry.get("count", 1)
        if not isinstance(raw_path, str) or not isinstance(raw_hash, str):
            return None
        norm_path = _normalize_occurrence_path(raw_path)
        norm_hash = raw_hash.strip().lower()
        if not norm_path or not _SHA256_HEX_RE.fullmatch(norm_hash):
            return None
        if type(count) is not int or count < 0:
            return None
        parsed.append(ClaimOccurrence(path=norm_path, line_sha256=norm_hash, count=count))
    return tuple(parsed)


def _register_claim_ledger(
    ledger_path: Path,
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
) -> None:
    try:
        if ledger_path.suffix == ".json":
            payload = json.loads(ledger_path.read_text(encoding="utf-8"))
        else:
            payload = yaml.safe_load(ledger_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, yaml.YAMLError):
        return
    claims = payload.get("claims", payload) if isinstance(payload, dict) else payload
    if not isinstance(claims, list):
        return
    relative = _relative_to_project(ledger_path, project_root)
    for row in claims:
        if not isinstance(row, dict):
            continue
        value = row.get("value")
        claim_id = str(row.get("claim_id", "") or row.get("id", "") or "")
        if value is None or not claim_id:
            continue
        raw_occurrences = row.get("manuscript_occurrences")
        if raw_occurrences is None:
            occurrences: tuple[ClaimOccurrence, ...] = ()
        else:
            parsed_occurrences = _parse_claim_occurrences(raw_occurrences)
            if parsed_occurrences is None:
                continue
            occurrences = parsed_occurrences
        kind = str(row.get("kind", "") or ("number" if isinstance(value, int | float) else "citation"))
        freshness = str(row.get("freshness", "active") or "active").lower()
        artifact_path = str(row.get("artifact_path", "") or row.get("source_path", "") or relative)
        registry.add(
            EvidenceFact(
                kind=kind,
                value=_number_to_string(value)
                if isinstance(value, int | float) and not isinstance(value, bool)
                else str(value),
                source=str(row.get("source", "") or f"{relative}:{claim_id}"),
                source_path=artifact_path,
                source_field=claim_id,
                source_tier=str(row.get("source_tier", "") or "claim_ledger"),
                active=freshness not in {"inactive", "retired"},
                stale=freshness in {"stale", "expired", "outdated"},
                occurrences=occurrences,
            )
        )


def _register_numbers_from_json(
    json_path: Path,
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
) -> None:
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    relative = _relative_to_project(json_path, project_root)
    deterministic = is_deterministic_requested()
    checked_at = None
    for value_path, value in _walk_json(payload):
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            if checked_at is None or not deterministic:
                checked_at = _evidence_checked_at()
            registry.add(
                EvidenceFact(
                    kind="number",
                    value=_number_to_string(value),
                    source=f"{relative}:{value_path}",
                    source_path=str(relative),
                    source_field=value_path,
                    source_tier="generated_metric" if relative.parts[:1] == ("output",) else "data_source",
                    checked_at=checked_at,
                )
            )


def _register_tabular_numbers(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    *,
    output_files: Iterable[Path],
) -> None:
    manuscript_dir = resolve_source_manuscript_dir(project_root)
    for root in (
        project_root / "data",
        manuscript_dir / "assets" / "data",
    ):
        for csv_path in _iter_existing(root, "*.csv"):
            _register_numbers_from_csv(csv_path, project_root, registry)
    for csv_path in sorted(path for path in output_files if path.suffix.lower() == ".csv"):
        _register_numbers_from_csv(csv_path, project_root, registry)


def _register_numbers_from_csv(csv_path: Path, project_root: Path, registry: VerifiedEvidenceRegistry) -> None:
    try:
        with csv_path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
    except OSError:
        return
    if not rows:
        return
    header = rows[0]
    data_rows = rows[1:] if any(not _is_numeric_cell(cell) for cell in header) else rows
    relative = _relative_to_project(csv_path, project_root)
    for row_index, row in enumerate(data_rows, start=1):
        for col_index, cell in enumerate(row):
            if not _is_numeric_cell(cell):
                continue
            source_field = _csv_source_field(header, row_index, col_index)
            registry.add(
                EvidenceFact(
                    kind="number",
                    value=_canonical_number_token(cell.strip()),
                    source=f"{relative}:{source_field}",
                    source_path=str(relative),
                    source_field=source_field,
                    source_tier="generated_metric" if relative.parts[:1] == ("output",) else "data_source",
                )
            )


def _is_claim_ledger_path(path: Path) -> bool:
    return "claim" in path.name.lower() and "ledger" in path.name.lower()


def _register_bibtex_citations(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    bibliography_files: Iterable[Path],
) -> None:
    for bib_path in bibliography_files:
        try:
            text = bib_path.read_text(encoding="utf-8")
        except OSError:
            continue
        relative = _relative_to_project(bib_path, project_root)
        for key in _BIBTEX_KEY_RE.findall(text):
            registry.add(
                EvidenceFact(
                    kind="citation",
                    value=key,
                    source=str(relative),
                    source_path=str(relative),
                    source_tier="bibliography",
                )
            )


def _register_markdown_labels(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    manuscript_files: Iterable[Path],
) -> None:
    chapters: dict[Path, str] = {}
    for markdown_path in manuscript_files:
        try:
            # Keep evidence collection diagnostic rather than crash-only when
            # a manuscript tree contains a malformed Markdown fixture. The
            # markdown validator reports the encoding defect separately.
            text = markdown_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        relative = _relative_to_project(markdown_path, project_root)
        if ":::" in text or "formalism_kinds" in text:
            chapters[markdown_path] = text
        for label in _FIGURE_LABEL_RE.findall(text):
            registry.add(EvidenceFact(kind="figure", value=label, source=str(relative), source_path=str(relative)))
        for label in _TABLE_LABEL_RE.findall(text):
            registry.add(EvidenceFact(kind="table", value=label, source=str(relative), source_path=str(relative)))
        for label in _SECTION_LABEL_RE.findall(text):
            registry.add(EvidenceFact(kind="section", value=label, source=str(relative), source_path=str(relative)))
        for label in [*_EQUATION_LABEL_RE.findall(text), *_LATEX_EQUATION_LABEL_RE.findall(text)]:
            registry.add(EvidenceFact(kind="equation", value=label, source=str(relative), source_path=str(relative)))
        for label in _LISTING_LABEL_RE.findall(text):
            registry.add(EvidenceFact(kind="listing", value=label, source=str(relative), source_path=str(relative)))

    for label, path in formalism_targets(chapters).items():
        source = str(_relative_to_project(path, project_root))
        registry.add(EvidenceFact(kind="formalism", value=label, source=source, source_path=source))


def _register_output_artifacts(
    project_root: Path,
    registry: VerifiedEvidenceRegistry,
    *,
    output_files: Iterable[Path],
) -> None:
    for artifact in output_files:
        if artifact.name in _CONTROL_REPORT_NAMES:
            continue
        relative = _relative_to_project(artifact, project_root)
        registry.add(EvidenceFact(kind="artifact", value=str(relative), source="filesystem", source_path=str(relative)))
        if "figures" in relative.parts:
            registry.add(
                EvidenceFact(
                    kind="figure", value=f"fig:{artifact.stem}", source=str(relative), source_path=str(relative)
                )
            )
        if "tables" in relative.parts:
            registry.add(
                EvidenceFact(
                    kind="table", value=f"tbl:{artifact.stem}", source=str(relative), source_path=str(relative)
                )
            )


def _iter_existing(root: Path, pattern: str) -> Iterable[Path]:
    if not root.exists():
        return ()
    # Compact reports sample the first registered facts. Filesystem enumeration
    # varies across runners, so order discovered inputs before registration.
    return sorted(root.rglob(pattern))


def _walk_json(payload: Any, prefix: str = "$") -> Iterable[tuple[str, Any]]:
    if isinstance(payload, dict):
        for key, value in payload.items():
            yield from _walk_json(value, f"{prefix}.{key}")
        return
    if isinstance(payload, list):
        if len(payload) > _MAX_EVIDENCE_JSON_LIST_ITEMS:
            return
        for index, value in enumerate(payload):
            yield from _walk_json(value, f"{prefix}[{index}]")
        return
    yield prefix, payload


def _relative_to_project(path: Path, project_root: Path) -> Path:
    try:
        return path.relative_to(project_root)
    except ValueError:
        return path
