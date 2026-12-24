"""Retain actual boundary data bytes around supervised analysis execution.

These snapshots are observations, never success, semantic truth or a file-read
trace. The Source controller supplies the run/stage and original finite clock.
Only the existing actual stage supervisor may couple them to its worker's
observed PID/OS result. Portable admission separately authenticates that owner.
"""

from __future__ import annotations

import hashlib
import json
import math
import stat
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined
from infrastructure.core.pipeline.artifacts import STABLE_OUTPUT_INVENTORY_MODE, collect_stable_output_inventory
from infrastructure.core.pipeline.artifacts._inventory import iter_bounded_tree_paths
from infrastructure.core.pipeline.fingerprints import canonical_digest

SCHEMA = "template-analysis-boundary-data-v2"
DATA_ROOTS = ("content", "data", "manuscript", "docs/manuscript")
DATA_FILES = ("figures.yaml", "tracks.yaml", "pyproject.toml")
_AUTORESEARCH_FILES = ("autoresearch.yaml", "human_review.yaml", "mnist_task.yaml")
ACTIVE_FIGURE_FILES = (
    "gnn/bernoulli_toy.gnn.md",
    "lean/TemplateActiveInference/BernoulliToy.lean",
    "lean/TemplateActiveInference/EFEDecomposition.lean",
    "lean/TemplateActiveInference/PromotionProof.lean",
    "lean/TemplateActiveInference/SophisticatedInference.lean",
)
# The publication inventory deliberately omits some generated inputs. Retain
# these exact scientific paths locally, without admitting unrelated ignored
# files, validator indexes or anything from the internal .pipeline directory.
_COMMON_OUTPUTS = (
    "output/data/analysis_statistics.json",
    "output/data/manuscript_variables.json",
    "output/data/metrics.json",
    "output/data/si_tmaze_trace.json",
    "output/manuscript_report.json",
)
# Both Literature projects consume their own committed corpus. Capture the
# graph separately from its aggregate JSON metrics for both citation plots.
_LITERATURE_FILES = (
    "output/data/assertion_summary.json",
    "output/data/citation_graph.gml",
    "output/data/citation_network.json",
    "output/data/corpus.jsonl",
    "output/data/descriptive_stats.json",
    "output/data/embedding_analysis.json",
    "output/data/entities.json",
    "output/data/fulltext_assessment.json",
    "output/data/hypothesis_scores.json",
    "output/data/hypothesis_trends.json",
    "output/data/keyphrases.json",
    "output/data/reproducibility_scores.json",
    "output/data/reproducibility_summary.json",
    "output/data/subfield_classification.json",
    "output/data/subfield_timeline.json",
    "output/data/temporal_analysis.json",
    "output/data/tfidf_data.json",
    "output/data/topics.json",
    # ExtractContext.load_json checks the output root before reporting
    # a missing optional knowledge graph or reproducibility assessment.
    "output/assertion_summary.json",
    "output/hypothesis_scores.json",
    "output/reproducibility_scores.json",
    "output/reproducibility_summary.json",
)
_PROJECT_OUTPUTS = {
    "template_active_inference": (
        "output/data/parameter_sweep.csv",
        "output/data/si_tmaze_summary.json",
        "output/data/sheaf_coverage_matrix.json",
        "output/data/track_lane_matrix.json",
        "output/data/artifact_contract_index.json",
        "output/data/theorem_traceability_matrix.json",
        "output/data/proof_dependency_graph.json",
        "output/data/scholarship_source_matrix.json",
        "output/reports/ablation_sensitivity_report.json",
        "output/reports/invariants.json",
        "output/reports/security_posture_audit.json",
    ),
    "template_advanced_literature_review": (
        *_LITERATURE_FILES,
        "output/data/phase_metadata.json",
        "output/data/cross_phase_analysis.json",
    ),
    "template_autopoiesis": ("output/data/coverage_full.json",),
    "template_code_project": ("output/data/optimization_results.csv",),
    "template_literature_meta_analysis": _LITERATURE_FILES,
    "template_search_project": ("output/search/results.json",),
    "template_sia": ("output/runs/run_1/run_summary.json",),
}
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_SNAPSHOT_BYTES = 256 * 1024 * 1024
MAX_FILES = 10000
MAX_DISCOVERY_PATHS = 100000

_CAPTURE_ATTEMPTS = 3
_CAPTURE_RETRY_SECONDS = 0.25


def remaining(deadline: float) -> float:
    """Check the existing supervisor clock; never create a replacement budget."""
    if type(deadline) not in (int, float) or not math.isfinite(deadline):
        raise ValueError("analysis data custody needs the existing finite supervisor deadline")
    available = deadline - time.monotonic()
    if available <= 0:
        raise TimeoutError("analysis data custody exhausted the original supervisor deadline")
    return available


@dataclass(frozen=True)
class AnalysisDataFile:
    """One complete boundary inventory member and retained exact original body."""

    path: str
    sha256: str
    bytes: int
    retained_path: str
    native_identity: tuple[int, int, int, int, int]


def same_analysis_body(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Compare a returned read, completed write or boundary record including file identity."""
    return all(left[key] == right[key] for key in ("path", "sha256", "bytes", "native_identity", "retained_path"))


def data_files(project: Path) -> tuple[str, ...]:
    """Retain project-specific scientific inputs only in their own scopes."""
    if project.parts[-3:] == ("projects", "templates", "template_autoresearch_project"):
        return DATA_FILES + _AUTORESEARCH_FILES
    if project.parts[-3:] == ("projects", "templates", "template_active_inference"):
        return DATA_FILES + ACTIVE_FIGURE_FILES
    return DATA_FILES


def scientific_outputs(project: Path) -> tuple[str, ...]:
    """Select only registered generated inputs for this project scope."""
    if project.parent.parts[-2:] != ("projects", "templates"):
        return _COMMON_OUTPUTS
    return _COMMON_OUTPUTS + _PROJECT_OUTPUTS.get(project.name, ())


def analysis_output_policy(project: Path) -> dict[str, Any]:
    """Bind the packaging inventory and the independent analysis inputs."""
    return {"inventory": STABLE_OUTPUT_INVENTORY_MODE, "scientific_outputs": list(scientific_outputs(project))}


def _selected_files(project: Path, deadline: float) -> tuple[tuple[str, ...], tuple[Path, ...]]:
    """Select declared data, shippable artifacts and the exact scientific outputs."""
    roots = []
    files: set[Path] = set()
    discovered = 0

    def add(path: Path) -> None:
        if path not in files and len(files) >= MAX_FILES:
            raise ValueError("complete analysis boundary exceeds the held file ceiling during discovery")
        files.add(path)

    for name in DATA_ROOTS:
        remaining(deadline)
        root = project / name
        if not root.exists() and not root.is_symlink():
            continue
        if not stat.S_ISDIR(root.lstat().st_mode) or root.is_symlink():
            raise ValueError("analysis data root is a symlink or is not a directory: " + name)
        roots.append(name)
        for path in iter_bounded_tree_paths(root, max_paths=MAX_DISCOVERY_PATHS, original_deadline=deadline):
            remaining(deadline)
            discovered += 1
            if discovered > MAX_DISCOVERY_PATHS:
                raise ValueError("analysis source data discovery exceeds its held path ceiling")
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                raise ValueError("analysis data boundary contains a link or nonregular member")
            if stat.S_ISREG(mode):
                add(path)
    output = collect_stable_output_inventory(
        project / "output", max_snapshot_paths=MAX_DISCOVERY_PATHS, original_deadline=deadline
    )
    if output.issues:
        raise ValueError("analysis boundary stable-output inventory refused: " + "; ".join(output.issues))
    for path in output.files:
        remaining(deadline)
        add(path)
    for name in (*data_files(project), *scientific_outputs(project)):
        remaining(deadline)
        path = project / name
        if path in files:
            continue
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("analysis data declaration is not a regular confined file")
        add(path)
    selected = tuple(sorted(files))
    if len(selected) > MAX_FILES:
        raise ValueError("complete analysis boundary exceeds the held file ceiling")
    if any(
        any(part == ".env" or part.startswith(".env.") for part in path.relative_to(project).parts) for path in selected
    ):
        raise ValueError("analysis boundary cannot retain credential-named data")
    return tuple(roots), selected


_TRANSIENT_CAPTURE_RACES = frozenset(
    {
        "analysis data changed before boundary capture closed",
        "analysis boundary body changed while capturing original bytes",
        "complete analysis boundary membership changed while capturing original bytes",
    }
)


def capture_analysis_data(
    project: Path,
    *,
    run_id: str,
    stage_key: str,
    deadline: float,
) -> dict[str, Any]:
    """Capture the boundary, retrying a body that a producer is still writing.

    A generated-data producer can still be flushing files when the boundary is
    captured, which surfaced as an intermittent refusal rather than a wrong
    capture. Retained blobs are content addressed, so a bounded retry is safe;
    every other refusal still propagates on the first attempt.
    """
    for attempt in range(1, _CAPTURE_ATTEMPTS + 1):
        try:
            return _capture_analysis_data_once(project, run_id=run_id, stage_key=stage_key, deadline=deadline)
        except ValueError as error:
            if str(error) not in _TRANSIENT_CAPTURE_RACES or attempt == _CAPTURE_ATTEMPTS:
                raise
            time.sleep(_CAPTURE_RETRY_SECONDS * attempt)
    raise AssertionError("capture retry loop must return or raise")


def _capture_analysis_data_once(
    project: Path,
    *,
    run_id: str,
    stage_key: str,
    deadline: float,
) -> dict[str, Any]:
    """Capture every selected byte once, preserving exact original bodies by hash.

    Identical retained bytes share storage within this run. This never reuses a
    prior outcome or skips execution, and retained body bytes are checked on
    every reuse. Source/SDK/run/process authenticity remains a separate boundary.
    """
    if not isinstance(run_id, str) or not run_id or not isinstance(stage_key, str) or not stage_key:
        raise ValueError("analysis data needs the actual nonempty run and stage identity")
    project = project.absolute()
    if project.is_symlink() or not stat.S_ISDIR(project.lstat().st_mode):
        raise ValueError("analysis data project must be a real directory")
    roots, files = _selected_files(project, deadline)
    blob_root = Path("output/.pipeline/analysis-data") / hashlib.sha256(run_id.encode()).hexdigest() / "blobs"
    rows = []
    identities = []
    total = 0
    for path in files:
        remaining(deadline)
        before = path.stat()
        identity = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        content = read_bytes_confined(project, path, max_bytes=MAX_FILE_BYTES)
        after = path.stat()
        if identity != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("analysis boundary body changed while capturing original bytes")
        total += len(content)
        if total > MAX_SNAPSHOT_BYTES:
            raise ValueError("complete analysis boundary exceeds its total held byte ceiling")
        digest = hashlib.sha256(content).hexdigest()
        retained = blob_root / digest
        target = project / retained
        try:
            existing = read_bytes_confined(project, target, max_bytes=MAX_FILE_BYTES)
        except FileNotFoundError:
            atomic_write_bytes_confined(project, target, content, mode=0o600)
        else:
            if existing != content:
                raise ValueError("retained analysis original body changed in its owned hash slot")
        rows.append(
            AnalysisDataFile(
                path.relative_to(project).as_posix(),
                digest,
                len(content),
                retained.as_posix(),
                identity,
            )
        )
        identities.append((path, identity))
    if _selected_files(project, deadline) != (roots, files):
        raise ValueError("complete analysis boundary membership changed while capturing original bytes")
    for path, expected in identities:
        actual = path.stat()
        if expected != (actual.st_dev, actual.st_ino, actual.st_size, actual.st_mtime_ns, actual.st_ctime_ns):
            raise ValueError("analysis data changed before boundary capture closed")
    body = {
        "schema": SCHEMA,
        "run_id": run_id,
        "stage_key": stage_key,
        "root_policy": list(DATA_ROOTS),
        "file_policy": list(data_files(project)),
        "present_roots": list(roots),
        "output_policy": analysis_output_policy(project),
        "records": [{**asdict(row), "native_identity": list(row.native_identity)} for row in rows],
        "total_bytes": total,
        "claim_boundary": "boundary-inventory-only; not-per-read-lineage-or-scientific-truth",
    }
    if len(json.dumps(body, sort_keys=True).encode()) > 8 * 1024 * 1024:
        raise ValueError("complete analysis boundary declaration exceeds its retained JSON ceiling")
    remaining(deadline)
    return {**body, "content_digest": canonical_digest(body)}


def require_analysis_data(
    raw: object,
    project: Path,
    *,
    run_id: str,
    stage_key: str,
    deadline: float,
) -> None:
    """Reconstruct actual current membership and bytes; DATA supplies no subset."""
    if raw != capture_analysis_data(project, run_id=run_id, stage_key=stage_key, deadline=deadline):
        raise ValueError("analysis current data differs from the complete admitted boundary snapshot")
