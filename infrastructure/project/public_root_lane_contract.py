"""Exact Root v2 lane admission and source-owned pytest invocations."""

from __future__ import annotations

import os
import hashlib
import json
import sys
from itertools import groupby
from pathlib import Path
from typing import Any

from infrastructure.core.execution_boundary import build_bounded_env
from infrastructure.core.execution_policy import apply_execution_policy
from infrastructure.core.files.secure_write import atomic_write_text_confined
from infrastructure.core.testing.ci_module_durations import load_module_durations
from infrastructure.project.public_acceptance_evidence import bootstrap_command, cell_environment, evidence_directory
from infrastructure.project.public_root_case_admission import (
    PINNED_MODEL_ENVIRONMENT_KEY,
    RootCaseAdmission,
    admit_plan,
)
from infrastructure.project.public_root_case_units import RootCaseUnit, admitted_units
from infrastructure.project.public_root_case_contract import ROOT_MAX_BUDGET_SECONDS, _artifact, _json, _root_identity
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

LAUNCH_SCHEMA = "template-root-lane-launch-v3"
COORDINATOR_SCHEMA = "template-root-lane-coordinator-v2"
COORDINATOR_PROCESS_SCHEMA = "template-root-lane-coordinator-process-v2"
CHUNK_SCHEMA = "template-root-lane-chunk-v2"
LANE_SCHEMA = "template-root-lane-result-v3"
PROCESS_SCHEMA = "template-root-lane-native-process-v3"
ROOT_DURATIONS = Path("infrastructure/config/root-module-durations.json")
CORE_WORKERS = 4
# Planning estimates only. Neither the actual lane clock nor case timers derive
# from these weights. The lightest thousand-case batches took roughly 4–6 min.
CORE_CHUNK_SECONDS = 15 * 60
ESTIMATED_CASE_SECONDS = 0.3


def write(root: Path, path: Path, payload: object, identity: list[int]) -> dict[str, str]:
    """Hold every lane write to the originally admitted physical Root directory."""
    if len(identity) != 2 or any(type(value) is not int for value in identity):
        raise ValueError("Root lane write requires the original physical directory identity")
    target = evidence_directory(root, path.parent) / path.name
    from infrastructure.project.public_root_leaf_encoding import encode_observations

    stored = encode_observations(path.name, payload)
    text = json.dumps(stored, indent=2, sort_keys=True, allow_nan=False) + "\n"
    atomic_write_text_confined(root, target, text, expected_root_identity=(identity[0], identity[1]))
    return {"path": target.relative_to(root).as_posix(), "sha256": hashlib.sha256(text.encode()).hexdigest()}


def selection(admitted: RootCaseAdmission, unit_id: str) -> RootCaseUnit:
    """Resolve an exact source-required applicability unit, never filter a caller subset."""
    selected = next((unit for unit in admitted_units(admitted) if unit.id == unit_id), None)
    if selected is None:
        raise ValueError("Root execution requires an exact nonempty source-required applicability unit")
    return selected


def _external_chunks(nodes: tuple[str, ...], root: Path | None) -> tuple[tuple[str, ...], ...]:
    """Balance two waves of external fixtures without reordering the census."""
    size = min(100, (len(nodes) + 3) // 4)
    durations = load_module_durations(root, ROOT_DURATIONS) if root is not None else {}
    modules = [(path, tuple(cases)) for path, cases in groupby(nodes, key=lambda node: node.partition("::")[0])]
    names = {path for path, _ in modules}
    if len(names) != len(modules) or not names <= durations.keys():
        return tuple(nodes[i : i + size] for i in range(0, len(nodes), size))

    target = sum(durations[path] / 4 for path, _ in modules)
    if not 0 < target < float("inf"):
        raise ValueError("Root external fixture scheduling requires a finite positive duration")
    chunks: list[tuple[str, ...]] = []
    current: tuple[str, ...] = ()
    cost = 0.0
    for path, module in modules:
        # Split a dominant module into similarly sized pieces. Pack light
        # neighboring modules together to avoid extra full pytest startups.
        count = min(len(module), max(1, round(durations[path] / target)))
        width = min(100, (len(module) + count - 1) // count)
        for offset in range(0, len(module), width):
            piece = module[offset : offset + width]
            weight = durations[path] * len(piece) / len(module)
            if current and (cost + weight > target or len(current) + len(piece) > 100):
                chunks.append(current)
                current, cost = (), 0.0
            current += piece
            cost += weight
    return (*chunks, current)


def chunk_plan(
    unit: RootCaseUnit, *, root: Path | None = None, core_worker_limit: int = CORE_WORKERS
) -> tuple[int, tuple[tuple[str, ...], ...]]:
    """Resolve the same ordered, source-bound chunks on the worker and reader.

    Root observations take precedence. Use existing CI estimates for modules
    that the interrupted Root runs never reached. Estimates affect only
    chunk boundaries. They never select a case or set a deadline.
    """
    if type(core_worker_limit) is not int or not 1 <= core_worker_limit <= CORE_WORKERS:
        raise ValueError("Root core worker limit is outside its source-owned bound")
    nodes = unit.nodeids
    if not nodes or len(set(nodes)) != len(nodes):
        raise ValueError("Root lane execution requires a nonempty unique exact case set")
    if unit.lane == "core":
        size = 1000
        if len(nodes) > size:
            seconds: dict[str, float] = {}
            if root is not None:
                seconds = load_module_durations(root)
                seconds.update(load_module_durations(root, ROOT_DURATIONS))
            # Never overlap a module's fixtures with another copy of that module.
            # If the policy order interleaves modules or a module itself exceeds
            # the receipt ceiling, retain the original serial partition.
            seen: set[str] = set()
            chunks: list[tuple[str, ...]] = []
            current: list[str] = []
            cost = 0.0
            for path, members in groupby(nodes, key=lambda node: node.partition("::")[0]):
                module = tuple(members)
                if not path.endswith(".py") or path in seen or len(module) > size:
                    break
                seen.add(path)
                weight = max(seconds.get(path, 0.0), len(module) * ESTIMATED_CASE_SECONDS)
                if current and (len(current) + len(module) > size or cost + weight > CORE_CHUNK_SECONDS):
                    chunks.append(tuple(current))
                    current.clear()
                    cost = 0.0
                current.extend(module)
                cost += weight
            else:
                chunks.append(tuple(current))
                return min(core_worker_limit, len(chunks)), tuple(chunks)
    elif unit.lane == "external-fixture" and len(nodes) > 1:
        return 2, _external_chunks(nodes, root)
    else:
        size = 100
    return 1, tuple(nodes[i : i + size] for i in range(0, len(nodes), size))


def chunk_workers(unit: RootCaseUnit, *, root: Path | None = None) -> int:
    return chunk_plan(unit, root=root)[0]


def groups(unit: RootCaseUnit, *, root: Path | None = None) -> tuple[tuple[str, ...], ...]:
    return chunk_plan(unit, root=root)[1]


def lane_command(
    root: Path, spec: ArtifactSnapshot, *, chunk: int | None = None, origin: Any = None
) -> tuple[str, ...]:
    arguments = ["--root", str(root), "--spec", str(spec.path), "--spec-sha256", spec.sha256]
    if chunk is not None:
        arguments.extend(["--chunk", str(chunk)])
    if origin:
        return tuple(origin.bootstrap(root, "infrastructure.project.public_root_lane_worker", *arguments))
    return bootstrap_command(Path(sys.executable), root, "infrastructure.project.public_root_lane_worker", *arguments)


def arguments(root: Path, directory: Path, nodes: tuple[str, ...], timeout: int) -> list[str]:
    return [
        "-c",
        str(root / "pyproject.toml"),
        "--rootdir",
        str(root),
        "--confcutdir",
        str(root),
        "-o",
        "addopts=",
        "--import-mode=importlib",
        "--assert=plain",
        "--strict-markers",
        "-p",
        "no:cacheprovider",
        "--timeout=" + str(timeout),
        "--timeout-method=signal",
        "--timeout-disable-debugger-detection",
        "--benchmark-storage=" + str(directory / "benchmarks"),
        "-q",
        "--tb=short",
        "--durations=25",
        *nodes,
    ]


def prepared_model_environment(env: dict[str, str]) -> dict[str, str]:
    """Keep Root acceptance on prepared models after every prerequisite overlay.

    Root lanes never acquire local models: the pin is applied last, so neither a
    caller value (unset or ``0``) nor a declared prerequisite overlay can enable a
    model download. Missing declared preparation still blocks before execution.
    """
    return dict(env, **{PINNED_MODEL_ENVIRONMENT_KEY: "1"})


def environment(admission: RootCaseAdmission, lane_id: str, root: Path, directory: Path, mode: str) -> dict[str, str]:
    env = build_bounded_env(cell_environment(Path(sys.executable), directory, repo_root=root))
    env = apply_execution_policy(env, root, mode=mode)
    selected = selection(admission, lane_id)
    if mode == "live":
        for prerequisite in admission.prerequisites:
            if prerequisite.id in selected.obligations:
                for key in prerequisite.environment_keys:
                    if key in os.environ:
                        env[key] = os.environ[key]
    # Propagate only the actual coordinator's acquired lock identity.
    env.update({key: value for key, value in os.environ.items() if key.startswith("TEMPLATE_PROJECT_LOCK_")})
    return prepared_model_environment(env)


def lane_spec(reader: SnapshotReader, snapshot: ArtifactSnapshot, *, origin: Any = None) -> dict[str, Any]:
    """Check the launch shape, physical identity and location before reading its process."""
    spec = _json(snapshot)
    if (
        set(spec)
        != {
            "schema_version",
            "root",
            "directory",
            "run_id",
            "nonce",
            "lane",
            "mode",
            "core_worker_limit",
            "timeout_seconds",
            "test_timeout_seconds",
            "census_bundle_artifact",
            "root_identity",
        }
        or spec["schema_version"] != LAUNCH_SCHEMA
        or spec["root"] != str(origin.root if origin else reader.root)
        or not isinstance(spec["root_identity"], list)
        or len(spec["root_identity"]) != 2
        or any(type(value) is not int for value in spec["root_identity"])
        or spec["root_identity"] != (origin.identity if origin else _root_identity(reader.root))
        or not isinstance(spec["mode"], str)
        or not isinstance(spec["lane"], str)
        or spec["mode"] not in {"core", "live"}
        or type(spec["core_worker_limit"]) is not int
        or not 1 <= spec["core_worker_limit"] <= CORE_WORKERS
        or any(
            type(spec[key]) is not int or not 1 <= spec[key] <= ROOT_MAX_BUDGET_SECONDS
            for key in ("timeout_seconds", "test_timeout_seconds")
        )
    ):
        raise ValueError("Root lane launch differs from its immutable source-owned contract")
    for key in ("run_id", "nonce"):
        if (
            not isinstance(spec[key], str)
            or len(spec[key]) != 32
            or any(char not in "0123456789abcdef" for char in spec[key])
        ):
            raise ValueError("Root lane identities must be original fresh run/nonce tokens")
    if not isinstance(spec["directory"], str):
        raise ValueError("Root lane directory must be an exact public evidence path")
    directory = evidence_directory(reader.root, reader.root / spec["directory"])
    if snapshot.path != directory / "lane-spec.json":
        raise ValueError("Root lane specification is outside its original run directory")
    return spec


def admission(
    reader: SnapshotReader, snapshot: ArtifactSnapshot, *, origin: Any = None
) -> tuple[dict[str, Any], RootCaseAdmission]:
    spec = lane_spec(reader, snapshot, origin=origin)
    bundle = _json(_artifact(reader, spec["census_bundle_artifact"]))
    admitted = admit_plan(reader, bundle, origin=origin)
    selection(admitted, spec["lane"])
    return spec, admitted
