"""Provider archive readback through the genuine renderer→Crossref role.

This retains all Source pin/member/physical identity predicates. It admits the
archive only from the actual Source-closed filter specification; it cannot be
selected from a free binding or a direct Stage tool-roster shortcut.
"""

from __future__ import annotations

import platform
from typing import TYPE_CHECKING, Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_crossref_replay import CrossrefFilterReaderOperation


def replay_stage_crossref_provider_archive(
    control: CrossrefFilterReaderOperation,
    binding: dict[str, str],
    tool_binding: dict[str, str],
    tool_reader: SnapshotReader,
) -> dict[str, Any]:
    return _stage_crossref_archive(control, binding, tool_binding, tool_reader, child=None)


def _stage_crossref_archive(
    control: CrossrefFilterReaderOperation,
    binding: dict[str, str],
    tool_binding: dict[str, str],
    tool_reader: SnapshotReader,
    *,
    child: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compare the pinned archive with this leg's authenticated child executable."""
    from infrastructure.reporting.native_crossref_archive import _archive_data
    from infrastructure.reporting.native_crossref_replay import CrossrefFilterReaderOperation
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_format_joint_source import require_native_operation
    from infrastructure.reporting.native_stage_child_custody import NativeStageChildReaderOperation
    from infrastructure.reporting.native_stage_loader_replay import require_current_stage_reader

    stage = getattr(control, "_renderer_stage_owner", None)
    if (
        type(control) is not CrossrefFilterReaderOperation
        or type(stage) is not NativeStageChildReaderOperation
        or tool_reader.native_control_operation is not control
        or tool_reader.root != control.parent_reader.root
        or control.parent_reader.native_control_operation is not stage
    ):
        raise ValueError("provider archive requires the concrete genuine renderer→Crossref Stage role")
    control.verify()
    reader, source, deadline = control.parent_reader, control.source, control.deadline
    renderer = stage.authenticate_artifact(
        control._renderer_binding,
        reader,
        run_id=control.run_id,
        required_sdk_modules=(
            "reporting/native_renderer_source_call.py",
            "reporting/native_crossref_archive.py",
            "reporting/native_document_provider_archives.py",
            "reporting/native_document_provider_contracts.py",
        ),
    )
    if child is None:
        child = control._child()
    if child["specification"]["provider_archive"] != binding:
        raise ValueError("provider archive is not the genuine Source-selected Crossref specification pointer")
    # The pointer is admitted only after the complete parent/filter Source Code,
    # actual OS/kernel relation and exact writer execution were authenticated.
    raw = _file(binding, reader).json_object()
    tool_authority = control._child_event(
        child,
        tool_binding,
        tool_reader,
        run_id=control.run_id,
        required_sdk_modules=("reporting/native_crossref_worker.py",),
    )
    operation = None
    if reader.native_operation is not None:
        operation = require_native_operation(reader)
        original = operation.originals.get(control.scope)
        if (
            original is None
            or original.run_id != control.run_id
            or operation.source is not source
            or operation.deadline != deadline
        ):
            raise ValueError("provider archive differs from the externally held Original Source/run/clock")
        host = reader.read(original.process_relative).json_object()["host_before"]
    else:
        require_current_stage_reader(reader, stage)
        host = {"system": platform.system(), "machine": platform.machine()}
        if renderer["specification"]["parent_platform"] != host["system"]:
            raise ValueError("provider archive actual Current host differs from its genuine Stage parent")
    result = _archive_data(
        source, raw, tool_binding, tool_authority, reader, host, run_id=control.run_id, deadline=deadline
    )
    if operation is not None:
        operation.verify(reader)
    else:
        if host != {"system": platform.system(), "machine": platform.machine()}:
            raise ValueError("provider archive actual Current host changed during readback")
        require_current_stage_reader(reader, stage)
    control.verify()
    remaining(deadline)
    return result
