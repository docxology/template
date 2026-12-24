"""Portable custody of a genuine complete core pipeline in disposable public source.

Hashes admit retained bytes and original observations; authenticated same-SHA
hosted handoff establishes origin. Per-key hashes do not reconstruct the original
aggregate environment digest. General pipeline/cache identities are unchanged.
"""

from __future__ import annotations

import hashlib
import argparse
import json
import os
import platform
import stat
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path, PureWindowsPath
from typing import Any

from infrastructure.project.public_acceptance_auxiliary_supervision import complete_auxiliary_observation
from infrastructure.core.files.secure_write import read_bytes_confined

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_acceptance_evidence import evidence_directory, write_json
from infrastructure.project.installed_acceptance_artifacts import write_binary
from infrastructure.project.public_portable_output import pipeline_scope
from infrastructure.project.public_reference_git import GitReference, blob_identity, remaining
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

from infrastructure.project.public_acceptance_auxiliary_pipeline_failure import (
    AuxiliaryPipelineFailure as AuxiliaryPipelineFailure,
    _retain_pipeline_child_facts as _retain_pipeline_child_facts,
    retain_pipeline_failure_logs,
)
from infrastructure.project.public_acceptance_auxiliary_pipeline_environment import (
    _LABELS as _LABELS,
    _clean_environment as _clean_environment,
    _components as _components,
    _read_logical_plan as _read_logical_plan,
    _source_records as _source_records,
    environment_observation as environment_observation,
    copy_public_pipeline_source,
)


SCHEMA = "template-auxiliary-pipeline-portable-v2"
_REQUIRED = frozenset({"setup", "project_tests", "analysis", "render_pdf", "validate", "copy"})


def _child_relative(root: Path, directory: Path) -> Path:
    return evidence_directory(root, directory).relative_to(root) / "pipeline-child"


def _retain_pipeline_streams(root: Path, directory: Path, copied: Path, process: dict[str, Any]) -> dict[str, Any]:
    from infrastructure.project.public_acceptance_auxiliary_supervision import MAX_STREAM_BYTES

    child = _child_relative(root, directory)
    if set(process["streams"]) != {"stdout", "stderr"}:
        raise ValueError("portable pipeline omitted an original stream")
    retained = {}
    for name, binding in process["streams"].items():
        relative = (child / "execution" / f"{name}.txt").as_posix()
        if set(binding) != {"path", "sha256"} or binding["path"] != relative:
            raise ValueError("pipeline original stream was not born in the Source-owned cell coordinate")
        body = read_bytes_confined(copied, copied / relative, max_bytes=MAX_STREAM_BYTES)
        if hashlib.sha256(body).hexdigest() != binding["sha256"]:
            raise ValueError("pipeline original stream changed before portable export")
        retained[name] = write_binary(root, root / relative, body)
    return retained


def _validate_pipeline_streams(
    custody: dict[str, Any], process: dict[str, Any], reader: SnapshotReader, child: Path
) -> None:
    if set(custody["retained_streams"]) != {"stdout", "stderr"} or set(process["streams"]) != {"stdout", "stderr"}:
        raise ValueError("portable pipeline omitted an original stream")
    for name, binding in custody["retained_streams"].items():
        expected = (child / "execution" / f"{name}.txt").as_posix()
        original = process["streams"][name]
        if (
            set(binding) != {"path", "sha256"}
            or set(original) != {"path", "sha256"}
            or binding["path"] != expected
            or original["path"] != expected
            or binding["sha256"] != original["sha256"]
            or reader.read(expected).sha256 != original["sha256"]
        ):
            raise ValueError("portable pipeline original stream coordinate or bytes changed")


def child(spec_path: str) -> int:
    """Run the unmodified canonical executor from this copied implementation."""
    from infrastructure.core.pipeline.executor import PipelineExecutor
    from infrastructure.core.pipeline.execution_records import execution_record_payload
    from infrastructure.core.pipeline.fingerprints import tree_records
    from infrastructure.core.pipeline.types import PipelineConfig

    spec = json.loads(Path(spec_path).read_text())
    root, scope = Path(spec["root"]), spec["scope"]
    if root != Path.cwd() or Path(__file__).resolve().parents[1] != root / "infrastructure":
        raise ValueError("pipeline child did not import the admitted disposable source")
    before = _components(root, scope)
    records_before = _source_records(root, scope)
    env_before = environment_observation(root, scope)
    config = PipelineConfig(scope, root, mode="core", clean=False, skip_infra=True)
    config.run_timeout_seconds = spec["budget"]
    executor = PipelineExecutor(config)
    results = executor.execute_pipeline(deadline_monotonic=spec.get("operation_deadline"))
    execution = execution_record_payload(executor, results)
    from infrastructure.project.public_acceptance_pipeline_measurement import capture_project_measurement

    measurement = capture_project_measurement(executor, execution)
    after = _components(root, scope)
    env_after = environment_observation(root, scope)
    result = {
        "schema_version": SCHEMA,
        "producer_root": str(root),
        "scope": scope,
        "runtime": {
            "executable": sys.executable,
            "python_version": sys.version,
            "implementation": sys.implementation.name,
            "pycache_prefix": sys.pycache_prefix,
        },
        "host": {"system": platform.system(), "machine": platform.machine()},
        "source_before": before,
        "source_records_before": records_before,
        "source_records_after": _source_records(root, scope),
        "output_records": tree_records(config.project_dir / "output"),
        "source_after": after,
        "environment_before": env_before,
        "environment_after": env_after,
        "execution": execution,
        "project_test_measurement": measurement,
        "original_exit_code": executor.run_result(results).exit_code,
    }
    Path(spec["result_path"]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return int(result["original_exit_code"])


def main() -> int:
    """Fixed audited module entrypoints for actual execution or logical DATA."""
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--child-spec")
    mode.add_argument("--logical-root", type=Path)
    parser.add_argument("--scope")
    parser.add_argument("--budget")
    parser.add_argument("--result", type=Path)
    args = parser.parse_args()
    if args.child_spec is not None:
        return child(args.child_spec)
    from infrastructure.core.pipeline.plan import compile_execution_plan
    from infrastructure.core.pipeline.types import PipelineConfig
    from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES

    root = args.logical_root
    if (
        root != Path.cwd()
        or Path(__file__).resolve().parents[1] != root / "infrastructure"
        or args.scope not in PUBLIC_PROJECT_NAMES
        or args.result is None
        or args.budget is None
    ):
        raise ValueError("logical pipeline reader needs the exact Source root and declared scope")
    config = PipelineConfig(args.scope, root, mode="core", clean=False, skip_infra=True)
    config.run_timeout_seconds = json.loads(args.budget)
    plan = compile_execution_plan(config)
    args.result.write_text(
        json.dumps(
            {
                "plan": plan.to_dict(),
                "components": _components(root, args.scope),
                "source_records": _source_records(root, args.scope),
            }
        )
    )
    return 0


def run_pipeline(
    root: Path, scope: str, directory: Path, budget: int, *, operation_deadline: float | None = None
) -> dict[str, Any]:
    from infrastructure.core.execution_policy import apply_execution_policy
    from infrastructure.core.pipeline.fingerprints import tree_records
    from infrastructure.project.public_acceptance_auxiliary import supervise

    from infrastructure.core.pipeline.execution_session import compose_run_deadline

    deadline = compose_run_deadline(budget, operation_deadline)
    directory = evidence_directory(root, directory)
    reader = SnapshotReader(root, operation_deadline=deadline)
    with tempfile.TemporaryDirectory(prefix="pipeline-source-") as temporary:
        copied = Path(temporary).resolve() / "source"
        copied.mkdir()
        sys.stdout.write(
            json.dumps(
                {
                    "role": "diagnostic-only-pipeline-progress",
                    "scope": scope,
                    "phase": "copy-public-source",
                    "original_deadline_monotonic": deadline,
                }
            )
            + "\n"
        )
        sys.stdout.flush()
        files = copy_public_pipeline_source(root, copied, reader)
        sys.stdout.write(
            json.dumps(
                {
                    "role": "diagnostic-only-pipeline-progress",
                    "scope": scope,
                    "phase": "prepare-original-child",
                    "public_source_files": len(files),
                }
            )
            + "\n"
        )
        sys.stdout.flush()
        # File-only exports omit authored empty directories that enter the unchanged compiler's identity.
        for source_root, rows in _source_records(root, scope):
            for relative, kind, _ in rows:
                if kind == "directory":
                    (copied / source_root / relative).mkdir(parents=True, exist_ok=True)
        if not reader.unchanged():
            raise ValueError("public pipeline source changed during confined export")
        output = copied / "projects" / scope / "output"
        tracked = subprocess.run(
            ["git", "ls-files", "-z", "--", f"projects/{scope}/output"],
            cwd=root,
            capture_output=True,
            timeout=15,
            check=True,
        )
        baseline = []
        for relative in tracked.stdout.decode().split("\0"):
            if not relative:
                continue
            snapshot = reader.read(relative)
            destination = copied / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(snapshot.content)
            baseline.append(
                {
                    "relative": Path(relative).relative_to(Path("projects") / scope / "output").as_posix(),
                    "source_binding": {"path": relative, "sha256": snapshot.sha256},
                }
            )
        # Born in the same Source-owned cell coordinate as the retained bytes.
        child_relative = _child_relative(root, directory)
        inner = copied / child_relative
        inner.mkdir(parents=True)
        spec = {
            "root": str(copied),
            "scope": scope,
            "budget": budget,
            "operation_deadline": deadline,
            "result_path": str(inner / "facts.json"),
        }
        spec_path = inner / "spec.json"
        spec_path.write_text(json.dumps(spec, sort_keys=True))
        # Read only source-owned public controls; protected values are never inspected.
        environment = _clean_environment()
        from infrastructure.project.public_acceptance_auxiliary_reference import nominate_pipeline_reference

        reference = nominate_pipeline_reference(root, scope, environment, deadline)
        for key in (
            "PYTHONPATH",
            "PYTHONHOME",
            "VIRTUAL_ENV",
            "PYTEST_ADDOPTS",
            "PYTEST_PLUGINS",
            "COVERAGE_PROCESS_START",
            "COVERAGE_RCFILE",
            "UV_PROJECT_ENVIRONMENT",
        ):
            environment.pop(key, None)
        environment.update(
            UV_OFFLINE="1",
            UV_NO_SYNC="1",
            UV_NO_MANAGED_PYTHON="1",
            UV_PYTHON_DOWNLOADS="never",
            TEMPLATE_ROOT_PYTHON=sys.executable,
            UV_PYTHON=sys.executable,
            TEMPLATE_SKIP_LINK_SYNC="1",
            PYTHONUNBUFFERED="1",
            MPLBACKEND="Agg",
            MPLCONFIGDIR=str(inner / "font-cache"),
            COVERAGE_FILE=str(copied / "projects" / scope / ".coverage.project"),
            HYPOTHESIS_STORAGE_DIRECTORY=str(inner / "hypothesis"),
            OMP_NUM_THREADS="1",
            OPENBLAS_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
            PYTEST_ADDOPTS=f"--benchmark-storage=file://{copied / 'projects' / scope / 'output/.pipeline/benchmarks'}",
        )
        environment["PATH"] = str(Path(sys.executable).parent) + os.pathsep + environment.get("PATH", "")
        environment = apply_execution_policy(environment, root, mode="core")
        environment = apply_execution_policy(environment, copied, mode="core")
        from infrastructure.project.public_acceptance_auxiliary_bootstrap import (
            PIPELINE,
            PAYLOAD,
            prepare_audited_auxiliary_command,
        )

        command, payload = prepare_audited_auxiliary_command(
            Path(sys.executable), copied, PIPELINE, ("--child-spec", str(spec_path)), inner / "execution"
        )
        sys.stdout.write(
            json.dumps(
                {
                    "role": "diagnostic-only-pipeline-progress",
                    "scope": scope,
                    "phase": "launch-original-child",
                    "original_deadline_monotonic": deadline,
                }
            )
            + "\n"
        )
        sys.stdout.flush()
        process = supervise(
            command,
            copied,
            inner / "execution",
            deadline,
            environment=environment,
            bootstrap_payload=payload,
            stream_diagnostics=True,
        )
        retained_streams = _retain_pipeline_streams(root, directory, copied, process)
        process_binding = write_json(root, directory / "pipeline-child-process.json", process)
        spec_binding = write_binary(root, directory / "pipeline-child-spec.json", spec_path.read_bytes())
        bootstrap_binding = write_binary(
            root, directory / "pipeline-child-bootstrap.payload", (inner / "execution" / PAYLOAD).read_bytes()
        )
        try:
            facts, facts_binding = _retain_pipeline_child_facts(
                root,
                directory,
                inner,
                process,
                {
                    "process_artifact": process_binding,
                    "spec_artifact": spec_binding,
                    "streams": retained_streams,
                    "bootstrap_artifact": bootstrap_binding,
                },
            )
        except AuxiliaryPipelineFailure as error:
            error.observation["retained_failure_logs"] = retain_pipeline_failure_logs(root, directory, copied, output)
            raise
        artifacts: list[dict[str, Any]] = []
        size = 0
        for relative, kind, digest in tree_records(output):
            if kind != "file":
                continue
            content = (output / relative).read_bytes()
            size += len(content)
            if size > 256 * 1024 * 1024 or len(content) > 64 * 1024 * 1024 or len(artifacts) >= 4000:
                raise ValueError("actual pipeline output exceeds its confined retained-byte ceiling")
            artifacts.append(
                {
                    "relative": relative.removeprefix("./"),
                    "sha256": digest,
                    "binding": write_binary(root, directory / "pipeline-outputs" / relative, content),
                }
            )
        from infrastructure.project.public_acceptance_pipeline_measurement import retain_project_measurement

        measurement_artifacts = retain_project_measurement(root, directory, copied, scope, facts, artifacts, size)
        details = {
            "pipeline_schema": SCHEMA,
            "mode": "core",
            "run_id": facts["execution"]["run_id"],
            "selection": {"skip_clean": True, "skip_infra": True},
            "plan": facts["execution"]["plan"],
            "plan_digest": facts["execution"]["plan_digest"],
            "expected_stage_keys": facts["execution"]["expected_stage_keys"],
            "outcomes": facts["execution"]["outcomes"],
            "portable_pipeline_artifact": write_json(
                root,
                directory / "portable-pipeline.json",
                {
                    "schema_version": SCHEMA,
                    "scope": scope,
                    "source_files": files,
                    "process_artifact": process_binding,
                    "spec_artifact": spec_binding,
                    "facts_artifact": facts_binding,
                    "bootstrap_artifact": bootstrap_binding,
                    "retained_streams": retained_streams,
                    "output_before": baseline,
                    "output_after": artifacts,
                    "project_test_measurement": measurement_artifacts,
                },
            ),
        }
        logical_observations: list[dict[str, Any]] = []
        try:
            validate_portable_pipeline(
                scope,
                details,
                SnapshotReader(root, operation_deadline=deadline),
                logical_observations=logical_observations,
            )
            if reference is not None:
                reference.verify_unchanged(deadline=deadline)
        except (OSError, ValueError, TypeError, KeyError, TimeoutError) as error:
            diagnostic_bindings: dict[str, Any] = {
                "process_artifact": process_binding,
                "facts_artifact": facts_binding,
                "portable_pipeline_artifact": details["portable_pipeline_artifact"],
            }
            if logical_observations:
                diagnostic_bindings["logical_plan_artifact"] = write_json(
                    root, directory / "pipeline-logical-plan.json", logical_observations[-1]
                )
            raise AuxiliaryPipelineFailure(process, facts, diagnostic_bindings, validation_error=str(error)) from error
        return details


def _require_complete_stage_outcomes(expected: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    """Require original success for every source-plan stage exactly once in order."""
    from infrastructure.core.pipeline.outcomes import RunResult, StageOutcome, StageStatus

    outcomes = []
    for row in rows:
        values = dict(row)
        values["status"] = StageStatus(values["status"])
        values["attempt_exit_codes"] = tuple(values["attempt_exit_codes"])
        outcome = StageOutcome(**values)
        if outcome.status is not StageStatus.SUCCEEDED:
            raise ValueError("portable pipeline requires every original stage freshly succeeded")
        outcomes.append(outcome)
    result = RunResult(expected, tuple(outcomes))
    if not result.complete or result.exit_code != 0:
        raise ValueError("portable pipeline omitted/reordered/duplicated fresh stage outcomes")


def _pipeline_relative(value: object) -> str:
    if not isinstance(value, str) or "\\" in value or "\0" in value:
        raise ValueError("portable pipeline requires a canonical relative output path")
    path = Path(value)
    if (
        not path.parts
        or path.is_absolute()
        or PureWindowsPath(value).drive
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ValueError("portable pipeline requires a canonical relative output path")
    return value


def _checked_pipeline_links(
    scope: str, directory: Path, custody: object, baseline: SnapshotReader, reference: GitReference | None
) -> dict[str, Any]:
    """Consume only exact pre-render links. All other evidence remains relative to the reader."""
    if (
        not isinstance(custody, dict)
        or custody.get("schema_version") != SCHEMA
        or custody.get("scope") != scope
        or not isinstance(custody.get("output_before"), list)
        or not isinstance(custody.get("output_after"), list)
    ):
        raise ValueError("portable pipeline scope/schema/fresh-output boundary differs")
    prefix = f"projects/{scope}/output/"
    rows = custody["output_before"]
    # The producer copied git ls-files in index order, including volatile reports
    # outside the stable deliverable inventory. The held commit fixes that exact roster.
    tracked = [item for item in reference.files if item.path.startswith(prefix)] if reference else []
    if reference is not None and len(tracked) != len(rows):
        raise ValueError("portable pipeline baseline differs from the tracked output inventory")
    seen: set[str] = set()
    for index, row in enumerate(rows):
        if baseline.operation_deadline is not None:
            remaining(baseline.operation_deadline)
        if not isinstance(row, dict) or set(row) != {"relative", "source_binding"}:
            raise ValueError("portable pipeline baseline requires an exact source binding")
        label = prefix + _pipeline_relative(row["relative"])
        if label in seen or (reference is not None and tracked[index].path != label):
            raise ValueError("portable pipeline baseline differs from the tracked output inventory")
        seen.add(label)
        held = baseline.read(label)
        if (
            held.path != baseline.root / label
            or row["source_binding"] != {"path": label, "sha256": held.sha256}
            or (reference is not None and blob_identity(held.content, reference.object_format) != tracked[index].oid)
        ):
            raise ValueError("portable pipeline baseline differs from its published bytes")
    for row in custody["output_after"]:
        if not isinstance(row, dict) or set(row) != {"relative", "sha256", "binding"}:
            raise ValueError("portable pipeline requires an exact retained output binding")
        path = directory / "pipeline-outputs" / _pipeline_relative(row["relative"])
        if not isinstance(row["sha256"], str) or row["binding"] != {"path": path.as_posix(), "sha256": row["sha256"]}:
            raise ValueError("portable pipeline fresh output binding is outside its retained path")
    return {key: value for key, value in custody.items() if key != "output_before"}


def portable_pipeline_links(
    scope: str, owner: Path, custody: object, reader: SnapshotReader, *, deadline: float | None = None
) -> tuple[dict[str, Any], SnapshotReader]:
    """Separate the immutable publication from outputs regenerated on a hosted reader."""
    from infrastructure.reporting.native_hosted_publication import publication_root

    root = publication_root(reader)
    baseline, reference = reader, None
    if root != reader.root:
        if pipeline_scope(reader.root, owner) != scope:
            raise ValueError("portable pipeline does not belong to the hosted project cell")
        operation = reader.native_operation
        end = operation.deadline if deadline is None else min(deadline, operation.deadline)
        baseline = SnapshotReader(root, operation_deadline=end)
        reference = operation.source.reference.git
    links = _checked_pipeline_links(scope, owner.parent.relative_to(reader.root), custody, baseline, reference)
    return links, baseline


def validate_portable_pipeline(
    scope: str,
    details: dict[str, Any],
    reader: SnapshotReader,
    *,
    logical_observations: list[dict[str, Any]] | None = None,
) -> None:
    from infrastructure.core.pipeline.plan import ExecutionPlan
    from infrastructure.reporting.readiness_receipts import public_source_paths

    def artifact(binding: dict[str, str]) -> Any:
        snapshot = reader.read(binding["path"])
        if snapshot.sha256 != binding["sha256"]:
            raise ValueError("portable pipeline artifact differs from original byte custody")
        return snapshot

    if details.get("pipeline_schema") != SCHEMA or not isinstance(details.get("portable_pipeline_artifact"), dict):
        raise ValueError("versioned portable pipeline requires its original artifact binding")
    binding = details["portable_pipeline_artifact"]
    owner = reader.public_path(binding["path"])
    if (
        set(binding) != {"path", "sha256"}
        or binding["path"] != owner.relative_to(reader.root).as_posix()
        or owner.name != "portable-pipeline.json"
    ):
        raise ValueError("portable pipeline manifest must use its canonical path")
    custody = artifact(binding).json_object()
    _, baseline = portable_pipeline_links(scope, owner, custody, reader, deadline=reader.operation_deadline)
    portable_directory = owner.parent
    child_relative = _child_relative(reader.root, portable_directory)
    expected_files = {path.relative_to(reader.root).as_posix() for path in public_source_paths(reader.root)}
    bound_files = custody["source_files"]
    if len(bound_files) != len(expected_files) or {row["path"] for row in bound_files} != expected_files:
        raise ValueError("portable pipeline omitted or duplicated current public source")
    for binding in bound_files:
        snapshot = artifact(binding)
        if type(binding.get("executable")) is not bool or binding["executable"] != bool(
            snapshot.path.stat(follow_symlinks=False).st_mode & stat.S_IXUSR
        ):
            raise ValueError("portable pipeline changed a public source executable role")
    process = artifact(custody["process_artifact"]).json_object()
    spec = artifact(custody["spec_artifact"]).json_object()
    facts = artifact(custody["facts_artifact"]).json_object()
    producer = facts["producer_root"]
    executable_hash = process.get("executable_sha256")
    if (
        not complete_auxiliary_observation(process)
        or process.get("producer_root") != producer
        or process.get("cwd") != producer
        or process.get("exit_code") != 0
        or process.get("timed_out") is not False
        or process.get("output_limit_exceeded") is not False
        or not isinstance(executable_hash, str)
        or len(executable_hash) != 64
        or process.get("executable_sha256_before") != executable_hash
        or process.get("executable_sha256_after") != executable_hash
        or spec
        != {
            "root": producer,
            "scope": scope,
            "budget": details["plan"]["run_timeout_seconds"],
            "operation_deadline": process["original_deadline_monotonic"],
            "result_path": str(Path(producer) / child_relative / "facts.json"),
        }
        or facts.get("schema_version") != SCHEMA
        or facts.get("scope") != scope
        or facts.get("original_exit_code") != 0
        or facts.get("host") != process.get("host")
        or facts["runtime"]["executable"] != process["selected_interpreter"]
    ):
        raise ValueError("portable pipeline original child/process/spec/exit custody differs")
    from infrastructure.project.public_acceptance_auxiliary_bootstrap import (
        PIPELINE,
        validate_audited_auxiliary_command,
    )

    validate_audited_auxiliary_command(
        reader,
        process,
        module=PIPELINE,
        arguments=("--child-spec", str(Path(producer) / child_relative / "spec.json")),
        execution_relative=(child_relative / "execution").as_posix(),
        retained_payload=custody["bootstrap_artifact"],
    )
    _validate_pipeline_streams(custody, process, reader, child_relative)
    before, after = facts["source_before"], facts["source_after"]
    env_before, env_after = facts["environment_before"], facts["environment_after"]
    if (
        before != after
        or env_before != env_after
        or facts["source_records_before"] != facts["source_records_after"]
        or canonical_digest(facts["source_records_before"]) != before["source"]
    ):
        raise ValueError("portable pipeline original source/tool/runtime/environment changed")
    if (
        set(before) != {"source", "python", "tools"}
        or before["python"]["version"] != facts["runtime"]["python_version"]
        or before["python"]["implementation"] != "cpython"
        or facts["runtime"]["implementation"] != "cpython"
        or env_before["key_hashes_digest"] != canonical_digest(env_before["key_hashes"])
    ):
        raise ValueError("portable pipeline original source/environment component custody differs")
    from infrastructure.core.secrets import is_secret_env_name

    if any(is_secret_env_name(key) for key in env_before["key_hashes"]):
        raise ValueError("portable pipeline observed protected credential names")
    if (
        env_before["labels"].get("TEMPLATE_ROOT_PYTHON") != process["selected_interpreter"]
        or env_before["labels"].get("UV_PYTHON") != process["selected_interpreter"]
        or env_before["labels"].get("UV_OFFLINE") != "1"
        or env_before["labels"].get("PYTEST_ADDOPTS")
        != f"--benchmark-storage=file://{Path(producer) / 'projects' / scope / 'output/.pipeline/benchmarks'}"
        or env_before["labels"].get("PYTHONPYCACHEPREFIX") != facts["runtime"]["pycache_prefix"]
        or before["tools"].get("python") != {"path": process["executable"], "content": [[".", "file", executable_hash]]}
    ):
        raise ValueError("portable pipeline original interpreter/tools/fresh-cache labels differ")
    for key, value in env_before["labels"].items():
        if key not in _LABELS or env_before["key_hashes"].get(key) != hashlib.sha256(value.encode()).hexdigest():
            raise ValueError("portable pipeline original controlled labels differ from hashed observations")
    execution = facts["execution"]
    original = ExecutionPlan.from_dict(details["plan"], expected_digest=details["plan_digest"])
    if (
        original.source_identity != canonical_digest(before)
        or original.environment_identity != env_before["aggregate_digest"]
        or execution["source_identity"] != original.source_identity
        or execution["environment_identity"] != original.environment_identity
        or execution["plan_digest"] != original.digest
        or execution["plan"] != details["plan"]
        or execution["outcomes"] != details["outcomes"]
        or execution["run_id"] != details["run_id"]
        or execution["complete"] is not True
        or execution["exit_code"] != 0
        or execution["selection"] != details["selection"]
        or details["selection"] != {"skip_clean": True, "skip_infra": True}
        or not _REQUIRED.issubset(original.expected_stage_keys)
    ):
        raise ValueError("portable pipeline original full plan/environment/selection/outcomes differ")
    logical = _read_logical_plan(
        reader.root,
        scope,
        original.run_timeout_seconds,
        env_before["labels"]["SOURCE_DATE_EPOCH"],
        deadline=reader.operation_deadline,
    )
    if logical_observations is not None:
        # Diagnostic DATA only: preserve the actual independently compiled plan
        # before comparing identities. It can never authorize a failed gate.
        logical_observations.append(logical)
    current = ExecutionPlan.from_dict(logical["plan"])
    current_components = logical["components"]
    if current_components["source"] != before["source"] or logical["source_records"] != facts["source_records_before"]:
        raise ValueError("portable pipeline current logical source differs from original source component")
    reconstructed = replace(
        current, source_identity=canonical_digest(before), environment_identity=env_before["aggregate_digest"]
    )
    if reconstructed.digest != original.digest or details["expected_stage_keys"] != list(original.expected_stage_keys):
        raise ValueError("portable pipeline differs from independently compiled complete logical source plan")
    _require_complete_stage_outcomes(original.expected_stage_keys, details["outcomes"])
    files = custody["output_after"]
    original_files = {
        relative.removeprefix("./"): digest for relative, kind, digest in facts["output_records"] if kind == "file"
    }
    if {row["relative"]: row["sha256"] for row in files} != original_files:
        raise ValueError("portable pipeline omitted/added/rewrote original fresh output inventory")
    if not files or len({row["relative"] for row in files}) != len(files):
        raise ValueError("portable pipeline has no fresh complete output inventory")
    for row in files:
        if artifact(row["binding"]).sha256 != row["sha256"]:
            raise ValueError("portable pipeline fresh output byte binding is unsafe or changed")
    execution_file = next((row for row in files if row["relative"] == ".pipeline/execution.json"), None)
    if execution_file is None or artifact(execution_file["binding"]).json_object() != execution:
        raise ValueError("portable pipeline omitted its original complete execution record")
    from infrastructure.project.public_acceptance_pipeline_measurement import validate_retained_project_measurement

    validate_retained_project_measurement(scope, custody, facts, process, reader, portable_directory)
    if baseline is not reader and not baseline.unchanged():
        raise ValueError("portable pipeline published baseline changed during validation")


if __name__ == "__main__":
    raise SystemExit(main())
