"""Compose original native launches only from the genuine hosted collector.

The collector is an actual authenticated API/download owner, held by the fresh
installed reader. Producer JSON is interpreted only inside this typed boundary,
then Source/SDK/executed-Code/process predicates independently check its bytes.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import fields
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES, public_cell_scope
from infrastructure.reporting.native_authenticated_original_pdfium import admit_authenticated_original_pdfium
from infrastructure.reporting.native_format_joint_source import (
    NativeOriginalLaunch,
    NativeReaderOperation,
    _original_launch_data,
    _retained_sdk_data,
)
from infrastructure.reporting.native_full_worker_pdfium import NativePDFiumProvider, _original_pdfium_data
from infrastructure.reporting.native_hosted_original_custody import NativeHostedArtifactCustodian, NativeHostedCellUnion
from infrastructure.reporting.native_hosted_publication import hosted_original_scopes
from infrastructure.reporting.native_hosted_transport_archive import _hash, _path, is_transport_output
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


def _launch_inputs(
    custodian: NativeHostedArtifactCustodian, source: NativeSourceContext, scope: str, deadline: float
) -> tuple[NativeOriginalLaunch, SnapshotReader, ArtifactSnapshot, ArtifactSnapshot, ArtifactSnapshot]:
    """Read the four bound launch artifacts together and independently hold their exact bytes."""
    original_provider = admit_authenticated_original_pdfium(custodian, source, scope=scope, deadline=deadline)
    expected_fields = {field.name for field in fields(NativeOriginalLaunch)} - {"pdfium_provider"}
    reader = SnapshotReader(source.bindings.current_root)
    with custodian._scope_data(source, scope) as selected:
        if selected.deadline != deadline:
            raise ValueError("authenticated native launch lost its collector clock")
        data = selected.launch
        if set(data) != expected_fields or data["scope"] != scope:
            raise ValueError("authenticated original launch has a different closed Source-owned field set/scope")
        if not isinstance(data["run_id"], str) or re.fullmatch(r"[0-9a-f]{32}", data["run_id"]) is None:
            raise ValueError("authenticated native original run identity is invalid")
        for name in expected_fields:
            if name.endswith("sha256"):
                _hash(data[name])
            elif name.endswith("relative"):
                _path(data[name])
        command = data["command"]
        if not isinstance(command, list) or not command or any(not isinstance(arg, str) for arg in command):
            raise ValueError("authenticated native original command is invalid")
        for name in ("original_deadline", "observed_completion"):
            if type(data[name]) is not float or not math.isfinite(data[name]) or data[name] <= 0:
                raise ValueError("authenticated native original clock observation is invalid")
        if data["observed_completion"] >= data["original_deadline"]:
            raise ValueError("authenticated native original exhausted its actual original operation clock")
        converted: dict[str, Any] = dict(data)
        converted["command"] = tuple(command)
        converted["source_binding"] = selected.source_binding()
        converted["pdfium_provider"] = original_provider
        original = NativeOriginalLaunch(**converted)

        def artifact(path: str, digest: str) -> ArtifactSnapshot:
            raw = selected.read({"path": path, "sha256": digest})
            snapshot = reader.read(path)
            if snapshot.content != raw or snapshot.sha256 != digest:
                raise ValueError("authenticated original artifact differs from exact retrieved bytes")
            return snapshot

        specification = artifact(original.specification_relative, original.specification_sha256)
        process = artifact(original.process_relative, original.process_sha256)
        closure = artifact(original.closure_relative, original.closure_sha256)
        native = artifact(original.native_execution_relative, original.native_execution_sha256)
        if native.json_object().get("execution_exit_code") != process.json_object().get("original_exit_code"):
            raise ValueError("authenticated original execution differs from its independently retained OS result")
    return original, reader, specification, process, closure


def admit_authenticated_native_originals(
    custodian: NativeHostedArtifactCustodian,
    source: NativeSourceContext,
    *,
    current_pdfium_providers: Mapping[str, NativePDFiumProvider],
    deadline: float,
    reader_cell: str | None = None,
) -> dict[str, NativeOriginalLaunch]:
    """Validate exact original membership under the held current Source/clock.

    This factory has no retained-JSON-only entry. Every original is supplied by
    the authenticated Source workflow and exact artifact hashes, while current
    PDFium and SDK are independently admitted installed providers. Original and
    current native platform wheels remain distinct Source-listed selections.
    Only an explicit bare reader cell can select a single authenticated Original.
    """
    remaining(deadline)
    if (
        type(custodian) not in (NativeHostedArtifactCustodian, NativeHostedCellUnion)
        or type(source) is not NativeSourceContext
        or deadline != custodian.deadline
        or set(current_pdfium_providers) != set(PUBLIC_PROJECT_NAMES)
    ):
        raise ValueError(
            "native original admission requires its real collector, installed providers and same reader clock"
        )
    scopes = hosted_original_scopes(custodian)
    if reader_cell is None:
        if scopes != PUBLIC_PROJECT_NAMES:
            raise ValueError("native original admission requires the complete public roster")
    elif (
        type(reader_cell) is not str
        or type(custodian) is not NativeHostedArtifactCustodian
        or scopes != (public_cell_scope(reader_cell),)
    ):
        raise ValueError("native reader cell needs its own authenticated single Original collector")
    originals: dict[str, NativeOriginalLaunch] = {}
    for scope in PUBLIC_PROJECT_NAMES:
        current_provider = current_pdfium_providers[scope]
        if (
            type(current_provider) is not NativePDFiumProvider
            or current_provider.source is not source
            or current_provider.scope != scope
            or deadline > current_provider.deadline
        ):
            raise ValueError("native fresh reader provider was not independently admitted under the current Source")
        if scope not in scopes:
            # Keep the complete admitted roster, but re-open files only for consumed providers.
            current_provider.held_inputs()
            continue
        current_provider.verify_current(deadline=deadline)
        original, reader, specification, process, closure = _launch_inputs(custodian, source, scope, deadline)
        operation = NativeReaderOperation(source, deadline, {scope: original}, {scope: current_provider})
        reader.bind_native_operation(operation)
        # The launch and its Code closure name one Original specification.
        # Keep its collector open through both independent Source checks.
        with _original_pdfium_data(original.pdfium_provider) as pdfium:
            spec = specification.json_object()
            _, descriptor = _original_launch_data(spec, specification, process, closure, reader, operation, pdfium)
            source.verify_correspondence(source.reference, reader.root, reader, deadline)
            _, payloads = _retained_sdk_data(closure, spec, descriptor, reader, operation, pdfium)
            operation.verify(reader)
        payloads.verify(reader, deadline)
        # All original mutable payloads actually consumed by the validators must
        # be members of the exact retrieved producer graph, not local substitutes.
        held = tuple(reader.snapshots.items())
        bindings = tuple(
            (snapshot.relative, snapshot.sha256, len(snapshot.content))
            for _, snapshot in held
            if is_transport_output(snapshot.relative)
        )
        custodian._verify_original_files(source, scope, bindings)
        if (
            len(reader.snapshots) != len(held)
            or any(reader.snapshots.get(path) is not snapshot for path, snapshot in held)
            or not reader.unchanged()
        ):
            raise ValueError("authenticated original Source/Code/process graph changed during independent admission")
        custodian.verify_source(source, scope=scope)
        originals[scope] = original
    remaining(deadline)
    return originals
