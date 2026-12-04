"""Local Darwin Root chunk diagnostics with original process and coverage readback."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any
import uuid

from infrastructure.core.files.project_lock import project_output_lock
from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy
from infrastructure.project.public_acceptance_case_policy import digest
from infrastructure.project.public_acceptance_evidence import evidence_directory
from infrastructure.project.public_acceptance_scope import RuntimeScope
from infrastructure.project.public_root_case_admission import (
    RootCaseAdmission,
    admit_plan,
    lane_blockers,
)
from infrastructure.project.public_root_case_contract import (
    _artifact,
    _json,
    _root_identity,
)
from infrastructure.project.public_root_case_readback import _within_deadline
from infrastructure.project.public_root_case_units import admitted_units, optional_external_records
from infrastructure.project.public_root_lane_contract import (
    LAUNCH_SCHEMA,
    admission,
    environment,
    groups,
    lane_command,
    selection,
    write,
)
from infrastructure.project.public_root_lane_coverage import measurement, report
from infrastructure.project.public_root_lane_execution import _retain, _supervise
from infrastructure.project.public_root_lane_producer import produce_root_lane
from infrastructure.project.public_root_lane_readback import (
    prepare_chunk_readback,
    read_original_chunk,
    read_lane,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


_SCHEME = "template-darwin-root-shard-pilot-v1"
_ROLE = "diagnostic-root-chunk-pilot"
SHARDS = (
    (0, 4, 7, 8, 9),
    (1, 5, 10, 11, 12, 13, 14),
    (2, 3, 6, 15, 16, 17),
)
WHOLE_UNIT_ASSIGNMENTS = (
    ("external-fixture",),
    ("core:darwin", "live-unpaid", "private-contract", "offline-benchmark"),
)
_DIRECTORY = Path("output/readiness/darwin-root-chunk-pilot")
_SECONDS = 7200
_NS = 10**9
_POLICY_SHA256 = "86e5210ac5ab5b5abfc07f0c2f907fea629791452390d55593b7d4d5323635d2"
_CHUNK_SHA256 = (
    "363758bf39d7363b52a9a44d9cf2fc595c3f56a25f766f9912b4256496a09a9b",
    "8acc2f53532ac5dac191dca93180ae7f4219d251c762138a863ea17330eec98b",
    "0c7f8f006145b9fe5fe6aaa8dc7da4ca874c98451c6c123d28f419c34b3dd42e",
    "ca7fbe9bf7c22ae382d5e67f6e7d63571ef88e0a1cc35c8e4c095d5183ade89f",
    "a5dc381b5bba557c4d0d48a31d1019f18cfe6fa9c02a6eb88fb6ea18027f326f",
    "a5a2a50d08f92e618b1fa657568dcb0e7ed7a69d2daa64a70655612ddb13dceb",
    "1c533a4beab899aa62630cd33b1a2cb903b8c8476729769dfa5b35969f240752",
    "7d8f1f7054e9a30a3e52581fb3308ada67fe976fc3bb2086941ac0b62e46c50b",
    "e11f29df5a3a0f8cd826837beeab985f3b696efb2925a5031eeb035178f2a178",
    "c593533ee977cdea494ffd44b65a4b0bee550e661d4fed5581b3bb32d05bd35c",
    "d7214f0d98a668f458c660e823978a3a3a31a199be68fae718a697c2909b4938",
    "491e6bb57acd58e5f959d0464b3779f2de81dd13288edd74942899b98267ab98",
    "669118693d521400c8286faf89bb28af7515de7bdfe1a91afe27b5a4d77b448b",
    "6ff9657799c91b8025fe48d0f4c449b98c1d70999449bd7bd8a490dfd7c6b96b",
    "156e4edf31a4371e4cafcc2e9691c04cbe4e2aeeb97c707a97d8b858215a91bf",
    "106ec659a04aa75a37ff911965154bcbf4bd447ebfeef6b8e55fd117a07aefc3",
    "f8f44560176fcb545189774a5acff1e61dd8784c7325abb235160ee6bfb95d89",
    "044681e3b86409a92d5ba6d99fee27c1116e07e0237323d4d38f82f1b41b3d66",
)


@dataclass(frozen=True)
class RootPilotRun:
    """Caller-held same-attempt plan. Local readback does not authenticate GitHub."""

    repository: str
    repository_id: int
    workflow_id: int
    workflow_run: int
    attempt: int
    source_commit: str
    source_tree: str
    policy_sha256: str
    python_version: str
    started_ns: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.repository, str)
            or re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", self.repository) is None
            or any(part in {".", ".."} for part in self.repository.split("/"))
            or any(
                type(value) is not int or value < 1
                for value in (self.repository_id, self.workflow_id, self.workflow_run, self.attempt, self.started_ns)
            )
            or not isinstance(self.source_commit, str)
            or re.fullmatch(r"[0-9a-f]{40}", self.source_commit) is None
            or not isinstance(self.source_tree, str)
            or re.fullmatch(r"[0-9a-f]{40}", self.source_tree) is None
            or not isinstance(self.policy_sha256, str)
            or self.policy_sha256 != _POLICY_SHA256
            or not isinstance(self.python_version, str)
            or self.python_version not in {"3.14", "3.15"}
        ):
            raise ValueError("Root pilot requires the exact same-attempt Source plan")

    @property
    def deadline_ns(self) -> int:
        return self.started_ns + _SECONDS * _NS

    def budget(self, now_ns: int) -> int:
        if type(now_ns) is not int or now_ns < self.started_ns:
            raise ValueError("Root pilot cannot start before the shared workflow window")
        remaining = (self.deadline_ns - now_ns) // _NS
        if remaining < 1:
            raise TimeoutError("Root pilot shared workflow deadline exhausted")
        return remaining


def _shard(shard: int) -> tuple[int, ...]:
    if type(shard) is not int or not 0 <= shard < len(SHARDS):
        raise ValueError("Root pilot requires one reviewed shard")
    return SHARDS[shard]


def pilot_pieces(admitted: RootCaseAdmission, plan: RootPilotRun) -> tuple[tuple[str, ...], ...]:
    """Preserve the exact signed chunk boundaries for the complete generic core."""
    if (
        admitted.plan.platform != "darwin"
        or admitted.plan.runtime != plan.python_version
        or admitted.policy.sha256 != plan.policy_sha256
    ):
        raise ValueError("Root pilot requires the selected Darwin runtime and exact source-owned policy")
    pieces = groups(selection(admitted, "core"))
    if (len(pieces) != 18 or sum(map(len, pieces)) != 17_770
            or tuple(digest(list(piece)) for piece in pieces) != _CHUNK_SHA256
            or sorted(index for shard in SHARDS for index in shard) != list(range(len(pieces)))):
        raise ValueError("Root pilot shard registry differs from the full source-owned chunk inventory")
    return pieces


def _check_checkout(root: Path, plan: RootPilotRun, timeout: int) -> None:
    deadline = time.monotonic() + timeout
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1")
    checks = (
        (("rev-parse", "--verify", "HEAD"), plan.source_commit),
        (("rev-parse", "--verify", "HEAD^{tree}"), plan.source_tree),
        (
            (
                "status",
                "--porcelain=v1",
                "--untracked-files=all",
                "--ignore-submodules=none",
            ),
            "",
        ),
    )
    for command, expected in checks:
        remaining = math.floor(deadline - time.monotonic())
        if remaining < 1:
            raise TimeoutError("Root pilot checkout verification reached its deadline")
        result = run_with_policy(
            ("git", "-c", "core.fsmonitor=false", *command),
            cwd=root,
            env=env,
            policy=SubprocessPolicy(
                policy_id="root-chunk-pilot-checkout",
                source_path=__name__,
                timeout_seconds=min(remaining, 10),
                credential_free=True,
            ),
        )
        if (
            result.returncode != 0
            or result.original_returncode != 0
            or result.timed_out
            or result.custody_refused
            or result.command_error
            or result.stdout.strip() != expected
        ):
            raise ValueError("Root pilot requires its original clean Source checkout")


def _job(job_id: int) -> None:
    if type(job_id) is not int or job_id < 1:
        raise ValueError("Root pilot requires its expected hosted job identity")


def _fresh_directory(root: Path) -> Path:
    return evidence_directory(root, root / _DIRECTORY, fresh=True)


def produce_root_chunk_pilot(
    root: Path,
    *,
    census_bundle: object,
    plan: RootPilotRun,
    job_id: int,
    shard: int,
) -> dict[str, str]:
    """Observe one original shard in a fresh Darwin Root."""
    _job(job_id)
    indices = _shard(shard)
    if sys.platform != "darwin" or f"{sys.version_info.major}.{sys.version_info.minor}" != plan.python_version:
        raise ValueError("Root pilot requires its original selected Darwin interpreter")
    started = time.monotonic()
    started_ns = time.time_ns()
    budget = plan.budget(started_ns)
    root = root.resolve(strict=True)
    reader = SnapshotReader(root, operation_deadline=started + budget)
    _check_checkout(root, plan, budget)
    identity = _root_identity(root)
    admitted = admit_plan(reader, census_bundle)
    pieces = pilot_pieces(admitted, plan)
    # Preserve the original live-mode generic core invocation. The pilot supervisor removes credentials.
    mode = "live"
    if lane_blockers(admitted, "core", mode):
        raise ValueError("Root pilot refused incomplete original core prerequisites")
    available = min(plan.budget(time.time_ns()), budget - (time.monotonic() - started))
    if available <= 0:
        raise TimeoutError("Root pilot shared workflow deadline exhausted before Root lock")
    with project_output_lock(root, timeout=available):
        directory = _fresh_directory(root)
        census_binding = write(root, directory / "census-bundle.json", census_bundle, identity)
        spec = {
            "schema_version": LAUNCH_SCHEMA,
            "root": str(root),
            "root_identity": identity,
            "directory": directory.relative_to(root).as_posix(),
            "run_id": uuid.uuid4().hex,
            "nonce": uuid.uuid4().hex,
            "lane": "core",
            "mode": mode,
            "timeout_seconds": budget,
            "test_timeout_seconds": 120,
            "census_bundle_artifact": census_binding,
        }
        spec_binding = write(root, directory / "lane-spec.json", spec, identity)
        snapshot = _artifact(reader, spec_binding)
        records: list[dict[str, Any]] = []
        code = 0
        for index in indices:
            try:
                command = lane_command(root, snapshot, chunk=index)
                env = environment(admitted, "core", root, directory / f"chunk-{index:04d}", mode)
                if plan.budget(time.time_ns()) < math.floor(budget - (time.monotonic() - started)):
                    raise TimeoutError("Root pilot shared deadline moved before original chunk launch")
                outcome = _supervise(
                    root,
                    command,
                    env,
                    spec,
                    index,
                    pieces[index],
                    started,
                    credential_free=True,
                )
                code, record = _retain(root, snapshot, spec, outcome)
            except KeyboardInterrupt:
                code = 130
                break
            except TimeoutError:
                code = 124
                break
            except (OSError, ValueError, TypeError, KeyError, RuntimeError):
                code = 1
                break
            records.append(record)
            if code:
                break
        finished_ns = time.time_ns()
        elapsed = time.monotonic() - started
        if code != 130 and (elapsed >= budget or finished_ns >= plan.deadline_ns):
            code = 124
        return write(
            root,
            directory / "pilot.json",
            {
                "schema_version": _SCHEME,
                "role": _ROLE,
                "release_eligible": False,
                "plan_sha256": digest(asdict(plan)),
                "job_id": job_id,
                "shard": shard,
                "spec_artifact": spec_binding,
                "records": records,
                "started_ns": started_ns,
                "finished_ns": finished_ns,
                "duration_seconds": elapsed,
                "exit_code": code,
            },
            identity,
        )


def read_root_chunk_pilot(
    reader: SnapshotReader,
    binding: object,
    plan: RootPilotRun,
    *,
    job_id: int,
    shard: int,
) -> dict[str, Any]:
    """Independently replay local pilot evidence. Output is partial coverage only."""
    _job(job_id)
    indices = _shard(shard)
    snapshot = _artifact(reader, binding)
    row = _json(snapshot)
    if (
        snapshot.relative != (_DIRECTORY / "pilot.json").as_posix()
        or set(row)
        != {
            "schema_version",
            "role",
            "release_eligible",
            "plan_sha256",
            "job_id",
            "shard",
            "spec_artifact",
            "records",
            "started_ns",
            "finished_ns",
            "duration_seconds",
            "exit_code",
        }
        or row["schema_version"] != _SCHEME
        or row["role"] != _ROLE
        or row["release_eligible"] is not False
        or row["plan_sha256"] != digest(asdict(plan))
        or type(row["job_id"]) is not int
        or row["job_id"] != job_id
        or type(row["shard"]) is not int
        or row["shard"] != shard
        or not isinstance(row["records"], list)
        or len(row["records"]) != len(indices)
        or type(row["exit_code"]) is not int
        or row["exit_code"] != 0
        or type(row["started_ns"]) is not int
        or type(row["finished_ns"]) is not int
        or not plan.started_ns <= row["started_ns"] < row["finished_ns"] < plan.deadline_ns
    ):
        raise ValueError("Root pilot evidence failed its original job, outcome or shared deadline")
    spec_snapshot = _artifact(reader, row["spec_artifact"])
    spec, admitted = admission(reader, spec_snapshot)
    if (
        spec_snapshot.path.parent != snapshot.path.parent
        or spec["lane"] != "core"
        or spec["mode"] != "live"
        or spec["timeout_seconds"] != plan.budget(row["started_ns"])
        or spec["test_timeout_seconds"] != 120
        or not _within_deadline(row["duration_seconds"], spec["timeout_seconds"])
    ):
        raise ValueError("Root pilot has a substituted original chunk launch or time budget")
    _check_checkout(reader.root, plan, min(10, plan.budget(time.time_ns())))
    pieces = pilot_pieces(admitted, plan)
    measured = measurement(reader.root)
    context = prepare_chunk_readback(reader, spec_snapshot, spec, admitted)
    seen: set[str] = set()
    deliverables = RuntimeScope(reader.root, "root").deliverables_identity()
    chunks = []
    previous_finish = 0.0
    for index, record in zip(indices, row["records"], strict=True):
        plan.budget(time.time_ns())
        native = read_original_chunk(
            reader,
            context,
            record,
            index,
            pieces[index],
            measured,
            seen,
            duration=row["duration_seconds"],
            deliverables_identity=deliverables,
        )
        if native["launch_offset_seconds"] < previous_finish:
            raise ValueError("Root pilot violated its shard's original serial clock")
        previous_finish = native["finish_offset_seconds"]
        chunks.append(
            {
                "index": index,
                "cases": len(pieces[index]),
                "duration_seconds": native["duration_seconds"],
                "nodes_sha256": digest(list(pieces[index])),
            }
        )
    if not reader.unchanged():
        raise ValueError("Root pilot evidence changed during original readback")
    return {
        "role": _ROLE,
        "release_eligible": False,
        "shard": shard,
        "cases": sum(len(pieces[index]) for index in indices),
        "chunks": chunks,
        **_cohort_identity(admitted, pieces),
        "deliverables_identity": deliverables,
        "runtime": context.runtime,
        "coverage": report(measured),
    }


def _cohort_identity(admitted: RootCaseAdmission, pieces: tuple[tuple[str, ...], ...]) -> dict[str, Any]:
    units = [unit for unit in admitted_units(admitted) if admitted.plan.platform in unit.platforms]
    planned = {"core", *(unit for assignment in WHOLE_UNIT_ASSIGNMENTS for unit in assignment)}
    if {unit.id for unit in units} != planned or sum(map(len, WHOLE_UNIT_ASSIGNMENTS)) + 1 != len(planned):
        raise ValueError("Diagnostic partition differs from the full signed native unit roster")
    return {
        "full_selection_sha256": digest([digest(list(piece)) for piece in pieces]),
        "unit_roster_sha256": digest([
            {"unit": unit.id, "nodeids": list(unit.nodeids)} for unit in units
        ]),
        "source_identity": admitted.plan.source_identity,
        "policy_sha256": admitted.policy.sha256,
        "census_sha256": admitted.plan.census_sha256,
        "optional_external": optional_external_records(admitted.policy),
    }


def observe_whole_units(
    root: Path, *, census_bundle: object, plan: RootPilotRun, job_id: int, assignment: int,
) -> tuple[dict[str, str], int]:
    """Run and read whole original applicability units without partitioning their workers."""
    _job(job_id)
    if type(assignment) is not int or not 0 <= assignment < len(WHOLE_UNIT_ASSIGNMENTS):
        raise ValueError("Unreviewed whole-unit assignment")
    if sys.platform != "darwin" or f"{sys.version_info.major}.{sys.version_info.minor}" != plan.python_version:
        raise ValueError("Whole units require the original selected Darwin interpreter")
    root = root.resolve(strict=True)
    started_ns = time.time_ns()
    reader = SnapshotReader(root, operation_deadline=time.monotonic() + plan.budget(started_ns))
    _check_checkout(root, plan, plan.budget(time.time_ns()))
    identity = _root_identity(root)
    scope = RuntimeScope(root, "root")
    deliverables = scope.deliverables_identity()
    admitted = admit_plan(reader, census_bundle)
    pieces = pilot_pieces(admitted, plan)
    cohort = _cohort_identity(admitted, pieces)
    units = {unit.id: unit for unit in admitted_units(admitted)}
    directory = _fresh_directory(root)
    records = []
    exit_code = 0
    diagnostic = ""
    try:
        for unit_id in WHOLE_UNIT_ASSIGNMENTS[assignment]:
            unit = units[unit_id]
            blockers = lane_blockers(admitted, unit_id, "live")
            if blockers:
                records.append({"unit": unit_id, "exit_code": 75, "blockers": blockers})
                exit_code = 75
                break
            started = time.time_ns()
            unit_directory = directory / unit_id.replace(":", "-")
            bundle = produce_root_lane(
                root, unit_directory, census_bundle=census_bundle, lane=unit_id, mode="live",
                timeout_seconds=plan.budget(started), test_timeout_seconds=120,
            )
            completed = time.time_ns()
            code = bundle["exit_code"]
            record = {
                "unit": unit_id, "started_ns": started, "finished_ns": completed,
                "exit_code": code, "original_bundle": bundle,
            }
            records.append(record)
            if code != 0:
                exit_code = code
                break
            plan.budget(completed)
            actual = read_lane(reader, bundle)
            if actual["selected_nodes"] != list(unit.nodeids):
                raise ValueError("Original unit differs from its signed membership")
            record["verified_cases"] = len(actual["selected_nodes"])
            record["nodes_sha256"] = digest(actual["selected_nodes"])
            plan.budget(time.time_ns())
        _check_checkout(root, plan, plan.budget(time.time_ns()))
        if (not reader.unchanged() or scope.source_identity() != cohort["source_identity"]
                or scope.deliverables_identity() != deliverables or _root_identity(root) != identity):
            raise ValueError("Whole-unit Source or deliverables changed during the original observation")
    except KeyboardInterrupt:
        exit_code = 130
        diagnostic = "Original whole-unit work interrupted"
    except TimeoutError:
        exit_code = 130 if exit_code == 130 else 124
        diagnostic = "Shared diagnostic deadline exhausted"
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        if not exit_code:
            exit_code = 1
        diagnostic = str(error)
    finished_ns = time.time_ns()
    if finished_ns >= plan.deadline_ns and exit_code != 130:
        exit_code = 124
    binding = write(root, directory / "whole-units.json", {
        "schema_version": "template-darwin-root-whole-unit-pilot-v1",
        "role": "diagnostic-root-whole-units",
        "release_eligible": False,
        "plan": asdict(plan),
        "plan_sha256": digest(asdict(plan)),
        "job_id": job_id,
        "assignment": assignment,
        "started_ns": started_ns,
        "finished_ns": finished_ns,
        "exit_code": exit_code,
        "diagnostic": diagnostic,
        "deliverables_identity": deliverables,
        **cohort,
        "units": records,
    }, identity)
    return binding, exit_code
