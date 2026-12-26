"""Fixed nested stage role authenticated through its genuine parent ToolAPI."""

from __future__ import annotations

import copy
import json
import math
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.bytecode_audit import MAX_EXECUTIONS
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.native_stage_child_code_closure import _stage_closure
from infrastructure.reporting.native_stage_child_contracts import (
    PACKET_SCHEMA,
    PURPOSE,
    WORKER,
    audit_roots,
    binding,
    validate_artifact_bindings,
    validate_request,
    validate_specification,
    verify_stage_observation,
)
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_print_child_custody import _SourceControlReaderOperation


_LIVE_STAGE_GUARD: ContextVar[tuple[object, object] | None] = ContextVar(
    "template_live_stage_source_guard", default=None
)


@dataclass(frozen=True)
class _Completion:
    original_deadline: float
    observed_completion: float


def validate_stage_child_packet(
    source: NativeSourceContext,
    packet: dict[str, Any],
    reader: SnapshotReader,
    *,
    process: dict[str, Any],
    source_record: dict[str, Any],
    parent_pid: int,
    parent_directory: str,
    original_deadline: float,
    deadline: float,
) -> dict[str, Any]:
    """DATA reconstruction AFTER the caller authenticates genuine parent Popen."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_source_provider_bootstrap import format_selected_sdk_native_bootstrap
    from infrastructure.reporting.native_tool_replay import _stamp

    if (
        set(packet)
        != {
            "schema_version",
            "process_artifact",
            "specification_artifact",
            "artifact",
            "closure_artifact",
            "original_exit_code",
        }
        or packet["schema_version"] != PACKET_SCHEMA
    ):
        raise ValueError("native stage child packet fields differ from the fixed Source role")
    process_file = _file(packet["process_artifact"], reader)
    if process_file.json_object() != process:
        raise ValueError("native stage child packet replaced its genuine parent ToolAPI event")
    specification = _file(packet["specification_artifact"], reader)
    spec = specification.json_object()
    validate_specification(spec)
    mirror = Path(source_record["current_mirror"]["root"])
    sdk = Path(source_record["selected_sdk"]["package_root"])
    leaf = reader.root / spec["directory"]
    if (
        spec["source"] != source_record
        or spec["run_id"] != source_record["run_id"]
        or spec["parent_pid"] != parent_pid
        or spec["parent_directory"] != parent_directory
        or not process_file.path.is_relative_to(reader.root / parent_directory)
        or spec["scope"] != source_record["scope"]
        or process.get("owner_pid") != parent_pid
        or spec["parent_deadline_monotonic"] != original_deadline
        or not spec["deadline_monotonic"] <= original_deadline
        or process.get("caller_deadline_monotonic") != spec["deadline_monotonic"]
        or process.get("original_deadline_monotonic") != spec["deadline_monotonic"]
        or type(packet["original_exit_code"]) is not int
        or process.get("original_exit_code") != packet["original_exit_code"]
        or process.get("run_id") != spec["run_id"]
        or process.get("purpose") != PURPOSE
        or specification.path != leaf / "specification.json"
        or process_file.path != leaf / (PURPOSE + ".json")
        or spec["source_audit_roots"] != [str(path) for path in audit_roots(mirror, sdk, spec["scope"])]
    ):
        raise ValueError(
            "native stage child Source/run/parent/original stage clock or actual signed OS custody differs"
        )
    request = _file(spec["request"], reader)
    payload, protocol, script_sha = validate_request(
        source, spec["scope"], request, deadline=deadline, original_root_label=mirror
    )
    if (
        canonical_digest(payload) != spec["request_digest"]
        or protocol != spec["protocol"]
        or script_sha != spec["script"]["sha256"]
        or payload["run_id"] != spec["pipeline_run_id"]
        or payload["stage_key"] != spec["stage_key"]
        or payload["cwd"] != spec["cwd"]
        or Path(payload["argv"][0]).relative_to(mirror).as_posix() != spec["script"]["path"]
    ):
        raise ValueError("native stage child request differs from exact original Source and separate pipeline identity")
    implementation = _file(spec["implementation"], reader)
    expected = json.loads(implementation.content)
    current = json.loads(source.bindings.expected_implementation_bytes)
    if expected["files"] != current["files"]:
        raise ValueError("native stage child selected SDK body differs from current independently admitted Source")
    native = _file(process["native_process_artifact"], reader).json_object()
    nomination = native["nomination"]["path"]
    if native.get("launcher_preserved") is not True or native["nomination"]["resolved_path"] != expected[
        "runtime_environment"
    ].get("python_executable"):
        raise ValueError("native stage child actual selected launcher differs from its independently admitted SDK")
    if protocol == "analysis" and nomination != payload["runtime_binding"]["executable"]:
        raise ValueError("native stage analysis child replaced its actual Source-selected project runtime")
    hook = source.current_source_reader.read("infrastructure/core/bytecode_audit.py").content
    bootstrap = format_selected_sdk_native_bootstrap(
        hook,
        sdk,
        audit_roots(mirror, sdk, spec["scope"])[1:],
        mirror / spec["implementation"]["path"],
        implementation.sha256,
        mirror / spec["directory"] / "closure",
        tuple(spec["closure_identity"]),
        spec["deadline_monotonic"],
        required_worker_module=WORKER,
    )
    command = [
        nomination,
        "-I",
        "-c",
        bootstrap,
        "--root",
        str(mirror),
        "--specification",
        specification.relative,
        "--specification-sha256",
        specification.sha256,
        "--implementation-sha256",
        implementation.sha256,
        "--deadline",
        repr(spec["deadline_monotonic"]),
        "--run-id",
        spec["run_id"],
    ]
    if process["command"] != command or native.get("command") != command or native.get("cwd") != spec["cwd"]:
        raise ValueError("native stage child actual command/cwd differs from its fixed Source prelaunch role")
    observation_file = _file(packet["artifact"], reader)
    closure_file = _file(packet["closure_artifact"], reader)
    if observation_file.path != leaf / "observation.json":
        raise ValueError("native stage child retained observation belongs to another actual attempt")
    observation = observation_file.json_object()
    verify_stage_observation(spec, observation, child_pid=process["pid"], request=request)
    code = observation["stage_return_code"]
    worker_code = (
        code if code is not None else (130 if observation["stage_exception"]["class"] == "KeyboardInterrupt" else 1)
    )
    stdout = _file(
        {"path": process["raw_stdout"]["path"], "sha256": process["raw_stdout"]["sha256"]}, reader
    ).content.decode("utf-8", errors="strict")
    seals = [
        line
        for line in stdout.splitlines()
        if line.startswith(("STAGE_CHILD_OBSERVATION_V1 ", "STAGE_CHILD_CLOSURE_V1 "))
    ]
    if seals != [
        f"STAGE_CHILD_OBSERVATION_V1 {specification.sha256} {observation_file.sha256} "
        f"{spec['run_id']} {spec['nonce']} {worker_code}",
        f"STAGE_CHILD_CLOSURE_V1 {closure_file.sha256}",
    ]:
        raise ValueError("native stage child lacks actual raw stdout observation and full Code seals")
    closure = _stage_closure(
        source, spec, packet["closure_artifact"], reader, deadline=deadline, worker_code=worker_code
    )
    for name, filename in (("result", "result.json"), ("original_checkpoint", "original.json")):
        value = observation[name]
        if value is not None:
            observed = _file(value, reader)
            result = observed.json_object()
            if (
                observed.path != leaf / filename
                or result.get("request_digest") != spec["request_digest"]
                or result.get("run_id") != spec["pipeline_run_id"]
                or result.get("stage_key") != spec["stage_key"]
            ):
                raise ValueError("native stage child result/checkpoint differs from its exact actual request")
            original = result.get("original_exit_code")
            if original is not None and (type(original) is not int or not 0 <= original <= 255):
                raise ValueError("native stage child script intent is not a Source worker convention")
            if name == "original_checkpoint" and (
                spec["protocol"] != "analysis"
                or result.get("schema") != "template-analysis-original-checkpoint/1"
                or result.get("pid") != process["pid"]
                or result.get("analysis_nonce") != payload["analysis_nonce"]
                or result.get("completion_authorized") is not False
                or original is None
            ):
                raise ValueError("native stage original-only checkpoint cannot authorize completion")
            if name == "result" and (
                result.get("schema") != payload["schema"]
                or result.get("custody") not in {"verified", "blocked"}
                or code is not None
                and result.get("custody") == "verified"
                and original != code
                or spec["protocol"] == "analysis"
                and result.get("analysis_nonce") != payload["analysis_nonce"]
            ):
                raise ValueError("native stage result differs from the actual existing worker intent/custody")
    if code is not None and observation["result"] is None:
        raise ValueError("native stage child returned intent without its actual existing worker result")
    for value in observation["nested_tool_artifacts"]:
        event = _file(value, reader).json_object()
        if event.get("owner_pid") != process["pid"] or event.get("run_id") != spec["run_id"]:
            raise ValueError("native stage retained nested ToolAPI belongs to another actual child owner")
    for value in observation["stage_children"]:
        child = _file(value, reader).json_object()
        if child.get("schema_version") != PACKET_SCHEMA:
            raise ValueError("native stage retained child graph is not the one fixed Source stage role")
    from infrastructure.reporting.native_stage_child_scope import validate_renderer_stage_artifact

    seen_artifacts: set[str] = set()
    for value in observation["stage_artifacts"]:
        artifact = _file(value, reader)
        if artifact.relative in seen_artifacts or not artifact.path.is_relative_to(leaf):
            raise ValueError("native stage retained renderer packet repeats or escaped actual child scope")
        seen_artifacts.add(artifact.relative)
        renderer = artifact.json_object()
        validate_renderer_stage_artifact(
            source,
            renderer,
            reader,
            scope=spec["scope"],
            run_id=spec["run_id"],
            owner_pid=process["pid"],
            original_root_label=mirror,
        )
        if any(tool not in observation["nested_tool_artifacts"] for tool in renderer["tool_artifacts"]):
            raise ValueError("native stage renderer packet names unretained actual child ToolAPI events")
    return {
        "original": _Completion(spec["deadline_monotonic"], _stamp(native.get("operation_end"))),
        "process": native,
        "closure": closure,
        "source": source_record,
        "event": observation_file,
        "specification": spec,
    }


_STAGE_HELPERS = ("reporting/native_stage_child.py", "reporting/native_source_provider_bootstrap.py")


def _check_nested_tool_data(
    authority: dict[str, Any], selected: ArtifactSnapshot, required_sdk_modules: tuple[str, ...]
) -> None:
    """Compare DATA only, after the caller obtains actual parent custody."""
    sdk = Path(authority["source"]["selected_sdk"]["package_root"])
    executed = {row["source_path"] for row in authority["closure"]["executions"] if row["runs"]}
    if not {str(sdk / name) for name in required_sdk_modules} <= executed:
        raise ValueError("native stage nested tool lacks actual admitted SDK helper executions")
    event = selected.json_object()
    if event.get("owner_pid") != authority["process"]["pid"]:
        raise ValueError("native stage nested tool owner differs from the actual child PID")


_ParentEdges = dict[tuple[str, str, str], ArtifactSnapshot | None]


def _index_parent_edges_data(peers: list[ArtifactSnapshot], deadline: float) -> _ParentEdges:
    """Index the direct roster once. An ambiguous binding can never select a parent."""
    edges: _ParentEdges = {}
    for peer in peers:
        remaining(deadline)
        observation = peer.json_object()
        for field in ("stage_children", "nested_tool_artifacts", "stage_artifacts"):
            kind = "child" if field == "stage_children" else "process"
            for row in observation[field]:
                remaining(deadline)
                key = kind, row["path"], row["sha256"]
                if key in edges:
                    edges[key] = None
                else:
                    edges[key] = peer
    return edges


def _check_parent_edge_data(
    edges: _ParentEdges, parent: ArtifactSnapshot, child: dict[str, str], process: ArtifactSnapshot
) -> None:
    """Only the declaring parent in this complete cohort may own the process."""
    if (
        edges.get(("child", child["path"], child["sha256"])) is not parent
        or edges.get(("process", process.relative, process.sha256)) is not parent
    ):
        raise ValueError("native stage child and process need one shared, unique direct parent")


def _verify_child_readers(
    owner: NativeStageChildReaderOperation | _SourceControlReaderOperation, reader: SnapshotReader
) -> None:
    """Verify the shared Source once, bracketing every distinct held reader."""
    source, enclosing, deadline = owner.source, owner.parent_reader, owner.deadline
    scope, run_id = owner.scope, owner.run_id
    parent = enclosing.native_control_operation
    producer = enclosing.native_producer_operation
    operation = enclosing.native_operation

    def check_readers() -> None:
        remaining(deadline)
        if (
            owner.source is not source
            or owner.parent_reader is not enclosing
            or (owner.scope, owner.run_id, owner.deadline) != (scope, run_id, deadline)
            or enclosing.native_control_operation is not parent
            or enclosing.native_producer_operation is not producer
            or enclosing.native_operation is not operation
            or enclosing.root != source.bindings.current_root
            or reader.root != enclosing.root
            or (reader is not enclosing and not reader.unchanged())
        ):
            raise ValueError("native child current reader differs from independently admitted Source")

    check_readers()
    active = _LIVE_STAGE_GUARD.get()
    if parent is not None:
        if (
            type(owner) is not NativeStageChildReaderOperation
            or type(parent) is not NativeStageChildReaderOperation
            or parent.source is not source
            or parent.run_id != run_id
            or parent.scope != scope
            or owner.depth != parent.depth + 1
            or not deadline <= parent.deadline
        ):
            raise ValueError("native stage nested reader differs from its genuine enclosing stage role")
        parent.verify(enclosing)
        owner_deadline = parent.deadline
        live_guard = False
    elif producer is not None and operation is None:
        from infrastructure.reporting.native_tool_producer import current_native_producer_operation

        current = current_native_producer_operation()
        if current is None or producer is not current or current.source is not source:
            raise ValueError("native child producer differs from actual independently admitted Source")
        if active is not None and active[0] is current and active[1] is source:
            current._require_live_owner(deadline=deadline)
            live_guard = True
        else:
            live_guard = False
            current.verify(enclosing, run_id=run_id, deadline=deadline)
        owner_deadline = current.deadline
    else:
        from infrastructure.reporting.native_format_joint_source import (
            NativeReaderOperation,
            require_native_operation,
        )

        live_guard = False
        original_owner = require_native_operation(enclosing)
        owner_deadline = original_owner.deadline
        if (
            type(original_owner) is not NativeReaderOperation
            or original_owner.source is not source
            or not deadline <= owner_deadline
        ):
            raise ValueError("native child lacks genuine externally held original/current Source custody")
        original = original_owner.originals.get(scope)
        if original is None or original.run_id != run_id:
            raise ValueError("native child lacks the exact externally held original scope/run")
    if deadline < owner_deadline and not live_guard:
        source.verify_correspondence(source.reference, reader.root, reader, deadline)
    check_readers()
    remaining(deadline)


class NativeStageChildReaderOperation:
    """Typed nested role with genuine parent custody; packets never mint it."""

    def __init__(
        self,
        source: NativeSourceContext,
        parent_reader: SnapshotReader,
        records: list[dict[str, str]],
        *,
        scope: str,
        run_id: str,
        deadline: float,
    ) -> None:
        if type(self) is not NativeStageChildReaderOperation or not isinstance(source, NativeSourceContext):
            raise ValueError("native stage reader requires its exact Source-owned concrete role")
        if not isinstance(records, list) or len(records) > MAX_EXECUTIONS:
            raise ValueError("native stage reader retained graph exceeds its existing bound")
        validate_artifact_bindings(records)
        self.source, self.parent_reader, self.records = source, parent_reader, tuple(dict(item) for item in records)
        self.scope, self.run_id, self.deadline = scope, run_id, deadline
        parent = parent_reader.native_control_operation
        self.depth: int = parent.depth + 1 if type(parent) is NativeStageChildReaderOperation else 0
        if self.depth > 64:
            raise ValueError("native stage Source role exceeds its bounded child graph depth")
        self.verify(parent_reader)

    def verify(self, reader: SnapshotReader) -> None:
        _verify_child_readers(self, reader)

    def child(self, packet_binding: dict[str, str], reader: SnapshotReader) -> dict[str, Any]:
        from infrastructure.reporting.native_format_acceptance_evidence import _file
        from infrastructure.reporting.native_tool_replay import (
            authenticate_original_native_artifact,
            validate_native_tool_data,
        )

        self.verify(reader)
        if packet_binding not in self.records:
            raise ValueError("native stage packet is absent from the nominated actual enclosing graph")
        packet = _file(packet_binding, reader).json_object()
        process_file = _file(packet["process_artifact"], self.parent_reader)
        process = process_file.json_object()
        producer = self.parent_reader.native_producer_operation
        if (
            self.parent_reader.native_control_operation is None
            and producer is not None
            and self.parent_reader.native_operation is None
        ):
            producer.validate_tool(packet["process_artifact"], process, self.parent_reader, run_id=self.run_id)
            if packet_binding not in producer.stage_children:
                raise ValueError("native stage packet was never closed by its actual live parent factory")
            source_record = json.loads(self.source.descriptor(self.scope, deadline=self.deadline))
            original_deadline, parent_pid = producer.deadline, producer.owner_pid
            parent_directory = producer.stage_scope_directory(self.scope).relative_to(reader.root).as_posix()
        else:
            authority = authenticate_original_native_artifact(
                packet["process_artifact"],
                self.parent_reader,
                run_id=self.run_id,
                required_sdk_modules=_STAGE_HELPERS,
            )
            if authority["event"].json_object() != process:
                raise ValueError("native stage parent event differs from actual original custody")
            completion = authority["original"]
            validate_native_tool_data(
                process,
                self.parent_reader,
                original_deadline=completion.original_deadline,
                original_completion=completion.observed_completion,
            )
            source_record, original_deadline, parent_pid = (
                authority["source"],
                completion.original_deadline,
                authority["process"]["pid"],
            )
            parent_directory = (
                authority["specification"]["directory"]
                if self.parent_reader.native_control_operation is not None
                else Path(authority["original"].specification_relative).parent.as_posix()
            )
        authority = validate_stage_child_packet(
            self.source,
            packet,
            reader,
            process=process,
            source_record=source_record,
            parent_pid=parent_pid,
            parent_directory=parent_directory,
            original_deadline=original_deadline,
            deadline=self.deadline,
        )
        if authority["specification"]["scope"] != self.scope or authority["specification"]["run_id"] != self.run_id:
            raise ValueError("native stage authenticated packet belongs to another scope/globalnative run")
        self.verify(reader)
        return {**authority, "operation": self}

    def _authenticated_descendants(self, reader: SnapshotReader) -> list[tuple[dict[str, str], dict[str, Any]]]:
        """Follow only closed child rosters of genuinely authenticated ancestors."""
        from infrastructure.reporting.native_format_acceptance_evidence import _file
        from infrastructure.reporting.native_tool_replay import validate_native_tool_data

        root, scope, run_id, deadline = reader.root, self.scope, self.run_id, self.deadline
        reader_control, reader_operation = reader.native_control_operation, reader.native_operation
        reader_producer = reader.native_producer_operation
        source, enclosing = self.source, self.parent_reader
        control, operation = enclosing.native_control_operation, enclosing.native_operation
        producer = enclosing.native_producer_operation
        live = producer if control is None and operation is None else None
        if live is not None:
            tools, children = live._tools, live._stage_children
            tool_rows = {name: (item, tuple(vars(item).items())) for name, item in tools.items()}
            child_rows, child_values = dict(children), copy.deepcopy(children)
            live_identity = live.owner_pid, live.run_id, live.deadline
            stage_scope = live._stage_scope

        # Queue complete roles breadth first. Every peer has passed its own
        # packet check before any of its children can consult this cohort.
        pending: deque[NativeStageChildReaderOperation] = deque([self])
        parents: dict[NativeStageChildReaderOperation, dict[str, Any]] = {}
        edges: dict[NativeStageChildReaderOperation, _ParentEdges] = {}
        held: dict[
            NativeStageChildReaderOperation,
            tuple[SnapshotReader, tuple[dict[str, str], ...], tuple[dict[str, str], ...], int],
        ] = {self: (enclosing, self.records, copy.deepcopy(self.records), self.depth)}
        seen: set[str] = set()
        results = []
        while pending:
            role = pending.popleft()
            peers: list[ArtifactSnapshot] = []
            has_children = False
            if role is self:
                direct = self._direct_children(reader)
            elif control is None:
                role.verify(reader)
            for index, packet_binding in enumerate(held[role][2]):
                remaining(deadline)
                if len(seen) >= MAX_EXECUTIONS:
                    raise ValueError("native stage actual descendant graph exceeds its existing execution bound")
                packet = _file(packet_binding, reader)
                if packet.relative in seen:
                    raise ValueError("native stage actual descendant graph repeats a packet or contains a cycle")
                seen.add(packet.relative)
                if role is self:
                    authority = direct[index]
                elif control is not None:
                    authority = role.child(packet_binding, reader)
                else:
                    parent = parents[role]
                    peer_role = parent["operation"]
                    if (
                        role.parent_reader.native_control_operation is not peer_role
                        or packet_binding not in role.records
                    ):
                        raise ValueError("native stage child differs from its actual enclosing role")
                    value = packet.json_object()
                    process_file = _file(value["process_artifact"], role.parent_reader)
                    _check_parent_edge_data(edges[peer_role], parent["event"], packet_binding, process_file)
                    _check_nested_tool_data(parent, process_file, _STAGE_HELPERS)
                    completion = parent["original"]
                    process = process_file.json_object()
                    validate_native_tool_data(
                        process,
                        role.parent_reader,
                        original_deadline=completion.original_deadline,
                        original_completion=completion.observed_completion,
                    )
                    authority = validate_stage_child_packet(
                        source,
                        value,
                        reader,
                        process=process,
                        source_record=parent["source"],
                        parent_pid=parent["process"]["pid"],
                        parent_directory=parent["specification"]["directory"],
                        original_deadline=completion.original_deadline,
                        deadline=deadline,
                    )
                    spec = authority["specification"]
                    if spec["scope"] != scope or spec["run_id"] != run_id:
                        raise ValueError("native stage authenticated packet belongs to another scope/globalnative run")
                    authority["operation"] = role
                results.append((packet_binding, authority))
                peers.append(authority["event"])
                nested = authority["event"].json_object()["stage_children"]
                if nested:
                    has_children = True
                    parent_reader = SnapshotReader(
                        root,
                        native_operation=operation,
                        native_producer_operation=producer,
                        native_control_operation=role,
                    )
                    child_role = NativeStageChildReaderOperation(
                        source, parent_reader, nested, scope=scope, run_id=run_id, deadline=deadline
                    )
                    parents[child_role] = authority
                    held[child_role] = (parent_reader, child_role.records, tuple(nested), child_role.depth)
                    pending.append(child_role)
            if role is not self and control is None:
                role.verify(reader)
            if control is None and has_children:
                edges[role] = _index_parent_edges_data(peers, deadline)

        # The last roster has closed its full Source/Git/SDK verification. Check
        # the original owner and ignored packet directories after those calls.
        if live is not None and (
            (live.owner_pid, live.run_id, live.deadline) != live_identity
            or live._stage_scope is not stage_scope
            or live.source is not source
            or live._tools is not tools
            or live._stage_children is not children
            or len(tools) != len(tool_rows)
            or any(
                tools.get(name) is not item or tuple(vars(item).items()) != row
                for name, (item, row) in tool_rows.items()
            )
            or any(children.get(name) is not item for name, item in child_rows.items())
            or children != child_values
        ):
            raise ValueError("native stage live registry changed during authenticated traversal")
        for role, (owner, records, roster, depth) in held.items():
            if (
                role.source is not source
                or role.parent_reader is not owner
                or role.records is not records
                or records != roster
                or (role.scope, role.run_id, role.deadline, role.depth) != (scope, run_id, deadline, depth)
                or owner.root != root
                or owner.native_control_operation is not (control if role is self else parents[role]["operation"])
                or owner.native_operation is not operation
                or owner.native_producer_operation is not producer
                or (owner is not reader and not owner.unchanged())
            ):
                raise ValueError("native stage role, roster or parent bytes changed during authenticated traversal")
        if (
            reader.root != root
            or reader.native_control_operation is not reader_control
            or reader.native_operation is not reader_operation
            or reader.native_producer_operation is not reader_producer
            or not reader.unchanged()
        ):
            raise ValueError("native stage descendant packet bytes changed during authenticated traversal")
        remaining(deadline)
        return results

    def descendant(self, packet_binding: dict[str, str], reader: SnapshotReader) -> dict[str, Any]:
        """Return one causally authenticated leaf; JSON alone creates no role."""
        validate_artifact_bindings([packet_binding])
        matches = [authority for item, authority in self._authenticated_descendants(reader) if item == packet_binding]
        if len(matches) != 1:
            raise ValueError("native stage descendant needs one actual retained ancestor chain")
        return matches[0]

    def _direct_children(self, reader: SnapshotReader) -> list[dict[str, Any]]:
        """Reconstruct one complete sibling roster. Keep nested parent checks independent."""
        parent = self.parent_reader
        if (
            parent.native_control_operation is not None
            or (reader is not parent and reader.native_control_operation is not self)
            or reader.native_operation is not parent.native_operation
            or reader.native_producer_operation is not parent.native_producer_operation
            or not self.records
        ):
            return [self.child(item, reader) for item in self.records]
        if parent.native_operation is not None and parent.native_producer_operation is None:
            return self._original_direct_children(reader)
        producer = parent.native_producer_operation
        if parent.native_operation is None and producer is not None and producer.deadline == self.deadline:
            return self._live_direct_children(reader)
        return [self.child(item, reader) for item in self.records]

    def _original_direct_children(self, reader: SnapshotReader) -> list[dict[str, Any]]:
        """Bind every sibling process to one externally held Original and recheck after packet reads."""
        from infrastructure.reporting.native_format_acceptance_evidence import _file
        from infrastructure.reporting.native_tool_replay import (
            _authenticate_execution_artifacts,
            _validate_original_event,
        )

        parent, source, records = self.parent_reader, self.source, self.records
        scope, run_id, deadline = self.scope, self.run_id, self.deadline
        operation, control = parent.native_operation, reader.native_control_operation
        remaining(deadline)
        validate_artifact_bindings(list(records))
        roster = tuple(dict(row) for row in records)
        if reader.root != source.bindings.current_root or not reader.unchanged():
            raise ValueError("native stage packet reader differs from the admitted Original")
        packets = [_file(item, reader).json_object() for item in roster]
        authorities = _authenticate_execution_artifacts(
            tuple(packet["process_artifact"] for packet in packets),
            parent,
            run_id=run_id,
            required_sdk_modules=_STAGE_HELPERS,
        )
        children = []
        for packet, authority in zip(packets, authorities, strict=True):
            remaining(deadline)
            original = authority["original"]
            if authority["operation"] is not operation or original is not operation.originals.get(scope):
                raise ValueError("native stage parent event differs from actual original custody")
            process = _file(packet["process_artifact"], parent).json_object()
            _validate_original_event(authority, process, parent)
            child = validate_stage_child_packet(
                source,
                packet,
                reader,
                process=process,
                source_record=authority["source"],
                parent_pid=authority["process"]["pid"],
                parent_directory=Path(original.specification_relative).parent.as_posix(),
                original_deadline=original.original_deadline,
                deadline=deadline,
            )
            spec = child["specification"]
            if spec["scope"] != scope or spec["run_id"] != run_id:
                raise ValueError("native stage authenticated packet belongs to another scope/globalnative run")
            children.append({**child, "operation": self})
        self.verify(reader)
        if (
            self.parent_reader is not parent
            or self.source is not source
            or self.records is not records
            or records != roster
            or (self.scope, self.run_id, self.deadline, self.depth) != (scope, run_id, deadline, 0)
            or parent.native_operation is not operation
            or parent.native_control_operation is not None
            or parent.native_producer_operation is not None
            or reader.native_operation is not operation
            or reader.native_control_operation is not control
            or reader.native_producer_operation is not None
            or not parent.unchanged()
            or (reader is not parent and not reader.unchanged())
        ):
            raise ValueError("native stage Original role, roster or held packet changed during lookup")
        remaining(deadline)
        return children

    def _live_direct_children(self, reader: SnapshotReader) -> list[dict[str, Any]]:
        """Scan every directly owned packet inside one fresh, synchronous Source boundary."""
        from infrastructure.reporting.native_format_acceptance_evidence import _file
        from infrastructure.reporting.native_tool_producer import current_native_producer_operation

        owner = current_native_producer_operation()
        if owner is None:
            raise ValueError("native stage lookup requires its actual live producer")
        parent, source, root = self.parent_reader, self.source, reader.root
        scope, run_id, deadline, records = self.scope, self.run_id, self.deadline, self.records
        remaining(deadline)
        validate_artifact_bindings(list(records))
        roster = tuple(dict(row) for row in records)
        stage_scope = owner._stage_scope
        tools, children = owner._tools, owner._stage_children
        tool_rows = {name: (item, tuple(vars(item).items())) for name, item in tools.items()}
        child_rows, child_values = dict(children), copy.deepcopy(children)

        def check_custody() -> None:
            if (
                current_native_producer_operation() is not owner
                or owner.source is not source
                or owner.run_id != run_id
                or owner.deadline != deadline
                or owner._stage_scope is not stage_scope
                or self.source is not source
                or self.parent_reader is not parent
                or self.records is not records
                or records != roster
                or (self.scope, self.run_id, self.deadline, self.depth) != (scope, run_id, deadline, 0)
                or root != source.bindings.current_root
                or parent.root != root
                or parent.native_operation is not None
                or parent.native_control_operation is not None
                or parent.native_producer_operation is not owner
                or reader.root != root
                or reader.native_operation is not None
                or reader.native_producer_operation is not owner
                or (reader is not parent and reader.native_control_operation is not self)
                or owner._tools is not tools
                or owner._stage_children is not children
                or len(tools) != len(tool_rows)
                or any(
                    tools.get(name) is not item or tuple(vars(item).items()) != row
                    for name, (item, row) in tool_rows.items()
                )
                or any(children.get(name) is not item for name, item in child_rows.items())
                or children != child_values
            ):
                raise ValueError("native stage role or live registry changed during direct lookup")
            remaining(deadline)

        check_custody()
        held = SnapshotReader(root)
        results = []

        def scan() -> None:
            check_custody()
            if not reader.unchanged():
                raise ValueError("native stage selected bytes changed before direct lookup")
            closed = {row["path"]: row["sha256"] for row in owner._stage_children_data(held)}
            descriptor = json.loads(source._descriptor_data(scope, deadline=deadline))
            directory = owner._stage_scope_directory_data(scope).relative_to(root).as_posix()
            for packet_binding in roster:
                remaining(deadline)
                if closed.get(packet_binding["path"]) != packet_binding["sha256"]:
                    raise ValueError("native stage packet was never closed by its actual live parent factory")
                packet = _file(packet_binding, reader).json_object()
                original = child_values[packet_binding["path"]]
                if (
                    original["sha256"] != packet_binding["sha256"]
                    or original["value"] != packet
                    or original["process_binding"] != packet["process_artifact"]
                ):
                    raise ValueError("native stage direct packet differs from the held parent registration")
                process = _file(packet["process_artifact"], parent).json_object()
                owner._validate_tool_data(packet["process_artifact"], process, parent, run_id=run_id)
                authority = validate_stage_child_packet(
                    source,
                    packet,
                    reader,
                    process=process,
                    source_record=descriptor,
                    parent_pid=owner.owner_pid,
                    parent_directory=directory,
                    original_deadline=owner.deadline,
                    deadline=deadline,
                )
                spec = authority["specification"]
                if spec["scope"] != scope or spec["run_id"] != run_id:
                    raise ValueError("native stage authenticated packet belongs to another scope/globalnative run")
                results.append({**authority, "operation": self})
            check_custody()

        active = _LIVE_STAGE_GUARD.get()
        if active is not None and active[0] is owner and active[1] is source:
            scan()
        else:
            with owner._verification_guard(parent, run_id=run_id, deadline=deadline):
                scan()
        # Git and SDK closing calls can expose changes in ignored evidence directories.
        if not held.unchanged() or not parent.unchanged() or not reader.unchanged():
            raise ValueError("native stage direct evidence changed during final Source closure")
        check_custody()
        return results

    def authenticate_artifact(
        self,
        selected_binding: dict[str, Any],
        reader: SnapshotReader,
        *,
        run_id: str,
        required_sdk_modules: tuple[str, ...],
    ) -> dict[str, Any]:
        return self.authenticate_artifacts(
            (selected_binding,), reader, run_id=run_id, required_sdk_modules=required_sdk_modules
        )[0]

    def authenticate_artifacts(
        self,
        selected_bindings: tuple[dict[str, str], ...],
        reader: SnapshotReader,
        *,
        run_id: str,
        required_sdk_modules: tuple[str, ...],
    ) -> tuple[dict[str, Any], ...]:
        """Resolve fixed same-role requests together. No later call reuses this traversal."""
        from infrastructure.reporting.native_format_acceptance_evidence import _file

        if type(self) is not NativeStageChildReaderOperation or reader.native_control_operation is not self:
            raise ValueError("native stage nested tool needs the genuine stage reader")
        if run_id != self.run_id:
            raise ValueError("native stage nested ToolAPI belongs to another global native run")
        if type(selected_bindings) is not tuple or not 0 < len(selected_bindings) <= MAX_EXECUTIONS:
            raise ValueError("native stage tool selection must be a fixed nonempty roster")
        validate_artifact_bindings(list(selected_bindings))
        deadline = self.deadline
        remaining(deadline)
        selected = tuple(_file(item, reader) for item in selected_bindings)
        requested = {(item.relative, item.sha256) for item in selected}

        def owners(children: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
            matches = {}
            for child in children:
                remaining(deadline)
                observed = child["event"].json_object()
                for row in (*observed["nested_tool_artifacts"], *observed["stage_artifacts"]):
                    key = (row["path"], row["sha256"])
                    if key in requested:
                        if key in matches:
                            raise ValueError("native stage nested tool needs one actually retained genuine child owner")
                        matches[key] = child
            return matches

        matches = owners(self._direct_children(reader))
        if len(matches) != len(requested):
            matches = owners([child for _, child in self._authenticated_descendants(reader)])
        if len(matches) != len(requested):
            raise ValueError("native stage nested tool needs one actually retained genuine child owner")
        results = []
        for selected_binding, item in zip(selected_bindings, selected, strict=True):
            remaining(deadline)
            if selected_binding != binding(item) or _file(selected_binding, reader) is not item:
                raise ValueError("native stage selected bytes changed during lookup")
            authority = matches[item.relative, item.sha256]
            _check_nested_tool_data(authority, item, required_sdk_modules)
            results.append({**authority, "event": item})
        if reader.native_control_operation is not self or self.run_id != run_id or not reader.unchanged():
            raise ValueError("native stage nested tool custody changed during lookup")
        remaining(deadline)
        return tuple(results)


@contextmanager
def live_stage_source_interval(
    owner: object,
    reader: SnapshotReader,
    *,
    run_id: str,
    deadline: float,
) -> Iterator[None]:
    """Bracket fixed synchronous live stage DATA checks in one fresh Source guard."""
    from infrastructure.reporting.native_tool_producer import (
        NativeProducerOperation,
        current_native_producer_operation,
    )

    if type(owner) is not NativeProducerOperation or not isinstance(reader, SnapshotReader):
        raise ValueError("live stage Source interval requires the actual producer owner and held reader")
    source = owner.source
    if (
        current_native_producer_operation() is not owner
        or reader.root != source.bindings.current_root
        or reader.native_operation is not None
        or reader.native_producer_operation is not owner
        or run_id != owner.run_id
        or type(deadline) not in (int, float)
        or not math.isfinite(deadline)
        or not deadline <= owner.deadline
    ):
        raise ValueError("live stage Source interval differs from its actual owner, reader, run or clock")
    if _LIVE_STAGE_GUARD.get() is not None:
        raise ValueError("live stage Source intervals cannot nest")
    with owner._verification_guard(reader, run_id=run_id, deadline=deadline):
        token = _LIVE_STAGE_GUARD.set((owner, source))
        try:
            yield
        finally:
            _LIVE_STAGE_GUARD.reset(token)


@contextmanager
def stage_live_source_interval(
    stage: NativeStageChildReaderOperation,
    reader: SnapshotReader,
) -> Iterator[None]:
    """Bracket fixed live stage DATA checks across repeated authenticated lookups."""
    from infrastructure.reporting.native_tool_producer import current_native_producer_operation

    if type(stage) is not NativeStageChildReaderOperation or not isinstance(reader, SnapshotReader):
        raise ValueError("stage Source interval requires the actual stage role and held reader")
    owner = current_native_producer_operation()
    enclosing = stage.parent_reader
    if (
        owner is None
        or enclosing.native_producer_operation is not owner
        or enclosing.native_operation is not None
        or enclosing.native_control_operation is not None
        or owner.source is not stage.source
        or owner.run_id != stage.run_id
        or owner.deadline != stage.deadline
        or reader.root != stage.source.bindings.current_root
        or reader.native_producer_operation is not owner
        or reader.native_operation is not None
        or reader.native_control_operation is not stage
    ):
        raise ValueError("stage Source interval differs from its actual live producer, role, reader or clock")
    with live_stage_source_interval(owner, enclosing, run_id=stage.run_id, deadline=stage.deadline):
        stage.verify(reader)
        yield
        stage.verify(reader)
