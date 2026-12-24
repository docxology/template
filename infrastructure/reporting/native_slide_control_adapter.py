"""Actual Source-owned slide children and independently authenticated readback."""

from __future__ import annotations

import json
import math
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def supervise_slide_source_controls(
    root: Path,
    directory: Path,
    *,
    scope: str,
    interpreter: Path,
    env: dict[str, str],
    deadline: float,
    run_id: str,
) -> list[dict[str, Any]]:
    """Admit and supervise each real child through the genuine parent ToolAPI."""
    from infrastructure.reporting.native_fixture_control import _supervise_controls

    return _supervise_controls(
        root,
        directory,
        scope,
        "slide_source",
        env=env,
        deadline=deadline,
        run_id=run_id,
        interpreter=interpreter,
    )


def replay_slide_source_controls(
    records: object,
    reader: SnapshotReader,
    directory: Path,
    *,
    scope: str,
    run_id: str,
    custody: dict[str, str],
    runtime: dict[str, Any],
    versions: dict[str, dict[str, Any]],
    original_deadline: float,
    deadline: float,
    env: dict[str, str],
) -> dict[str, Any]:
    """Authenticate each original child before fresh source/native readback."""
    from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes
    from infrastructure.reporting.native_format_acceptance_evidence import _file, _raster, _tool
    from infrastructure.reporting.native_format_control_replay import _closure, _keys, _outcome
    from infrastructure.reporting.native_format_joint_source import require_native_operation
    from infrastructure.reporting.native_format_portable_custody import producer_path
    from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime
    from infrastructure.reporting.native_print_child_custody import SlideControlReaderOperation
    from infrastructure.reporting.native_slide_checks import inspect_slide_source_paint
    from infrastructure.reporting.native_slide_controls import (
        CONTROL_SOURCE,
        SLIDE_CONTROL_CODES,
        slide_source_control_fixture,
    )
    from infrastructure.reporting.native_tool_producer import (
        current_native_producer_operation,
        native_producer_operation,
    )

    if (
        not math.isfinite(original_deadline)
        or original_deadline <= 0
        or not math.isfinite(deadline)
        or deadline <= time.monotonic()
    ):
        raise ValueError("slide-source replay lacks its admitted original finite deadline")
    if not isinstance(records, list) or [row.get("name") for row in records if isinstance(row, dict)] != list(
        SLIDE_CONTROL_CODES
    ):
        raise ValueError("slide-source control suite is missing, reordered or duplicated")
    operation = require_native_operation(reader)
    if deadline != operation.deadline:
        raise ValueError("slide-source replay requires the unchanged admitted current reader deadline")
    source = operation.source
    context = SlideControlReaderOperation(source, reader, records, scope=scope, run_id=run_id, deadline=deadline)
    controls = SnapshotReader(reader.root, native_control_operation=context)
    current_run_id = source.bindings.run_id
    outcomes: list[dict[str, Any]] = []
    with ExitStack() as current_scope:
        owner = current_native_producer_operation()
        if owner is None:
            current_scope.enter_context(native_producer_operation(source, run_id=current_run_id, deadline=deadline))
        elif owner.source is not source or owner.run_id != current_run_id or owner.deadline != deadline:
            raise ValueError("slide current source parser differs from its genuine enclosing Source/clock")
        # Current ToolAPI executions stay inside the admitted current mirror.
        with tempfile.TemporaryDirectory(prefix="slide-control-source-replay-", dir=directory.parent) as private:
            current = CitationRuntime(
                reader.root, Path(private) / "parser", env=env, deadline=deadline, run_id=current_run_id
            )
            source_path = current.freeze("invented.md", CONTROL_SOURCE)
            parsed = current.tool(
                "pandoc", [str(source_path), "--to=json"], "control-source-ast", input_paths=(source_path,)
            )
            ast = parsed["stdout"].encode()
        for ordinal, (item, (name, code)) in enumerate(zip(records, SLIDE_CONTROL_CODES.items(), strict=True)):
            _keys(
                item,
                {
                    "name",
                    "original_exit_code",
                    "process_artifact",
                    "artifact",
                    "specification_artifact",
                    "closure_artifact",
                },
            )
            leaf = directory / f"slide-source-control-{ordinal}"
            result = _file(item["artifact"], controls)
            if result.path != leaf / "control-observation.json":
                raise ValueError("slide-source control belongs to another original attempt")
            authority = context.child(item, controls)
            expected = 0 if code is None else 1
            if (
                authority["specification"]["caller_deadline_monotonic"] != original_deadline
                or item["original_exit_code"] != expected
            ):
                raise ValueError("slide child differs from its enclosing admitted original clock/oracle")
            raw = result.json_object()
            _keys(
                raw,
                {
                    "schema_version",
                    "name",
                    "expected_code",
                    "input",
                    "parser",
                    "raster",
                    "source_tools",
                    "observation",
                    "oracle_exit_code",
                },
            )
            if (
                raw["schema_version"] != "template-native-slide-source-valid-control-v1"
                or raw["name"] != name
                or raw["expected_code"] != code
            ):
                raise ValueError("slide-source control original identity differs")
            _closure(raw, controls, directory, run_id)
            if not isinstance(raw["source_tools"], list) or len(raw["source_tools"]) != 1:
                raise ValueError("slide-source control omitted its original source parser")
            original_source = leaf / "fixture/parser/invented.md"
            if controls.read(original_source.relative_to(reader.root).as_posix()).content != CONTROL_SOURCE:
                raise ValueError("slide-source original parser consumed different source DATA")
            source_tool = _tool(
                raw["source_tools"][0],
                controls,
                run_id,
                "pandoc",
                "control-source-ast",
                [str(producer_path(custody, reader.root, original_source)), "--to=json"],
            )
            if json.loads(source_tool["stdout"]) != json.loads(ast):
                raise ValueError("slide-source current parser differs from the actual original source parse")
            pdf, contract, bindings = slide_source_control_fixture(name, ast)
            native = _file(raw["input"], controls)
            if (
                native.path != leaf / "fixture/control.pdf"
                or native.content != pdf
                or raw["parser"] != parse_native_bytes("pdf", pdf)
            ):
                raise ValueError("slide-source valid mutant differs from independent current source fixture")
            _raster(raw, native, 0, leaf / "fixture", controls, run_id, versions, custody)
            pixels = tuple(
                _file({"path": row["path"], "sha256": row["sha256"]}, controls).content
                for row in raw["raster"]["rasters"]
            )
            observed = inspect_slide_source_paint(pdf, pixels, contract, bindings, deadline=deadline, source_images={})
            if raw["observation"] != observed:
                raise ValueError("slide-source independent paint/geometry/typography observations differ")
            _outcome(raw, [observed], code)
            outcomes.append(
                {
                    "name": name,
                    "original_exit_code": item["original_exit_code"],
                    "reconstructed_exit_code": expected,
                    "intended_diagnostic": code,
                    "targets": [{"fixture": "two-page-source-pdf", "name": name}],
                    "observation": observed,
                    "artifact": item["artifact"],
                }
            )
    reader.retain_child_snapshots(controls)
    if not reader.unchanged():
        raise ValueError("slide-source control custody changed during independent readback")
    remaining(deadline)
    return {"suite_id": "manuscript_slides", "scope": scope, "original_run_id": run_id, "outcomes": outcomes}
