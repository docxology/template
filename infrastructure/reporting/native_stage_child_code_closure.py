"""Fixed complete Source stage-child Code/cache closure, granting no authority."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.bytecode_audit import MAX_EXECUTIONS, canonical_code
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_office_cache_structure import verify_office_execution_cache
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.native_source_provider_bootstrap import stage_bytecode_prefix
from infrastructure.reporting.native_stage_child_contracts import audit_roots
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_stage_payloads import StagePayloadReader


def _stage_bundle(
    selected: ArtifactSnapshot, raw: dict[str, Any], reader: SnapshotReader, *, deadline: float
) -> tuple[StagePayloadReader, ArtifactSnapshot]:
    """Open only the fixed sibling of the bound stage receipt, under the original clock."""
    from infrastructure.reporting.native_stage_payloads import (
        STAGE_CLOSURE_SCHEMA,
        STAGE_PAYLOAD_FILE,
        StagePayloadReader,
    )

    if (
        set(raw)
        != {
            "schema_version",
            "status",
            "worker_outcome",
            "native_os_exit_authority",
            "selected_sdk_package_root",
            "original_operation_deadline",
            "hook_sha256",
            "implementation_input",
            "executions",
            "errors",
            "prefix",
            "source_roots",
            "runtime",
            "raw_hook",
            "implementation_bytes",
            "payload_bundle",
            "retained_payload_bytes",
        }
        or raw.get("schema_version") != STAGE_CLOSURE_SCHEMA
        or raw.get("status") != "pass"
        or raw.get("errors") != []
        or not isinstance(raw.get("source_roots"), list)
        or not raw["source_roots"]
        or not isinstance(raw["source_roots"][0], str)
        or raw["source_roots"][0] != raw.get("selected_sdk_package_root")
        or raw.get("native_os_exit_authority") != "original external process guardian only"
        or selected.path.name != "receipt.json"
        or not isinstance(raw.get("executions"), list)
        or len(raw["executions"]) > MAX_EXECUTIONS
    ):
        raise ValueError("native stage child lacks its exact complete Source/Code/preimport closure")
    remaining(deadline)
    body = reader.read((selected.path.parent / STAGE_PAYLOAD_FILE).relative_to(reader.root).as_posix())
    bundle = StagePayloadReader(
        body.content,
        raw.get("payload_bundle"),
        raw.get("retained_payload_bytes"),
        len(selected.content),
        deadline=deadline,
    )
    return bundle, body


def _stage_closure(
    source: NativeSourceContext,
    spec: dict[str, Any],
    selected_binding: dict[str, str],
    reader: SnapshotReader,
    *,
    deadline: float,
    worker_code: int,
) -> dict[str, Any]:
    """Reconstruct every retained actual Code/cache body under all four roots."""
    from infrastructure.reporting.native_code_runtime import validate_native_code_runtime
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_stage_payloads import STAGE_PAYLOAD_FILE

    selected = _file(selected_binding, reader)
    raw = selected.json_object()
    sdk = Path(spec["source"]["selected_sdk"]["package_root"])
    mirror = Path(spec["source"]["current_mirror"]["root"])
    roots = audit_roots(mirror, sdk, spec["scope"])
    expected = json.loads(source.bindings.expected_implementation_bytes)["files"]
    code = {
        str(sdk / name.removeprefix("infrastructure/")): digest
        for name, digest in expected.items()
        if name.startswith("infrastructure/") and name.endswith(".py")
    }
    lanes = ("scripts/", f"projects/{spec['scope']}/src/", f"projects/{spec['scope']}/scripts/")
    for name, kind, _ in source.source_records:
        if kind == "file" and name.startswith(lanes) and name.endswith(".py"):
            actual = source.current_source_reader.read(name)
            if actual.content != source.reference.read(name):
                raise ValueError("native stage closure Source differs from independently held original")
            code[str(mirror / name)] = actual.sha256
    if (
        raw.get("original_operation_deadline") != spec["deadline_monotonic"]
        or raw.get("source_roots") != [str(path) for path in roots]
        or raw.get("selected_sdk_package_root") != str(sdk)
        or raw.get("prefix") != str(stage_bytecode_prefix(mirror, mirror / spec["directory"]))
        or selected.path != reader.root / spec["directory"] / "closure/receipt.json"
    ):
        raise ValueError("native stage child lacks its exact complete Source/Code/preimport closure")
    validate_native_code_runtime(raw.get("runtime"))
    bundle, _ = _stage_bundle(selected, raw, reader, deadline=deadline)
    count = 0
    seen: set[str] = set()
    hook, implementation = bundle.read(raw["raw_hook"]), bundle.read(raw["implementation_bytes"])
    if (
        hashlib.sha256(hook).hexdigest() != code[str(sdk / "core/bytecode_audit.py")]
        or raw.get("hook_sha256") != hashlib.sha256(hook).hexdigest()
        or hashlib.sha256(implementation).hexdigest() != spec["implementation"]["sha256"]
        or raw["implementation_input"]
        != {"path": str(mirror / spec["implementation"]["path"]), "sha256": spec["implementation"]["sha256"]}
        or json.loads(implementation)["files"] != expected
    ):
        raise ValueError("native stage actual audit hook/SDK implementation differs from admitted Source")
    prefix = Path(raw["prefix"])
    for row in raw["executions"]:
        remaining(deadline)
        if (
            not isinstance(row, dict)
            or set(row) != {"source_path", "source", "runs"}
            or row["source_path"] in seen
            or not isinstance(row["runs"], list)
            or not row["runs"]
        ):
            raise ValueError("native stage actual Code execution row differs or repeats")
        filename = row["source_path"]
        seen.add(filename)
        held = bundle.read(row["source"])
        if code.get(filename) != hashlib.sha256(held).hexdigest():
            raise ValueError("native stage child executed unadmitted SDK/root/project Source")
        compiled = compile(held, filename, "exec", dont_inherit=True, optimize=sys.flags.optimize)
        for execution in row["runs"]:
            count += 1
            if (
                not isinstance(execution, dict)
                or set(execution) != {"executed_code", "cache"}
                or count > MAX_EXECUTIONS
                or bundle.read(execution["executed_code"]) != canonical_code(compiled)
            ):
                raise ValueError("native stage child actual executable Code differs from admitted Source")
            if execution["cache"] is not None:
                cached = execution["cache"]
                if not isinstance(cached, dict) or set(cached) != {"original_path", "execution_sha256", "bytes"}:
                    raise ValueError("native stage actual cache observation fields differ")
                verify_office_execution_cache(
                    bundle.read(cached["bytes"]),
                    compiled,
                    original_path=cached["original_path"],
                    prefix=prefix,
                    execution_sha256=cached["execution_sha256"],
                    deadline=deadline,
                )
    bundle.finish()
    required = {
        str(sdk / "reporting/native_stage_payloads.py"),
        str(sdk / "reporting/native_stage_child_worker.py"),
        str(sdk / "core/pipeline/stage_worker.py"),
        str(sdk / "reporting/native_source_external_admission.py"),
        str(mirror / spec["script"]["path"]),
    }
    if not required <= seen or raw["worker_outcome"] != {
        "kind": "raised",
        "class": "SystemExit",
        "module": "builtins",
        "system_exit_code": worker_code,
    }:
        raise ValueError("native stage child lacks actual fixed role/script executions and unchanged worker intent")
    if {path.name for path in selected.path.parent.iterdir()} != {"receipt.json", STAGE_PAYLOAD_FILE}:
        raise ValueError("native stage actual closure has missing, duplicate or unbound payload files")
    remaining(deadline)
    return raw


def _selected_sdk_row(
    closure: dict[str, Any], bundle: StagePayloadReader, nominated: str, expected: bytes, *, deadline: float
) -> dict[str, Any] | None:
    """Reopen the actual source frame without letting the receipt choose a seek position."""
    bundle.read(closure["raw_hook"])
    bundle.read(closure["implementation_bytes"])
    found: dict[str, Any] | None = None
    count = 0
    for row in closure["executions"]:
        remaining(deadline)
        if (
            not isinstance(row, dict)
            or set(row) != {"source_path", "source", "runs"}
            or not isinstance(row["runs"], list)
            or not row["runs"]
        ):
            raise ValueError("native stage SDK execution has no recorded runs")
        selected = row["source_path"] == nominated
        if selected:
            record = row["source"]
            if not isinstance(record, dict) or type(record.get("bytes")) is not int or record["bytes"] > 1024 * 1024:
                raise ValueError("selected stage SDK source exceeds its 1 MiB limit")
        held = bundle.read(row["source"])
        if selected:
            if found is not None or held != expected:
                raise ValueError("selected stage SDK source repeats or differs from admitted Source")
            found = row
        for execution in row["runs"]:
            count += 1
            if (
                count > MAX_EXECUTIONS
                or not isinstance(execution, dict)
                or set(execution) != {"executed_code", "cache"}
            ):
                raise ValueError("native stage SDK execution differs from its original roster")
            bundle.read(execution["executed_code"])
            cached = execution["cache"]
            if cached is not None:
                if not isinstance(cached, dict) or set(cached) != {"original_path", "execution_sha256", "bytes"}:
                    raise ValueError("native stage SDK execution cache fields differ")
                bundle.read(cached["bytes"])
    bundle.finish()
    return found


def stage_sdk_execution(
    reader: SnapshotReader, binding: dict[str, str], module: str, expected: bytes, *, deadline: float
) -> dict[str, Any] | None:
    """Project an SDK execution from an already authenticated stage for the Code joins."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    remaining(deadline)
    snapshot = _file(binding, reader)
    closure = snapshot.json_object()
    bundle, body = _stage_bundle(snapshot, closure, reader, deadline=deadline)
    nominated = str(Path(closure["source_roots"][0]) / module)
    row = _selected_sdk_row(closure, bundle, nominated, expected, deadline=deadline)
    if row is None:
        return None
    return {
        "closure": binding,
        "execution": row,
        "held_source": {
            "bundle": {"path": body.relative, "sha256": body.sha256, "bytes": len(body.content)},
            **row["source"],
        },
    }
