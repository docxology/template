"""Portable native tool readback authenticated by live original launch custody.

Producer paths are labels. Retained DATA cannot mint NativeOriginalLaunch or
NativeReaderOperation; the caller supplies the independently held capability.
"""

from __future__ import annotations

import math
import stat
from collections import deque
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from infrastructure.core.bytecode_audit import MAX_EXECUTIONS
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_joint_source import (
    NativeOriginalLaunch,
    _original_launch_data,
    _reader_operation,
    _require_installed_sdk,
    _retained_sdk_data,
)
from infrastructure.reporting.native_full_worker_pdfium import _original_pdfium_data
from infrastructure.reporting.native_tool_process import (
    MAX_STREAM_BYTES,
    SCHEMA,
    STDIN_SCHEMA,
    LOADER_SCHEMA,
)
from infrastructure.reporting.native_tool_process_inputs import STREAM_OBSERVATION_SCHEMA
from infrastructure.reporting.release_readiness_snapshot import (
    ArtifactSnapshot,
    SnapshotReader,
    json_value_from_bytes,
)

_TOOL_MODULES = ("reporting/native_tool_process.py", "reporting/native_format_acceptance_checks.py")


def _binding(value: object, reader: SnapshotReader, *, allow_empty: bool = False) -> ArtifactSnapshot:
    if not isinstance(value, dict) or set(value) != {"path", "sha256"}:
        raise ValueError("native original tool requires an exact closed retained artifact binding")
    observed = reader.read(value["path"])
    if observed.sha256 != value["sha256"] or (not allow_empty and not observed.content):
        raise ValueError("native original tool retained artifact bytes differ")
    return observed


def _execution_links(document: object, directory: Path, deadline: float) -> Iterator[tuple[str, str]]:
    """Yield closed artifact links, leaving byte-sized payloads to their own closure readers."""
    stack: list[Iterator[Any]] = [iter((document,))]
    while stack:
        remaining(deadline)
        try:
            value = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        if isinstance(value, list):
            stack.append(iter(value))
        elif isinstance(value, dict):
            if value.keys() != {"path", "sha256"}:
                stack.append(iter(value.values()))
                continue
            relative, digest = value["path"], value["sha256"]
            if not isinstance(relative, str) or not isinstance(digest, str):
                raise ValueError("native execution has a malformed artifact binding")
            path = Path(relative)
            if not path.is_relative_to(directory):
                continue
            if path.as_posix() != relative or ".." in path.parts or "\\" in relative or "\0" in relative:
                raise ValueError("native execution has a noncanonical artifact path")
            yield relative, digest


def _original_graph_contains(
    selected: tuple[ArtifactSnapshot, ...],
    root: ArtifactSnapshot,
    reader: SnapshotReader,
    *,
    execution_sha256: str,
    deadline: float,
) -> None:
    """Prove each tool's membership from the externally pinned execution.

    Inspect direct links before descending into child receipts. The execution
    bound counts distinct retained artifacts, not scalars in plots or logs.
    Only edges in the original cell can lead to a tool in that cell.
    """
    if root.sha256 != execution_sha256:
        raise ValueError("native tool enclosing execution differs from external original custody")
    needed = {item.relative: item.sha256 for item in selected}
    if not needed:
        raise ValueError("native original execution needs at least one requested member")
    if len(needed) != len(selected):
        raise ValueError("native execution selection repeats an actual tool")
    directory = Path(root.relative).parent
    known = {root.relative: execution_sha256}
    pending = deque([root.relative])
    while pending:
        remaining(deadline)
        relative = pending.popleft()
        document = reader.read(relative)
        if document.sha256 != known[relative]:
            raise ValueError("native original execution artifact closure changed")
        value = document.json_object() if relative == root.relative else json_value_from_bytes(document.content)
        for path, digest in _execution_links(value, directory, deadline):
            if path not in known:
                if len(known) >= MAX_EXECUTIONS:
                    raise ValueError("native original tool retained membership exceeds its finite source bound")
                known[path] = digest
                if path.endswith(".json"):
                    pending.append(path)
            if known[path] != digest or (path in needed and needed[path] != digest):
                raise ValueError("native original execution artifact closure changed")
            needed.pop(path, None)
        if not needed:
            remaining(deadline)
            return
    raise ValueError("native tool is absent from externally authenticated original execution membership")


def _finite(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("native original tool clock value is not finite")
    return float(value)


def _stamp(value: object) -> float:
    if not isinstance(value, dict) or set(value) != {"utc", "monotonic"}:
        raise ValueError("native original tool lacks an ordered clock observation")
    number, utc = value["monotonic"], value["utc"]
    if type(number) not in (int, float) or not math.isfinite(number) or not isinstance(utc, str):
        raise ValueError("native original tool clock observation is invalid")
    moment = datetime.fromisoformat(utc)
    if moment.tzinfo is None or moment.utcoffset() != timezone.utc.utcoffset(moment):
        raise ValueError("native original tool lacks a genuine UTC timestamp label")
    return float(number)


def authenticate_original_native_artifact(
    binding: object,
    reader: SnapshotReader,
    *,
    run_id: str,
    required_sdk_modules: tuple[str, ...],
) -> dict[str, Any]:
    """Bind native event DATA to live external source/process/Code authority.

    This also serves tool-free inline native observers. None of the returned
    live objects is constructed from producer JSON; they came from the reader's
    independently admitted original custodian. Returned dictionaries remain DATA.
    """
    control = reader.native_control_operation
    if control is not None:
        from infrastructure.reporting.native_auxiliary_print_custody import (
            AuxiliaryPrintProducerOperation,
            AuxiliaryPrintReaderOperation,
        )
        from infrastructure.reporting.native_office_control_custody import (
            OfficeControlReaderOperation,
        )

        from infrastructure.reporting.native_crossref_replay import (
            CrossrefFilterReaderOperation,
        )

        from infrastructure.reporting.native_stage_child_custody import NativeStageChildReaderOperation
        from infrastructure.reporting.native_pitch_control_custody import PitchControlReaderOperation

        from infrastructure.reporting.native_office_nested_custody import OfficeNestedReaderOperation

        from infrastructure.reporting.native_print_child_custody import (
            BasicBrowserControlReaderOperation,
            FixtureControlReaderOperation,
            OfficeScientificControlReaderOperation,
            PrintControlReaderOperation,
            SemanticBrowserControlReaderOperation,
            SlideControlReaderOperation,
            WholePDFControlReaderOperation,
        )

        if not isinstance(
            control,
            (
                OfficeControlReaderOperation,
                CrossrefFilterReaderOperation,
                NativeStageChildReaderOperation,
                PitchControlReaderOperation,
                OfficeNestedReaderOperation,
                BasicBrowserControlReaderOperation,
                FixtureControlReaderOperation,
                OfficeScientificControlReaderOperation,
                PrintControlReaderOperation,
                SemanticBrowserControlReaderOperation,
                SlideControlReaderOperation,
                WholePDFControlReaderOperation,
                AuxiliaryPrintProducerOperation,
                AuxiliaryPrintReaderOperation,
            ),
        ) or (
            not isinstance(control, OfficeControlReaderOperation)
            and type(control)
            not in (
                CrossrefFilterReaderOperation,
                NativeStageChildReaderOperation,
                PitchControlReaderOperation,
                OfficeNestedReaderOperation,
                BasicBrowserControlReaderOperation,
                FixtureControlReaderOperation,
                OfficeScientificControlReaderOperation,
                PrintControlReaderOperation,
                SemanticBrowserControlReaderOperation,
                SlideControlReaderOperation,
                WholePDFControlReaderOperation,
                AuxiliaryPrintProducerOperation,
                AuxiliaryPrintReaderOperation,
            )
        ):
            raise ValueError("native control artifact requires its genuine typed original Source custodian")
        if not isinstance(binding, dict):
            raise ValueError("native original control artifact binding must be an exact mapping")
        return control.authenticate_artifact(binding, reader, run_id=run_id, required_sdk_modules=required_sdk_modules)
    return _authenticate_execution_artifacts(
        (binding,), reader, run_id=run_id, required_sdk_modules=required_sdk_modules
    )[0]


def _authenticate_execution_artifacts(
    bindings: tuple[object, ...],
    reader: SnapshotReader,
    *,
    run_id: str,
    required_sdk_modules: tuple[str, ...],
) -> tuple[dict[str, Any], ...]:
    """Verify one original's fixed retained DATA inside fresh opening and closing checks."""
    operation = _reader_operation(reader)
    remaining(operation.deadline)
    if reader.native_control_operation is not None or not 0 < len(bindings) <= MAX_EXECUTIONS:
        raise ValueError("native execution verification needs a bounded batch without a separate control owner")
    selected = tuple(_binding(binding, reader) for binding in bindings)
    original = None
    for event in selected:
        originals = [
            item
            for item in operation.originals.values()
            if item.run_id == run_id and Path(event.relative).is_relative_to(Path(item.specification_relative).parent)
        ]
        if len(originals) != 1 or not isinstance(originals[0], NativeOriginalLaunch):
            raise ValueError("native tool needs exactly one externally held original launch capability")
        if original is not None and originals[0] is not original:
            raise ValueError("native tool batch spans different original launches")
        original = originals[0]
    if original is None:
        raise ValueError("native tool lacks its externally held original launch")
    required_sdk_modules = tuple(required_sdk_modules)
    if any(
        type(name) is not str
        or Path(name).is_absolute()
        or ".." in Path(name).parts
        or not name.endswith(".py")
        or "\\" in name
        or "\0" in name
        for name in required_sdk_modules
    ):
        raise ValueError("original native SDK event requires canonical relative Source module names")
    context = operation.source
    _require_installed_sdk(context.bindings.expected_implementation_bytes)
    with (
        _original_pdfium_data(original.pdfium_provider) as pdfium,
        context._correspondence_guard(context.reference, reader.root, reader, operation.deadline),
    ):
        specification = reader.read(original.specification_relative)
        process = reader.read(original.process_relative)
        closure = reader.read(original.closure_relative)
        spec = specification.json_object()
        command, source = _original_launch_data(spec, specification, process, closure, reader, operation, pdfium)
        if tuple(command) != original.command:
            raise ValueError("native tool original selected SDK command differs")
        sdk, payloads = _retained_sdk_data(closure, spec, source, reader, operation, pdfium)
        selected_sdk = Path(source["selected_sdk"]["package_root"])
        expected_helpers = {str(selected_sdk / name) for name in required_sdk_modules}
        executed = {row["source_path"] for row in sdk["executions"] if row["runs"]}
        if not expected_helpers <= executed:
            raise ValueError("native tool lacks actual original admitted process-helper code execution")
        execution = reader.read(original.native_execution_relative)
        _original_graph_contains(
            selected, execution, reader, execution_sha256=original.native_execution_sha256, deadline=operation.deadline
        )
        original_process = process.json_object()
        _validate_enclosing_process(spec, original_process, execution.json_object(), reader)
        _require_installed_sdk(context.bindings.expected_implementation_bytes)
    if (
        reader.native_operation is not operation
        or operation.source is not context
        or reader.native_control_operation is not None
    ):
        raise ValueError("native tool reader changed during original execution checks")
    payloads.verify(reader, operation.deadline)
    return tuple(
        {
            "operation": operation,
            "original": original,
            "process": original_process,
            "closure": sdk,
            "source": source,
            "event": event,
        }
        for event in selected
    )


def _validate_enclosing_process(
    specification: dict[str, Any], original_process: dict[str, Any], native: dict[str, Any], reader: SnapshotReader
) -> None:
    from infrastructure.reporting.native_format_process_custody import (
        validate_native_worker_process,
    )

    validate_native_worker_process(
        specification,
        original_process,
        native,
        hosted_origin=reader.hosted_origin,
    )
    if (
        type(original_process.get("original_exit_code")) is not int
        or original_process["original_exit_code"] not in {0, 75}
        or original_process.get("exit_code") != original_process["original_exit_code"]
        or native.get("execution_exit_code") != original_process["original_exit_code"]
        or original_process.get("timed_out") is not False
        or original_process.get("custody_refused") is not False
    ):
        raise ValueError("native original event lacks its actual enclosing supervisor OS custody")


def validate_original_native_tool(
    binding: object,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    run_id: str,
    required_sdk_modules: tuple[str, ...] = _TOOL_MODULES,
) -> None:
    """Verify actual original PID, signed OS exit, raw streams and one-clock custody."""
    authority = authenticate_original_native_artifact(
        binding,
        reader,
        run_id=run_id,
        required_sdk_modules=required_sdk_modules,
    )
    _validate_original_event(authority, raw, reader)


def check_tool_batch(events: tuple[tuple[object, dict[str, Any]], ...]) -> None:
    """Check roster shape only. Each owner must still authenticate every event."""
    if type(events) is not tuple or not 0 < len(events) <= MAX_EXECUTIONS:
        raise ValueError("native tool verification needs a bounded nonempty batch")
    seen: set[str] = set()
    for binding, _ in events:
        if not isinstance(binding, dict) or not isinstance(binding.get("path"), str):
            raise ValueError("native tool selection needs retained artifact paths")
        if binding["path"] in seen:
            raise ValueError("native tool selection repeats an actual ToolAPI event")
        seen.add(binding["path"])


def validate_original_native_tools(
    events: tuple[tuple[object, dict[str, Any]], ...],
    reader: SnapshotReader,
    *,
    run_id: str,
    required_sdk_modules: tuple[str, ...] = _TOOL_MODULES,
) -> None:
    """Check each retained tool in order. Only one original's common evidence is shared."""
    check_tool_batch(events)
    control = reader.native_control_operation
    if control is not None:
        from infrastructure.reporting.native_print_child_custody import _SourceControlReaderOperation, _role

        if not isinstance(control, _SourceControlReaderOperation):
            for binding, raw in events:
                validate_original_native_tool(
                    binding, raw, reader, run_id=run_id, required_sdk_modules=required_sdk_modules
                )
                if reader.native_control_operation is not control:
                    raise ValueError("native tool control owner changed between original records")
            return
        _role(control)  # Only exact concrete control types, including Pitch.
        authorities = control._child_events(
            tuple(binding for binding, _ in events), reader, run_id=run_id, required_sdk_modules=required_sdk_modules
        )
    else:
        authorities = _authenticate_execution_artifacts(
            tuple(binding for binding, _ in events), reader, run_id=run_id, required_sdk_modules=required_sdk_modules
        )
    for authority, (_, raw) in zip(authorities, events, strict=True):
        _validate_original_event(authority, raw, reader)
        if reader.native_control_operation is not control:
            raise ValueError("native tool control owner changed between original records")


def _validate_original_event(
    authority: dict[str, Any], raw: dict[str, Any], reader: SnapshotReader
) -> dict[str, Any] | None:
    original = authority["original"]
    if authority["event"].json_object() != raw:
        raise ValueError("native tool bytes differ from the admitted original DATA observation")
    if raw.get("owner_pid") != authority["process"].get("pid"):
        raise ValueError("native tool owner differs from its actual enclosing original child PID")
    lifecycle = _validate_tool_data(
        raw,
        reader,
        original_deadline=original.original_deadline,
        original_completion=original.observed_completion,
    )
    remaining(authority["operation"].deadline)
    return lifecycle


def validate_native_tool_data(
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    original_deadline: float,
    original_completion: float,
) -> None:
    """A DATA predicate only; callers separately require live original authority.

    The outer authenticated function obtains both observations from its actual
    external custodian, never the DATA being checked. This leaf cannot approve
    a native/source/portable gate.
    """
    _validate_tool_data(
        raw,
        reader,
        original_deadline=original_deadline,
        original_completion=original_completion,
    )


def _validate_tool_data(
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    original_deadline: float,
    original_completion: float,
) -> dict[str, Any] | None:
    """Return the reconstructed loader record only for an instrumented tool."""
    native_file = _binding(raw.get("native_process_artifact"), reader)
    native = native_file.json_object()
    # The tool wrapper binds its exact original process and raw binary streams.
    if (
        native.get("schema_version") not in {SCHEMA, STDIN_SCHEMA, LOADER_SCHEMA}
        or native.get("pid") != raw.get("pid")
        or type(native.get("pid")) is not int
        or native["pid"] <= 0
        or native.get("owner_pid") != raw.get("owner_pid")
        or type(native.get("owner_pid")) is not int
        or native["owner_pid"] <= 0
        or native["owner_pid"] == native["pid"]
        or native.get("command") != raw.get("command")
        or type(native.get("original_exit_code")) is not int
        or native["original_exit_code"] != raw.get("original_exit_code")
        or native.get("accepted") is not True
        or native.get("timed_out") is not False
        or native.get("diagnostics") != []
        or native.get("executable_observation_before") != raw.get("executable_observation_before")
        or native.get("executable_observation_after") != raw.get("executable_observation_after")
    ):
        raise ValueError("native tool lacks its actual original PID/OS/executable observations")
    stdin_keys = {"stdin_input_before", "stdin_input_after"}
    if native["schema_version"] == LOADER_SCHEMA and type(native.get("loader_stdin")) is not bool:
        raise ValueError("loader native process must explicitly bind its original stdin mode")
    if (
        native["schema_version"] == SCHEMA
        or native["schema_version"] == LOADER_SCHEMA
        and native["loader_stdin"] is False
    ):
        if stdin_keys & set(native):
            raise ValueError("ordinary DEVNULL native process cannot claim a stdin witness")
    else:
        before, after = (
            native.get("stdin_input_before"),
            native.get("stdin_input_after"),
        )
        if (
            not isinstance(before, dict)
            or set(before) != {"path", "sha256", "bytes", "identity"}
            or before != after
            or type(before["bytes"]) is not int
            or not 0 < before["bytes"] <= MAX_STREAM_BYTES
        ):
            raise ValueError("native original stdin descriptor/body witness differs")
        identity = before["identity"]
        if (
            not isinstance(before["path"], str)
            or not Path(before["path"]).is_absolute()
            or Path(before["path"]).parent != Path(native["cwd"])
            or not isinstance(identity, dict)
            or set(identity) != {"device", "inode", "mode", "size", "mtime_ns", "ctime_ns", "links"}
            or any(type(value) is not int or value < 0 for value in identity.values())
            or not stat.S_ISREG(identity["mode"])
            or identity["size"] != before["bytes"]
            or identity["links"] < 1
        ):
            raise ValueError("native original stdin physical identity/private input label differs")
        inputs = raw.get("input_observations_before")
        if not isinstance(inputs, list) or raw.get("input_observations_after") != inputs:
            raise ValueError("stdin native tool requires unchanged original CitationToolAPI inputs")
        matches = [row for row in inputs if row.get("path") == before["path"]]
        if not matches or any(
            row.get("sha256") != before["sha256"] or row.get("bytes") != before["bytes"] for row in matches
        ):
            raise ValueError("native stdin differs from the actual source-owned frozen tool input")
        copies = [row for row in raw.get("consumed_input_artifacts", []) if row.get("observation") in matches]
        if len(copies) != 1:
            raise ValueError("native stdin requires one exact independently retained consumed copy")
        consumed = _binding(copies[0]["artifact"], reader)
        if consumed.sha256 != before["sha256"] or len(consumed.content) != before["bytes"]:
            raise ValueError("native original stdin bytes differ from their authenticated consumed copy")
    from infrastructure.reporting.native_environment_custody import validate_native_environment

    validate_native_environment(native, raw, reader)
    deadline = _finite(raw.get("original_deadline_monotonic"))
    caller = _finite(raw.get("caller_deadline_monotonic"))
    if native.get("original_deadline_monotonic") != deadline or not deadline <= caller <= original_deadline:
        raise ValueError("native tool deadline differs from its original externally held operation")
    cleanup = native.get("cleanup")
    if (
        not isinstance(cleanup, dict)
        or type(cleanup.get("guardian_pid")) is not int
        or cleanup["guardian_pid"] <= 0
        or cleanup["guardian_pid"] in {native["pid"], native["owner_pid"]}
        or cleanup.get("guardian_original_exit_code") != 0
        or type(cleanup.get("guardian_original_exit_code")) is not int
        or cleanup.get("guardian_armed") is not True
        or cleanup.get("guardian_finished") is not True
        or cleanup.get("root_reaped") is not True
        or cleanup.get("final_token_sweep_matched_pids") != []
    ):
        raise ValueError("native original tool guardian/cleanup custody is incomplete")
    stamps = [
        _stamp(native.get("operation_begin")),
        _stamp(native.get("launch_begin")),
        _stamp(native.get("launch_returned")),
        _stamp(native.get("root_reaped")),
        _stamp(cleanup.get("begin")),
        _stamp(cleanup.get("end")),
        _stamp(native.get("operation_end")),
    ]
    if stamps != sorted(stamps) or not stamps[-1] < deadline or stamps[-1] > original_completion:
        raise ValueError("native original tool ordered observations exceeded original supervisor custody")
    if "live_interaction" in native:
        interaction = native["live_interaction"]
        if (
            not isinstance(interaction, dict)
            or set(interaction) != {"begin", "end", "completed"}
            or interaction["completed"] is not True
            or not stamps[2] <= _stamp(interaction["begin"]) <= _stamp(interaction["end"]) <= stamps[3]
        ):
            raise ValueError("native interaction did not finish inside its actual original process clock")
    identity = raw.get("executable_identity_before")
    if (
        not isinstance(identity, dict)
        or set(identity) != {"device", "inode", "mode", "size", "mtime_ns", "ctime_ns", "links"}
        or any(type(value) is not int or value < 0 for value in identity.values())
        or not stat.S_ISREG(identity["mode"])
        or identity != raw.get("executable_identity_after")
        or identity != native.get("executable_identity_before")
        or identity != native.get("executable_identity_after")
    ):
        raise ValueError("native original executable physical identity changed")
    nomination = native.get("nomination")
    before_nomination = native.get("nominated_identity_before")
    if (
        not isinstance(nomination, dict)
        or not isinstance(before_nomination, dict)
        or set(before_nomination)
        != {
            "device",
            "inode",
            "mode",
            "size",
            "mtime_ns",
            "ctime_ns",
            "links",
            "symlink_target",
        }
        or any(
            type(before_nomination[key]) is not int or before_nomination[key] < 0
            for key in before_nomination
            if key != "symlink_target"
        )
        or before_nomination != native.get("nominated_identity_after")
        or nomination.get("resolved_path") != raw["executable"]
        or native.get("nominated_command") != [nomination.get("path"), *raw["command"][1:]]
        or type(native.get("launcher_preserved")) is not bool
        or raw["command"][0] != (nomination.get("path") if native["launcher_preserved"] else raw["executable"])
        or (stat.S_ISLNK(before_nomination["mode"]) != isinstance(before_nomination["symlink_target"], str))
    ):
        raise ValueError("native original nomination or selected Python launcher custody differs")
    total = 0
    for channel in ("stdout", "stderr"):
        retained = raw.get(f"raw_{channel}")
        original_stream = native.get(f"raw_{channel}")
        if not isinstance(retained, dict) or set(retained) != {
            "path",
            "sha256",
            "bytes",
        }:
            raise ValueError("native original tool raw binary stream binding is incomplete")
        observed = reader.read(retained["path"])
        if (
            not isinstance(original_stream, dict)
            or set(original_stream) != {"schema_version", "path", "sha256", "bytes"}
            or original_stream["schema_version"] != STREAM_OBSERVATION_SCHEMA
            or type(retained["bytes"]) is not int
            or retained["bytes"] < 0
            or observed.sha256 != retained["sha256"]
            or len(observed.content) != retained["bytes"]
            or original_stream["sha256"] != observed.sha256
            or original_stream["bytes"] != len(observed.content)
            or observed.path.parent != native_file.path.parent
            or Path(original_stream["path"]).name != observed.path.name
            or native.get(f"{channel}_preview_truncated") is not False
            or raw.get(channel) != observed.content.decode("utf-8", errors="replace")
            or native.get(channel) != raw[channel]
        ):
            raise ValueError("native original tool raw bytes/text differ from retained custody")
        total += len(observed.content)
    if total > MAX_STREAM_BYTES or not reader.unchanged():
        raise ValueError("native original tool stream byte bound or current retained custody differs")

    if native["schema_version"] == LOADER_SCHEMA:
        from infrastructure.reporting.native_loader_replay import validate_native_loader_data

        return validate_native_loader_data(
            native,
            reader,
            original_deadline=original_deadline,
            original_completion=original_completion,
        )
    if {"loader_lifecycle", "loader_stdin", "library_descriptor"} & set(native):
        raise ValueError("ordinary native tool cannot claim loader callback custody")
    return None
