"""Genuine selected-runtime cohort and original-reader controls; separate from production acceptance."""

from __future__ import annotations

import copy
import json
import time
import sys
import shutil
import tomllib
import uuid
from pathlib import Path
from typing import Any

import pytest

from infrastructure import __version__ as platform_version

from infrastructure.project.public_acceptance import _probe_runtime
from infrastructure.project.public_acceptance_scope import RuntimeScope
from infrastructure.project.public_root_case_admission import load_policy
from infrastructure.project.public_root_case_contract import _root_identity, _json
from infrastructure.project.public_root_lane_contract import write
from infrastructure.project.public_root_runtime_producer import produce_runtime_cohort, read_selected_runtime
from infrastructure.project.public_root_case_acceptance import (
    _SelectedOriginal,
    _close_originals,
    _details,
    _owns_shared_gates,
    _verified_gate,
    run_root_case_acceptance,
)
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.project.public_root_runtime_readback import _child_end, read_runtime_cohort
from infrastructure.reporting.release_readiness_root_cases import case_requirements, validate_root_cases
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from tests.infra_tests.project import test_root_case_lanes as lane_controls
from tests.infra_tests.project._root_descendant import detached_case

# These real nested coordinator/census/case acceptance controls belong in the
# existing explicit slow lane; they do not alter ordinary CI's marker policy.
pytestmark = [pytest.mark.slow, pytest.mark.timeout(2400)]


@pytest.fixture(scope="module")
def genuine_runtime(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    root, _ = lane_controls._genuine_lane_root(tmp_path_factory)
    probe = _probe_runtime(
        root,
        root / "output/readiness/runtime-probe",
        f"{sys.version_info.major}.{sys.version_info.minor}",
        Path(sys.executable),
    )
    assert probe["status"] == "pass", probe
    events = root / "output/readiness/events.txt"
    assert not events.exists()
    produced = lane_controls._epoch_call(
        produce_runtime_cohort,
        root,
        root / "output/readiness/runtime-cohort",
        interpreter=Path(sys.executable),
        runtime_probe=probe["runtime"],
        timeout_seconds=720,
        census_timeout_seconds=180,
        test_timeout_seconds=60,
    )
    assert produced["bundle"]["exit_code"] == 0, produced
    observed = read_runtime_cohort(SnapshotReader(root), produced["bundle"])
    assert observed["passed_counts"] == {"core": 2}
    assert observed["selected_units"] == ["core"]
    assert (
        events.read_text().splitlines()
        == [
            "setup",
            "call",
            "teardown",
        ]
        * 2
    )
    assert not (root / "output/readiness/live-body").exists()
    return root, produced, probe


def test_original_selected_interpreter_collects_once_and_retains_every_required_cell(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
) -> None:
    root, produced, _ = genuine_runtime
    bundle = produced["bundle"]
    native = json.loads((root / bundle["process_artifact"]["path"]).read_bytes())
    assert native["returncode"] == native["original_returncode"] == 0
    assert native["timed_out"] is native["custody_refused"] is False
    observed = read_runtime_cohort(SnapshotReader(root), bundle)
    assert {(cell["platform"], cell["runtime"]) for cell in observed["required_cells"]} == {
        (platform, runtime) for platform in ("darwin", "linux") for runtime in ("3.14", "3.15")
    }
    actual = json.loads((root / bundle["result_artifact"]["path"]).read_bytes())
    census_bundle = json.loads((root / actual["census_bundle_artifact"]["path"]).read_bytes())
    census = _json(SnapshotReader(root).read(census_bundle["receipt_artifact"]["path"]))
    assert census["original_pytest_exit_code"] == census["exit_code"] == census["executed_reports"] == 0
    assert len(list((root / "output/readiness/runtime-cohort/census").rglob("census.json"))) == 1
    excluded = next(row for row in actual["units"] if row["unit"] == "live-unpaid")
    assert excluded["attempted"] is False and excluded["exit_code"] == 75 and excluded["bundle_artifact"] is None
    assert excluded["blockers"] == [{"id": "live-unpaid", "reason": "explicit-live-mode-required"}]

    # Exercise parent/child disagreement against the same independently verified
    # original. Each coordinator and all of its nested processes still passed.
    reader = SnapshotReader(root)
    parent = _json(reader.read(bundle["spec_artifact"]["path"]))
    census_spec = _json(reader.read(census_bundle["spec_artifact"]["path"]))
    core = next(row for row in actual["units"] if row["unit"] == "core")
    lane = _json(reader.read(core["bundle_artifact"]["path"]))
    lane_spec = _json(reader.read(lane["spec_artifact"]["path"]))
    assert set(actual["launch_offsets_seconds"]) == {"census", "core"}
    assert actual["launch_budget_seconds"] == native["launch_budget_seconds"] < parent["timeout_seconds"]
    assert str(actual["launched_monotonic"]) in native["command"]
    assert actual["launch_offsets_seconds"]["census"] > 0
    assert lane_spec["timeout_seconds"] == int(
        native["launch_budget_seconds"] - actual["launch_offsets_seconds"]["core"]
    )
    end = _child_end(reader, parent, actual, "census", census_bundle, census_spec, 0.0)
    with pytest.raises(ValueError, match="remaining parent budget"):
        _child_end(reader, dict(parent, census_timeout_seconds=1), actual, "census", census_bundle, census_spec, 0.0)
    with pytest.raises(ValueError, match="per-case timeout"):
        _child_end(reader, dict(parent, test_timeout_seconds=1), actual, "core", lane, lane_spec, end)
    with pytest.raises(ValueError, match="remaining parent budget"):
        _child_end(reader, parent, actual, "core", lane, dict(lane_spec, timeout_seconds=720), end)
    with pytest.raises(ValueError, match="launches overlap"):
        overlap = {**actual["launch_offsets_seconds"], "core": 0.0}
        _child_end(reader, parent, dict(actual, launch_offsets_seconds=overlap), "core", lane, lane_spec, end)
    with pytest.raises(ValueError, match="parent deadline"):
        oversized = {**actual["launch_offsets_seconds"], "core": 10**400}
        _child_end(reader, parent, dict(actual, launch_offsets_seconds=oversized), "core", lane, lane_spec, end)
    with pytest.raises(ValueError, match="recorded parent duration"):
        _child_end(reader, parent, dict(actual, duration_seconds=end), "core", lane, lane_spec, end)


def test_hosted_root_cli_enforces_shared_gates_only_on_the_declared_owner(tmp_path: Path) -> None:
    """Use one genuine under-60% cohort on each actual host/minor in the matrix."""
    from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
    from infrastructure.reporting.root_job_outcome import _inventory, _require_original
    from tests.infra_tests.project.test_root_runtime_controls import _prepared_root

    root = tmp_path.resolve()
    _prepared_root(root)
    host, minor = sys.platform, f"{sys.version_info.major}.{sys.version_info.minor}"
    directory = root / "output/readiness" / f"root-{host}-{minor}"
    implementation = Path(__file__).resolve().parents[3]
    command = [
        sys.executable,
        "-B",
        "-m",
        "infrastructure.project.public_acceptance_root",
        "--repo-root",
        str(root),
        "--evidence-dir",
        str(directory),
        "--python",
        f"{minor}={sys.executable}",
        "--mode",
        "live",
        "--hosted",
        "--timeout",
        "720",
    ]
    environment = build_bounded_env()
    environment.update(
        SOURCE_DATE_EPOCH="0",
        TEMPLATE_BUILD_EPOCH_SOURCE="explicit-owned-control",
        GITHUB_ACTIONS="true",
        GITHUB_JOB="root-original",
        HOST=host,
        MINOR=minor,
    )
    assert _owns_shared_gates(root, directory, {minor: Path(sys.executable)}, "live", hosted=False)
    refused = run_bounded_subprocess(command, cwd=implementation, env=dict(environment, HOST="wrong"), timeout=60)
    assert refused.returncode == 2 and not directory.exists(), refused
    observed = run_bounded_subprocess(command, cwd=implementation, env=environment, timeout=900)
    assert not observed.timed_out and not observed.custody_refused, observed
    receipt = json.loads((directory / "receipt.json").read_bytes())
    cohort = directory / minor / "cohort"
    process = json.loads((cohort / "runtime-process.json").read_bytes())
    coverage = _json(SnapshotReader(root).read((cohort / "coverage.json").relative_to(root).as_posix()))
    assert coverage["totals"]["percent_covered"] < 60
    gates = receipt["gates"]
    expected, owned = _inventory(root, host, minor)
    assert gates[f"root:cases:core:{host}:{minor}"]["status"] == "pass"
    assert all(gates[key]["status"] == "blocked" for key in expected - owned)
    if (host, minor) == ("linux", "3.14"):
        assert gates["root:case-policy"]["status"] == "pass"
        assert gates["root:coverage"]["status"] == "fail" and observed.returncode == 1
        with pytest.raises(ValueError, match="command failed"):
            _require_original(receipt, process, expected, owned, str(observed.returncode))
    else:
        assert gates["root:case-policy"]["status"] == gates["root:coverage"]["status"] == "blocked"
        assert observed.returncode == 75
        _require_original(receipt, process, expected, owned, str(observed.returncode))


def test_actual_audited_selected_reader_verifies_original_interpreter_and_case_counts(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
) -> None:
    root, produced, probe = genuine_runtime
    scope = RuntimeScope(root, "root")
    fingerprint = scope.source_identity()
    identity = (root.stat().st_dev, root.stat().st_ino)
    for replacement in ("unchanged", "coverage", "portable"):
        reader = SnapshotReader(root)
        original = _SelectedOriginal(
            reader, produced["bundle_artifact"], probe, portable_artifact=produced["portable_artifact"]
        )
        observed = original.actual
        assert observed["runtime"]["executable"] == sys.executable
        assert observed["runtime"]["python_version"] == f"{sys.version_info.major}.{sys.version_info.minor}"
        assert observed["passed_counts"] == {"core": 2}
        assert observed["exit_code"] == 0
        policy, _, _, _ = load_policy(reader)
        requirement = case_requirements(
            reader,
            version=platform_version,
            package="owned-root-lane-control",
            fingerprint=fingerprint,
            deliverables=scope.deliverables_identity(),
            source_files=(),
            test_files=scope.test_files(),
        )[0]
        details = _details(
            probe, produced["bundle_artifact"], observed, policy.sha256, portable_artifact=produced["portable_artifact"]
        )
        directory = root / "output/readiness" / f"projected-policy-{replacement}"
        native = _json(reader.read(produced["bundle"]["process_artifact"]["path"]))
        gate, code = _verified_gate(
            root, directory, requirement, fingerprint, native["command"], details, identity, original
        )
        assert code == 0 and gate["status"] == "pass"
        gates = {requirement.id: gate}
        codes: list[int] = []

        # Only the child consumes the deep coverage report. The parent also
        # holds the portable handoff. Both must refuse byte-identical swaps.
        target = None
        if replacement == "coverage":
            target = root / observed["coverage_artifact"]["path"]
        elif replacement == "portable":
            target = root / details["portable_root_artifact"]["path"]
        saved = directory / "held-original.json"
        if target is not None:
            target.rename(saved)
        try:
            if target is not None:
                shutil.copyfile(saved, target)
            assert reader.unchanged() is (replacement != "portable")
            closed = _close_originals(
                root,
                {details["python_version"]: original},
                gates,
                {requirement.id: requirement},
                fingerprint,
                identity,
                codes,
            )
            final = gates[requirement.id]
            artifact = SnapshotReader(root).read(final["artifact"])
            assert artifact.sha256 == final["artifact_sha256"]
            payload = _json(artifact)
            if replacement == "unchanged":
                assert closed and codes == [] and final["status"] == payload["status"] == "pass"
                assert payload["details"] == details
            else:
                assert not closed and codes == [1] and final["status"] == payload["status"] == "fail"
                assert payload["details"]["execution_exit_code"] == 1
        finally:
            if target is not None:
                saved.replace(target)


@pytest.mark.parametrize(
    "fault",
    [
        "drop-required-live",
        "omit-core",
        "invent-unit",
        "wrong-minor",
        "wrong-host",
        "boolean-code",
        "impossible-timeline",
        "alter-coverage",
    ],
)
def test_consistently_rehashed_original_runtime_assertions_cannot_waive_source_owned_contract(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
    fault: str,
) -> None:
    root, produced, _ = genuine_runtime
    bundle = copy.deepcopy(produced["bundle"])
    native_path = root / bundle["process_artifact"]["path"]
    result_path = root / bundle["result_artifact"]["path"]
    saved = {native_path: native_path.read_bytes(), result_path: result_path.read_bytes()}
    native, result = json.loads(saved[native_path]), json.loads(saved[result_path])
    try:
        if fault == "drop-required-live":
            result["required_cells"] = [cell for cell in result["required_cells"] if cell["unit"] == "core"]
        elif fault == "omit-core":
            result["units"] = [row for row in result["units"] if row["unit"] != "core"]
        elif fault == "invent-unit":
            result["selected_units"].append("invented-success")
        elif fault == "wrong-minor":
            result["runtime"]["python_version"] = "3.12" if result["runtime"]["python_version"] != "3.12" else "3.13"
        elif fault == "wrong-host":
            result["platform"] = "linux" if result["platform"] == "darwin" else "darwin"
        elif fault == "boolean-code":
            result["exit_code"] = False
        elif fault == "impossible-timeline":
            native["admission_duration_seconds"] = native["duration_seconds"] + 1
        else:
            coverage_path = root / result["coverage_artifact"]["path"]
            saved[coverage_path] = coverage_path.read_bytes()
            coverage = json.loads(saved[coverage_path])
            coverage["totals"]["percent_covered"] = 100
            coverage["files"] = {}
            result["coverage_artifact"] = write(root, coverage_path, coverage, _root_identity(root))
        rebound = write(root, result_path, result, _root_identity(root))
        native["result_artifact"] = rebound
        bundle["result_artifact"] = rebound
        bundle["process_artifact"] = write(root, native_path, native, _root_identity(root))
        with pytest.raises(ValueError):
            read_runtime_cohort(SnapshotReader(root), bundle)
    finally:
        for path, raw in saved.items():
            path.write_bytes(raw)


@pytest.mark.parametrize("original_code", [0, 2, 7])
def test_real_case_exit_zero_two_seven_cannot_create_a_passing_runtime_cohort(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
    original_code: int,
) -> None:
    root, _, probe = genuine_runtime
    action = root / "output/readiness/action.json"
    try:
        action.write_text(json.dumps(original_code))
        produced = lane_controls._epoch_call(
            produce_runtime_cohort,
            root,
            root / ("output/readiness/case-exit-" + str(original_code)),
            interpreter=Path(sys.executable),
            runtime_probe=probe["runtime"],
            timeout_seconds=720,
            census_timeout_seconds=180,
            test_timeout_seconds=60,
        )
        assert produced["bundle"]["exit_code"] == 1, produced
        cohort = json.loads((root / produced["bundle"]["result_artifact"]["path"]).read_bytes())
        lane_row = next(row for row in cohort["units"] if row["unit"] == "core")
        lane = json.loads((root / lane_row["bundle_artifact"]["path"]).read_bytes())
        child = json.loads((root / lane["process_artifact"]["path"]).read_bytes())
        assert child["returncode"] == 1, "the real lane must refuse an original incomplete child"
        inner_result = json.loads((root / lane["result_artifact"]["path"]).read_bytes())
        chunk = inner_result["records"][0]
        native = json.loads((root / chunk["process_artifact"]["path"]).read_bytes())
        assert native["original_returncode"] == original_code
        with pytest.raises(ValueError):
            read_runtime_cohort(SnapshotReader(root), produced["bundle"])
    finally:
        action.unlink(missing_ok=True)


def test_actual_per_case_deadline_retains_original_pytest_failure_and_cohort_timeout(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
) -> None:
    root, _, probe = genuine_runtime
    action = root / "output/readiness/action.json"
    try:
        action.write_text(json.dumps("case-deadline"))
        produced = lane_controls._epoch_call(
            produce_runtime_cohort,
            root,
            root / "output/readiness/cohort-case-timeout",
            interpreter=Path(sys.executable),
            runtime_probe=probe["runtime"],
            timeout_seconds=720,
            census_timeout_seconds=180,
            test_timeout_seconds=1,
        )
        assert produced["bundle"]["exit_code"] == 124, produced
        cohort = json.loads((root / produced["bundle"]["result_artifact"]["path"]).read_bytes())
        row = next(row for row in cohort["units"] if row["unit"] == "core")
        assert row["exit_code"] == 124 and (root / "output/readiness/case-deadline-reached").exists()
        with pytest.raises(ValueError):
            read_runtime_cohort(SnapshotReader(root), produced["bundle"])
    finally:
        action.unlink(missing_ok=True)
        (root / "output/readiness/case-deadline-reached").unlink(missing_ok=True)


@pytest.mark.parametrize("fault", ["expired-budget", "bad-mode", "wrong-interpreter", "wrong-runtime"])
def test_runtime_invocation_refuses_before_any_new_source_case_body(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
    fault: str,
) -> None:
    root, _, probe = genuine_runtime
    before = (root / "output/readiness/events.txt").read_bytes()
    runtime = copy.deepcopy(probe["runtime"])
    arguments: dict[str, Any] = {
        "interpreter": Path(sys.executable),
        "runtime_probe": runtime,
        "timeout_seconds": 720,
        "census_timeout_seconds": 180,
    }
    if fault == "expired-budget":
        arguments["timeout_seconds"] = 1
    elif fault == "bad-mode":
        arguments["mode"] = "ambient"
    elif fault == "wrong-interpreter":
        arguments["interpreter"] = Path(sys.executable).with_name("missing-prepared-interpreter")
    else:
        runtime["python_version"] = "0.0"
    with pytest.raises(ValueError):
        produce_runtime_cohort(root, root / ("output/readiness/invalid-" + uuid.uuid4().hex), **arguments)
    assert (root / "output/readiness/events.txt").read_bytes() == before


@pytest.mark.parametrize("action_name,expected_code", [("detached-timeout", 124), ("detached-interrupt", 130)])
def test_actual_runtime_whole_deadline_or_interruption_cleans_launched_detached_child(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]], action_name: str, expected_code: int
) -> None:
    root, _, probe = genuine_runtime
    whole_seconds = 120
    with detached_case(root, action_name, whole_seconds):
        started = time.monotonic()
        produced = lane_controls._epoch_call(
            produce_runtime_cohort,
            root,
            root / ("output/readiness/runtime-" + action_name),
            interpreter=Path(sys.executable),
            runtime_probe=probe["runtime"],
            census_timeout_seconds=60,
            timeout_seconds=whole_seconds,
            test_timeout_seconds=600,
        )
        bundle = produced["bundle"]
    assert bundle["exit_code"] == expected_code, bundle
    assert time.monotonic() - started < whole_seconds + 15
    outer = json.loads((root / bundle["process_artifact"]["path"]).read_bytes())
    if expected_code == 124:
        assert outer["timed_out"] is True or outer["returncode"] == 124
    else:
        assert outer["original_returncode"] == outer["returncode"] == 130
        assert outer["timed_out"] is False
    with pytest.raises(ValueError):
        read_runtime_cohort(SnapshotReader(root), bundle)


def test_actual_selected_reader_deadline_refuses_without_reexecuting_cases(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
) -> None:
    root, produced, _ = genuine_runtime
    before = (root / "output/readiness/events.txt").read_bytes()
    with pytest.raises(TimeoutError):
        read_selected_runtime(SnapshotReader(root), produced["bundle_artifact"], timeout_seconds=1)
    assert (root / "output/readiness/events.txt").read_bytes() == before


@pytest.mark.parametrize("fault", ["packages", "interpreter-hash"])
def test_rehashed_actual_raw_probe_must_match_true_original_selected_runtime(
    genuine_runtime: tuple[Path, dict[str, Any], dict[str, Any]],
    fault: str,
) -> None:
    root, produced, probe = genuine_runtime
    reader = SnapshotReader(root)
    observed = read_runtime_cohort(reader, produced["bundle"])
    scope = RuntimeScope(root, "root")
    policy, _, _, _ = load_policy(reader)
    requirement = case_requirements(
        reader,
        version="0.1.0",
        package="owned-root-lane-control",
        fingerprint=scope.source_identity(),
        deliverables=scope.deliverables_identity(),
        source_files=(),
        test_files=scope.test_files(),
    )[0]
    details = {
        "root_case_bundle_artifact": produced["bundle_artifact"],
        "case_policy_sha256": policy.sha256,
        "policy_artifact_sha256": observed["policy_artifact"]["sha256"],
        "python_version": observed["runtime"]["python_version"],
        "interpreter": observed["runtime"]["executable"],
        "runtime_artifact": probe["binding"],
    }
    validate_root_cases(requirement, details, SnapshotReader(root))
    path = root / probe["binding"]["path"]
    original = path.read_bytes()
    raw = json.loads(original)
    try:
        if fault == "packages":
            raw["packages"]["pytest"] = "invented-compatible-version"
        else:
            raw["interpreter_sha256"] = "0" * 64
        rebound = write(root, path, raw, _root_identity(root))
        with pytest.raises(ValueError, match="stale policy/source/selected-runtime"):
            validate_root_cases(requirement, {**details, "runtime_artifact": rebound}, SnapshotReader(root))
    finally:
        path.write_bytes(original)


def test_whole_root_case_api_refuses_replacement_without_new_gate_probe_or_receipt_writes(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    root, _ = lane_controls._genuine_lane_root(tmp_path_factory)
    source = Path(__file__).resolve().parents[3]
    # This is an explicitly partial owned Root fixture. Its metadata inputs are
    # exact copies of the selected public platform and exemplar declarations;
    # they do not prove exemplar algorithms or production Root acceptance.
    for name in (".python-version", "CHANGELOG.md", "infrastructure/_version.py"):
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, destination)
    actual = tomllib.loads((source / "pyproject.toml").read_text())["project"]
    metadata = (root / "pyproject.toml").read_text()
    metadata = metadata.replace('name="owned-root-lane-control"', "name=" + json.dumps(actual["name"]))
    metadata = metadata.replace('version="0.1.0"', "version=" + json.dumps(actual["version"]))
    (root / "pyproject.toml").write_text(metadata)
    for scope in PUBLIC_PROJECT_NAMES:
        for name in ("pyproject.toml", "manuscript/config.yaml"):
            destination = root / "projects" / scope / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / "projects" / scope / name, destination)
        # Census admission binds every present public project's owned Python.
        # Retain one genuine source file with the copied metadata; this partial
        # fixture still claims only the actual Root replacement control.
        lanes = RuntimeScope(source, scope).python_roots()
        candidates = sorted([path for lane in lanes[:3] for path in lane.rglob("*.py")] + list(lanes[3:]))
        assert candidates, "each copied canonical public project must have genuine Python source"
        selected = candidates[0]
        destination = root / selected.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(selected, destination)
    saved = root.with_name(root.name + "-original-before-api-replacement")
    action = root / "output/readiness/action.json"
    try:
        action.write_text(json.dumps({"case": "root-replace", "saved": str(saved)}))
        with pytest.raises(RuntimeError, match="original Root evidence write refused"):
            lane_controls._epoch_call(
                run_root_case_acceptance,
                root,
                {f"{sys.version_info.major}.{sys.version_info.minor}": Path(sys.executable)},
                evidence_dir=root / "output/readiness/whole-api-replacement",
                timeout_seconds=720,
            )
        assert saved.is_dir() and root.is_dir(), "a genuine case must replace its owned Root"
        # The replacement is a same-content copy at the case boundary. No new
        # runtime/gate/final evidence may be added by the admitted API afterward.
        original_paths = {path.relative_to(saved) for path in saved.rglob("*") if path.is_file()}
        replacement_paths = {path.relative_to(root) for path in root.rglob("*") if path.is_file()}
        assert replacement_paths <= original_paths
        events = Path("output/readiness/events.txt")
        assert events in original_paths & replacement_paths
        # The admitted real cases append their own lifecycle events after the
        # same-content copy: first teardown, then second setup/call/teardown.
        # Every other byte, including API evidence and source, stays exact.
        assert (root / events).read_bytes() == (saved / events).read_bytes() + b"teardown\nsetup\ncall\nteardown\n"
        for relative in replacement_paths - {events}:
            assert (root / relative).read_bytes() == (saved / relative).read_bytes()
        assert not (root / "output/readiness/whole-api-replacement/receipt.json").exists()
        selected_directory = (
            root / "output/readiness/whole-api-replacement" / f"{sys.version_info.major}.{sys.version_info.minor}"
        )
        assert not list(selected_directory.rglob("*-gate.json"))
    finally:
        if saved.exists():
            shutil.rmtree(root)
            saved.rename(root)
        action.unlink(missing_ok=True)


def test_real_blocked_unit_then_original_executed_guard_failure_precedes_unavailable(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    root, _ = lane_controls._genuine_lane_root(tmp_path_factory)
    policy_path = root / "infrastructure/config/root-case-policy.json"
    prerequisite_path = root / "infrastructure/config/root-case-prerequisites.json"
    policy = json.loads(policy_path.read_bytes())
    policy["obligations"].append({"id": "owned-required-unavailable-tool", "kind": "tool", "eligibility": None})
    for family in policy["families"]:
        if family["lane"] == "core":
            family["obligations"].append("owned-required-unavailable-tool")
    prerequisites = json.loads(prerequisite_path.read_bytes())
    prerequisites["obligations"].append(
        {
            "id": "owned-required-unavailable-tool",
            "kind": "tool",
            "environment_keys": [],
            "executables": ["template-owned-intentionally-unavailable-tool-for-case-control"],
            "platforms": [],
        }
    )
    policy_path.write_text(json.dumps(policy))
    prerequisite_path.write_text(json.dumps(prerequisites))
    probe = _probe_runtime(
        root,
        root / "output/readiness/blocked-guard-probe",
        f"{sys.version_info.major}.{sys.version_info.minor}",
        Path(sys.executable),
    )
    assert probe["status"] == "pass"
    original = lane_controls._epoch_call(
        produce_runtime_cohort,
        root,
        root / "output/readiness/original-blocked-cohort",
        interpreter=Path(sys.executable),
        runtime_probe=probe["runtime"],
        timeout_seconds=720,
        census_timeout_seconds=180,
        test_timeout_seconds=60,
    )
    assert original["bundle"]["exit_code"] == 75, original
    actual = json.loads((root / original["bundle"]["result_artifact"]["path"]).read_bytes())
    assert next(row for row in actual["units"] if row["unit"] == "core")["exit_code"] == 75
    spec = json.loads((root / original["bundle"]["spec_artifact"]["path"]).read_bytes())
    spec["directory"] = "output/readiness/blocked-then-executed-failure"
    spec["run_id"], spec["nonce"] = uuid.uuid4().hex, uuid.uuid4().hex
    binding = write(root, root / spec["directory"] / "runtime-spec.json", spec, _root_identity(root))
    source = root / "tests/test_owned.py"
    saved = source.read_bytes()
    from infrastructure.core.execution_boundary import (
        BoundedSubprocessResult,
        build_bounded_env,
        run_bounded_subprocess,
    )
    from infrastructure.core.implementation_custody import bytecode_audit_bootstrap

    implementation = Path(__file__).resolve().parents[3]
    cache = root / spec["directory"] / "owned-control-bytecode"
    assert not cache.exists()
    cache.mkdir(mode=0o700, parents=True)
    observation = root / spec["directory"] / "owned-blocker-observation.json"
    # The genuine coordinator must start after its trusted pre-import audit,
    # just as the production entrypoint does. A normal loaded-baseline caller
    # cannot satisfy the fresh-worker portable observation contract.
    program = (
        "import sys\nsys.pycache_prefix=sys.argv.pop(1)\nsys.dont_write_bytecode=False\n"
        + bytecode_audit_bootstrap((implementation / "infrastructure", root / "tests"), None)
        + "sys.path.insert(0,sys.argv.pop(1))\n"
        + """
import copy,json
from pathlib import Path
from infrastructure.project.public_root_runtime_worker import coordinate,lane_blockers
root,spec,source,observation=map(Path,sys.argv[1:5])
expected_hash=sys.argv[5]
saved=source.read_bytes()
seen=[]
def actual_observation(frame,event,value):
    if frame.f_code is lane_blockers.__code__ and event=='return' and value and not seen:
        seen.append(copy.deepcopy(value))
        source.write_bytes(saved+b'\\n# actual owned source mutation after unavailable unit observation\\n')
sys.setprofile(actual_observation)
try:
    code=coordinate(root,spec,expected_hash)
finally:
    sys.setprofile(None)
observation.write_text(json.dumps({'exit_code':code,'seen':seen,'source_changed':source.read_bytes()!=saved}))
raise SystemExit(code)
"""
    )
    environment = build_bounded_env()
    environment.update(SOURCE_DATE_EPOCH="0", TEMPLATE_BUILD_EPOCH_SOURCE="explicit-owned-control")
    try:
        process: object = lane_controls._epoch_call(
            run_bounded_subprocess,
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                program,
                str(cache),
                str(implementation),
                str(root),
                str(root / binding["path"]),
                str(source),
                str(observation),
                binding["sha256"],
            ],
            cwd=root,
            env=environment,
            timeout=720,
        )
        assert isinstance(process, BoundedSubprocessResult)
        assert process.returncode == 1 and not process.timed_out, process
        observed = json.loads(observation.read_bytes())
        assert observed["exit_code"] == 1 and observed["seen"] and observed["source_changed"]
        assert source.read_bytes() != saved
        current = json.loads((root / spec["directory"] / "runtime-cell.json").read_bytes())
        assert current["exit_code"] == 1 and current["diagnostic"]
        assert next(row for row in current["units"] if row["unit"] == "core")["exit_code"] == 75
        assert not (root / "output/readiness/live-body").exists()
    finally:
        source.write_bytes(saved)
