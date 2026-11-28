"""Hold the two fixed Web Mermaid Pandoc readers under native Stage custody."""

from __future__ import annotations

import inspect
import os
import secrets
import sys
from pathlib import Path
from types import CodeType
from typing import TYPE_CHECKING, Any

from infrastructure.core.bytecode_audit import canonical_code
from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.project.public_reference_git import remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.rendering._web_mermaid_source import web_mermaid_parser_arguments
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_source_external_admission import NativeSourceContext
    from infrastructure.reporting.native_stage_child_custody import NativeStageChildReaderOperation
    from infrastructure.reporting.native_tool_producer import NativeProducerOperation

SCHEMA = "template-source-native-web-mermaid-parser-v1"
FIELDS = frozenset(
    {"schema_version", "scope", "run_id", "owner_pid", "source_binding", "source", "command", "cwd", "tool_artifacts"}
)
PURPOSES = ("source-web-mermaid-markdown", "source-web-mermaid-positioned")
_CALLER = "rendering/web_renderer.py"
_MODULES = (_CALLER, "reporting/native_web_mermaid_source_call.py", "rendering/_web_mermaid_source.py")
CANONICAL_SOURCE_RELATIVE = Path("output/web/_combined_manuscript.md")
FROZEN_SOURCE_NAME = "web-canonical-source.md"


def _binding(item: ArtifactSnapshot) -> dict[str, str]:
    return {"path": item.relative, "sha256": item.sha256}


def verify_web_renderer_caller(owner: NativeProducerOperation) -> None:
    """Admit the actual selected SDK render method at either Web call site."""
    relative = f"infrastructure/{_CALLER}"
    source = owner.source.current_source_reader.read(relative).content
    if source != owner.source.reference.read(relative):
        raise ValueError("Web renderer launch caller differs from independently held Source")
    filename = str(owner.source.bindings.selected_sdk_package_root / _CALLER)
    body = compile(source, filename, "exec", dont_inherit=True, optimize=sys.flags.optimize)
    classes = [code for code in body.co_consts if isinstance(code, CodeType) and code.co_name == "WebRenderer"]
    methods = [
        code
        for cls in classes
        for code in cls.co_consts
        if isinstance(code, CodeType) and code.co_name == "render_combined"
    ]
    frame = inspect.currentframe()
    caller = frame.f_back.f_back if frame is not None and frame.f_back is not None else None
    if (
        len(methods) != 1
        or caller is None
        or caller.f_code.co_filename != filename
        or canonical_code(caller.f_code) != canonical_code(methods[0])
    ):
        raise ValueError("Web renderer launch requires its actual fixed selected SDK caller")


def run_source_native_web_mermaid_parsers(canonical: Path) -> tuple[bytes, bytes]:
    """Parse the same confined private stdin twice under the actual Web stage."""
    from infrastructure.reporting.native_stage_child import current_native_stage_directory, retain_native_stage_artifact
    from infrastructure.reporting.native_tool_producer import NativeProducerOperation, current_native_producer_operation

    owner = current_native_producer_operation()
    if type(owner) is not NativeProducerOperation:
        raise ValueError("Web Mermaid parsing requires the live Source-admitted stage owner")
    root = owner.source.bindings.current_root
    reader = SnapshotReader(root, native_producer_operation=owner)
    owner.verify(reader, run_id=owner.run_id, deadline=owner.deadline)
    verify_web_renderer_caller(owner)
    canonical = canonical.absolute()
    matches = [
        scope for scope in PUBLIC_PROJECT_NAMES if canonical == root / "projects" / scope / CANONICAL_SOURCE_RELATIVE
    ]
    if len(matches) != 1:
        raise ValueError("Web Mermaid parser input differs from its fixed canonical Source path")
    scope = matches[0]
    stage = current_native_stage_directory(require_render=True, expected_scope=scope)
    if stage is None:
        raise ValueError("Web Mermaid parsing requires the actual Source-admitted render stage")
    held = reader.read(canonical.relative_to(root).as_posix())
    runtime = CitationRuntime(
        root,
        stage / ("web-mermaid-parser-" + secrets.token_hex(12)),
        env=dict(os.environ),
        deadline=owner.deadline,
        run_id=owner.run_id,
    )
    stdin = runtime.freeze(FROZEN_SOURCE_NAME, held.content)
    tools = [
        runtime.tool("pandoc", list(arguments), purpose, stdin_path=stdin)
        for arguments, purpose in zip(web_mermaid_parser_arguments(), PURPOSES, strict=True)
    ]
    packet = write_json(
        root,
        runtime.directory / "parsers.json",
        {
            "schema_version": SCHEMA,
            "scope": scope,
            "run_id": owner.run_id,
            "owner_pid": owner.owner_pid,
            "source_binding": [owner.source.reference.commit, owner.source.reference.source_identity],
            "source": _binding(reader.read(stdin.relative_to(root).as_posix())),
            "command": tools[-1]["command"],
            "cwd": str(runtime.directory),
            "tool_artifacts": list(runtime.tools),
        },
    )
    retained = reader.read(packet["path"])
    result = validate_web_mermaid_parser_data(
        owner.source,
        retained.json_object(),
        reader,
        scope=scope,
        run_id=owner.run_id,
        owner_pid=owner.owner_pid,
        original_root_label=root,
    )
    retain_native_stage_artifact(retained, tool_artifacts=runtime.tools)
    runtime.unchanged()
    owner.verify(reader, run_id=owner.run_id, deadline=owner.deadline)
    remaining(owner.deadline)
    return result[0], result[1]


def validate_web_mermaid_parser_data(
    source: NativeSourceContext,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    scope: str,
    run_id: str,
    owner_pid: int,
    original_root_label: Path,
) -> tuple[bytes, bytes, tuple[str, str]]:
    """Check closed packet DATA after or before the separate actual ToolAPI checks."""
    if (
        set(raw) != FIELDS
        or raw["schema_version"] != SCHEMA
        or raw["scope"] != scope
        or raw["run_id"] != run_id
        or raw["owner_pid"] != owner_pid
        or raw["source_binding"] != [source.reference.commit, source.reference.source_identity]
        or not isinstance(raw["tool_artifacts"], list)
        or len(raw["tool_artifacts"]) != len(PURPOSES)
    ):
        raise ValueError("Web Mermaid parser packet changed its exact stage, owner or Source role")
    held = _file(raw["source"], reader)
    original = original_root_label / held.relative
    if original.name != FROZEN_SOURCE_NAME or str(original.parent) != raw["cwd"]:
        raise ValueError("Web Mermaid parser does not own its one fixed private stdin role")
    outputs = []
    executable: tuple[str, str] | None = None
    for selected, arguments, purpose in zip(
        raw["tool_artifacts"], web_mermaid_parser_arguments(), PURPOSES, strict=True
    ):
        tool = _file(selected, reader).json_object()
        identity = (tool["executable"], tool["executable_sha256"])
        native = _file(tool["native_process_artifact"], reader).json_object()
        stdin = native.get("stdin_input_before", {})
        if (
            tool["tool"] != "pandoc"
            or tool["purpose"] != purpose
            or tool["cwd"] != raw["cwd"]
            or tool["owner_pid"] != owner_pid
            or tool["run_id"] != run_id
            or tool["command"] != [identity[0], *arguments]
            or (executable is not None and identity != executable)
            or tool["exit_code"] != 0
            or tool["original_exit_code"] != 0
            or tool["timed_out"] is not False
            or tool["custody_refused"] is not False
            or tool["diagnostic"]
            or stdin.get("path") != str(original)
            or stdin.get("sha256") != held.sha256
            or stdin.get("bytes") != len(held.content)
            or stdin != native.get("stdin_input_after")
        ):
            raise ValueError("Web Mermaid parser differs from the two actual fixed Pandoc stdin roles")
        executable = identity
        output = tool["raw_stdout"]
        item = _file({name: output[name] for name in ("path", "sha256")}, reader)
        outputs.append(item.content)
    if raw["command"] != tool["command"] or executable is None:
        raise ValueError("Web Mermaid parser packet does not retain its actual final parser command")
    return outputs[0], outputs[1], executable


def replay_source_native_web_mermaid_parsers(
    selected: dict[str, str],
    reader: SnapshotReader,
    stage: NativeStageChildReaderOperation,
) -> tuple[ArtifactSnapshot, bytes, bytes, tuple[str, str]]:
    """Authenticate the genuine parser stage and its actual supervised ToolAPI."""
    from infrastructure.reporting.native_tool_replay import validate_original_native_tool

    authority = stage.authenticate_artifact(selected, reader, run_id=stage.run_id, required_sdk_modules=_MODULES)
    raw = authority["event"].json_object()
    first, second, executable = validate_web_mermaid_parser_data(
        stage.source,
        raw,
        reader,
        scope=stage.scope,
        run_id=stage.run_id,
        owner_pid=authority["process"]["pid"],
        original_root_label=Path(authority["source"]["current_mirror"]["root"]),
    )
    for binding in raw["tool_artifacts"]:
        validate_original_native_tool(
            binding,
            _file(binding, reader).json_object(),
            reader,
            run_id=stage.run_id,
            required_sdk_modules=_MODULES,
        )
    held = _file(raw["source"], reader)
    if held.path.parent != Path(reader.root / selected["path"]).parent or not reader.unchanged():
        raise ValueError("Web Mermaid native parser input changed or escaped its actual Stage packet")
    return held, first, second, executable
