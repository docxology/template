"""Supervise browser, slide, PDF, Office, EPUB and projection fixtures.

Each baseline or mutant gets a fresh audited SDK process. Its enclosing owner
holds the actual exit. Only that child's sealed observation can nominate its
nested converters, parsers and rasterizers for portable replay.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_checks import NativeToolUnavailable, native_tool_record
from infrastructure.reporting.native_format_acceptance_contracts import (
    create_private_native_directory,
    native_deadline_guard,
    native_environment,
)
from infrastructure.reporting.native_print_child_custody import (
    FIXTURE_ROLE,
    FixtureControlReaderOperation,
    _ControlRole,
)
from infrastructure.reporting.native_source_provider_bootstrap import format_selected_sdk_native_bootstrap
from infrastructure.reporting.native_tool_producer import current_native_producer_operation, native_producer_operation
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

_EPUB_OPTIONS = ["--epubcheck-jar", "--java-executable", "--frozen-engine"]
_OBSERVATION = "control-observation.json"


def _roster(kind: str) -> dict[str, str | None]:
    """Keep the ordered source rosters and each independent positive control."""
    if kind == "pdf":
        from infrastructure.reporting.native_format_pdf_oracles import PDF_CONTROL_CODES

        return PDF_CONTROL_CODES
    if kind in {"docx", "pptx"}:
        from infrastructure.reporting.native_office_observer import OFFICE_CONTROL_CODES, PPTX_CONTROL_CODES

        return OFFICE_CONTROL_CODES if kind == "docx" else PPTX_CONTROL_CODES
    if kind == "epub":
        from infrastructure.reporting.native_epub_observer import EPUB_CONTROL_CODES

        return EPUB_CONTROL_CODES
    if kind == "projection":
        from infrastructure.reporting.native_projection_checks import PROJECTION_CONTROL_CODES

        return PROJECTION_CONTROL_CODES
    raise ValueError("unknown native fixture roster")


def _producer_role(kind: str) -> tuple[_ControlRole, dict[str, str | None]]:
    """Select a fixed launch and roster without widening the basic fixture worker."""
    if kind in {"html", "html_semantic"}:
        from infrastructure.reporting.native_format_browser_child import _role

        return _role(kind == "html_semantic")
    if kind == "slide_source":
        from infrastructure.reporting.native_print_child_custody import _SLIDE_ROLE
        from infrastructure.reporting.native_slide_controls import SLIDE_CONTROL_CODES

        return _SLIDE_ROLE, SLIDE_CONTROL_CODES
    return FIXTURE_ROLE, _roster(kind)


def _child_deadline(deadline: float) -> float:
    """Budget the complete child, including its separately bounded native tools."""
    return min(deadline, time.monotonic() + 600.0)


def _control_leaf(kind: str, ordinal: int, name: str) -> str:
    if kind == "html":
        return f"browser-control-{name}"
    if kind == "html_semantic":
        return f"browser-semantic-{name}"
    if kind == "slide_source":
        return f"slide-source-control-{ordinal}"
    return f"{kind}-control-{ordinal}"


def _check_arguments(kind: str, arguments: list[str]) -> None:
    if kind != "epub":
        if arguments != []:
            raise ValueError("only EPUB controls may nominate a validator")
    elif (
        not isinstance(arguments, list)
        or len(arguments) != 6
        or arguments[::2] != _EPUB_OPTIONS
        or any(
            not isinstance(path, str) or "\0" in path or not Path(path).is_absolute() or ".." in Path(path).parts
            for path in arguments[1::2]
        )
    ):
        raise ValueError("EPUB control requires its exact validator, Java and frozen bundle nominations")


def _epub_arguments(
    root: Path,
    directory: Path,
    jar: Path | None,
    java: Path | None,
    frozen: Path | None,
    deadline: float,
) -> list[str]:
    from infrastructure.reporting.native_epub_observer import bind_epubcheck_engine, freeze_epubcheck_bundle

    if jar is None or java is None:
        raise NativeToolUnavailable("EPUB control requires an admitted EPUBCheck JAR and Java runtime")
    engine = bind_epubcheck_engine(jar, java, deadline=deadline)
    if frozen is None:
        frozen = freeze_epubcheck_bundle(root, directory, engine, deadline=deadline).parent
    SnapshotReader(root).public_path((frozen / Path(engine["jar"]).name).relative_to(root).as_posix())
    return ["--epubcheck-jar", engine["jar"], "--java-executable", engine["java"], "--frozen-engine", str(frozen)]


def _check_observation(kind: str, name: str, finding: str | None, spec: dict[str, Any], raw: dict[str, Any]) -> None:
    """A setup error or a different native diagnosis cannot satisfy a negative."""
    code = raw["exit_code" if kind == "pdf" else "oracle_exit_code"]
    if raw["name"] != name or type(code) is not int or code != spec["expected_exit"]:
        raise ValueError("fixture observation differs from its original signed outcome")
    if kind in {"html", "html_semantic"}:
        if kind == "html":
            from infrastructure.reporting.native_format_browser_oracles import require_browser_control_result

            schema = "template-native-browser-valid-control-v1"
            result = require_browser_control_result(name, raw["observation"])
        else:
            from infrastructure.reporting.native_format_browser_semantic_controls import require_semantic_control_result

            schema = "template-native-browser-semantic-control-v1"
            result = require_semantic_control_result(name, raw["observation"])
        if raw["schema_version"] != schema or raw["run_id"] != spec["run_id"] or result != code:
            raise ValueError("browser fixture differs from its sealed native diagnostic")
        return
    if kind == "pdf":
        from infrastructure.reporting.native_format_pdf_oracles import (
            PDF_CONTROL_SCHEMA,
            pdf_control_payload,
            require_pdf_control_result,
        )

        if (
            raw["schema_version"] != PDF_CONTROL_SCHEMA
            or raw["content_contract"] != pdf_control_payload()
            or raw["run_id"] != spec["run_id"]
            or require_pdf_control_result(name, raw["pdf_content"]) != code
        ):
            raise ValueError("PDF fixture differs from its actual source-owned oracle")
        return
    if kind == "epub":
        conversion = raw["conversion"]
        engine = conversion["engine"]
        mirror = Path(spec["source"]["current_mirror"]["root"])
        frozen = (mirror / conversion["consumed_jar"]["path"]).parent
        if spec["epub_arguments"][1::2] != [engine["jar"], engine["java"], str(frozen)]:
            raise ValueError("EPUB fixture differs from its actual original validator or consumed bundle")
        observations = [raw["spine"], raw["layout"]]
    elif kind in {"projection", "slide_source"}:
        if kind == "slide_source" and raw["schema_version"] != "template-native-slide-source-valid-control-v1":
            raise ValueError("slide observation belongs to a different native role")
        observations = [raw["observation"]]
    else:
        if raw["kind"] != kind:
            raise ValueError("Office fixture belongs to a different format")
        observations = [raw["layout"]["observation"]]
    codes = {item["code"] for observed in observations for item in observed["findings"]}
    if (
        raw["expected_code"] != finding
        or any(observed["blockers"] for observed in observations)
        or (finding is None and (codes or any(observed["status"] != "pass" for observed in observations)))
        or (finding is not None and (finding not in codes or not any(o["status"] == "fail" for o in observations)))
    ):
        raise ValueError("native fixture did not reach the intended source or layout diagnostic")


def _fixture_data(
    reader: SnapshotReader,
    leaf: Path,
    kind: str,
    name: str,
    finding: str | None,
    spec: dict[str, Any],
    native: dict[str, Any],
    raw: dict[str, Any],
    original_deadline: float,
) -> None:
    role, _ = _producer_role(kind)
    if role is FIXTURE_ROLE:
        _check_arguments(kind, spec["epub_arguments"])
        if spec["kind"] != kind:
            raise ValueError("fixture belongs to a different original format")
    if (
        spec["schema_version"] != role.schema
        or spec["expected_exit"] != int(finding is not None)
        or spec["directory"] != leaf.relative_to(reader.root).as_posix()
        or spec["implementation"]["path"] != (leaf / "implementation.json").relative_to(reader.root).as_posix()
        or spec["caller_deadline_monotonic"] != original_deadline
        or spec["deadline_monotonic"] != native["original_deadline_monotonic"]
    ):
        raise ValueError("fixture differs from its original format, directory, roster or clock")
    _check_observation(kind, name, finding, spec, raw)


def _verify_produced_fixture(
    item: dict[str, Any],
    parent: SnapshotReader,
    leaf: Path,
    scope: str,
    kind: str,
    ordinal: int,
    *,
    run_id: str,
    deadline: float,
) -> None:
    """Check one completed child in one interval. No launch or replay can borrow it."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_print_child_custody import _child_record_data

    owner = current_native_producer_operation()
    source = owner.source if owner is not None else None
    role, roster = _producer_role(kind)
    selected = tuple(roster.items())
    if type(ordinal) is not int or not 0 <= ordinal < len(selected):
        raise ValueError("invalid producer control ordinal")
    name, finding = selected[ordinal]
    if (
        owner is None
        or source is None
        or parent.native_producer_operation is not owner
        or parent.native_operation is not None
        or parent.native_control_operation is not None
        or owner.deadline != deadline
        or owner.run_id != run_id
        or leaf.name != _control_leaf(kind, ordinal, name)
        or item["name"] != name
        or set(item)
        != {"name", "artifact", "process_artifact", "specification_artifact", "closure_artifact", "original_exit_code"}
    ):
        raise ValueError("fixture child requires its live original producer, role, run and clock")
    registry = owner._tools
    tools = tuple(registry.items())
    frozen = json.dumps(item, sort_keys=True, allow_nan=False)
    with owner._verification_guard(parent, run_id=run_id, deadline=deadline):
        process_file = _file(item["process_artifact"], parent)
        process = process_file.json_object()
        owner._validate_tool_data(item["process_artifact"], process, parent, run_id=run_id)
        spec, native, observed, _ = _child_record_data(
            item,
            parent,
            source=source,
            scope=scope,
            run_id=run_id,
            deadline=deadline,
            role=role,
            process_path=process_file.path,
            process=process,
            source_record=json.loads(source._descriptor_data(scope, deadline=deadline)),
            parent_pid=owner.owner_pid,
            original_deadline=deadline,
        )
        _fixture_data(parent, leaf, kind, name, finding, spec, native, observed.json_object(), deadline)
    closing_role, closing_roster = _producer_role(kind)
    if (
        current_native_producer_operation() is not owner
        or owner.source is not source
        or owner._tools is not registry
        or len(registry) != len(tools)
        or any(registry.get(key) is not value for key, value in tools)
        or parent.native_producer_operation is not owner
        or parent.native_operation is not None
        or parent.native_control_operation is not None
        or json.dumps(item, sort_keys=True, allow_nan=False) != frozen
        or closing_role is not role
        or tuple(closing_roster.items()) != selected
        or not parent.unchanged()
    ):
        raise ValueError("fixture changed during its closing producer and original tool checks")
    remaining(deadline)


@contextmanager
def replay_fixture(
    item: dict[str, Any],
    reader: SnapshotReader,
    directory: Path,
    scope: str,
    kind: str,
    ordinal: int,
    *,
    run_id: str,
    deadline: float,
    original_deadline: float,
) -> Iterator[tuple[SnapshotReader, dict[str, Any], dict[str, Any]]]:
    """Hold one authenticated child for the duration of independent tool replay."""
    from infrastructure.reporting.native_format_joint_source import _reader_operation

    roster = tuple(_roster(kind).items())
    if (
        type(ordinal) is not int
        or not 0 <= ordinal < len(roster)
        or type(original_deadline) not in (float, int)
        or not math.isfinite(original_deadline)
        or original_deadline <= 0
    ):
        raise ValueError("invalid native fixture ordinal or original clock")
    name, finding = roster[ordinal]
    if not isinstance(item, dict) or item.get("name") != name:
        raise ValueError("native fixture control was omitted, swapped or reordered")
    leaf = directory / f"{kind}-control-{ordinal}"
    # The signed producer closes its own child separately. Only the external
    # reader can authenticate the original and open the nested tool graph.
    operation = _reader_operation(reader)
    source = operation.source
    producer = reader.native_producer_operation
    context = FixtureControlReaderOperation(source, reader, [item], scope=scope, run_id=run_id, deadline=deadline)
    child = SnapshotReader(
        reader.root, native_operation=operation, native_control_operation=context, operation_deadline=deadline
    )
    try:
        authority = context.child(item, child)
        spec = authority["specification"]
        raw = authority["event"].json_object()
        _fixture_data(reader, leaf, kind, name, finding, spec, authority["process"], raw, original_deadline)
        yield child, raw, spec
        if (
            child.native_control_operation is not context
            or child.native_operation is not operation
            or child.native_producer_operation is not None
            or reader.native_operation is not operation
            or reader.native_producer_operation is not producer
        ):
            raise ValueError("native fixture reader lost its actual original owner")
        context.verify(child)
        reader.retain_child_snapshots(child)
    finally:
        child.native_control_operation = None


def supervise_fixture_controls(
    root: Path,
    directory: Path,
    scope: str,
    kind: str,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    interpreter: Path,
    epubcheck_jar: Path | None = None,
    java_executable: Path | None = None,
    frozen_epub_engine: Path | None = None,
    verified: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Run every baseline and mutant under the original worker's live ToolAPI."""
    _roster(kind)  # Only the original fixture worker's own formats are admitted here.
    return _supervise_controls(
        root,
        directory,
        scope,
        kind,
        env=env,
        deadline=deadline,
        run_id=run_id,
        interpreter=interpreter,
        epubcheck_jar=epubcheck_jar,
        java_executable=java_executable,
        frozen_epub_engine=frozen_epub_engine,
        verified=verified,
    )


def _supervise_controls(
    root: Path,
    directory: Path,
    scope: str,
    kind: str,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    interpreter: Path,
    epubcheck_jar: Path | None = None,
    java_executable: Path | None = None,
    frozen_epub_engine: Path | None = None,
    verified: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Launch only the Source-selected role. Authenticate each sealed result before progressing."""
    role, roster = _producer_role(kind)
    selected_roster = tuple(roster.items())
    owner = current_native_producer_operation()
    if (
        owner is None
        or owner.source.bindings.current_root != root
        or owner.run_id != run_id
        or owner.deadline != deadline
    ):
        if kind == "slide_source":
            raise ValueError("slide controls require this actual live Source/tool owner and unchanged clock")
        if kind in {"html", "html_semantic"}:
            raise ValueError("browser controls require the actual original live Source owner/run/clock")
        raise ValueError("native fixtures require the original live Source owner, run and clock")
    parent = SnapshotReader(root, native_producer_operation=owner, operation_deadline=deadline)
    owner.verify(parent, run_id=run_id, deadline=deadline)
    source = owner.source
    selected = json.loads(source.bindings.expected_implementation_bytes)
    runtime = selected["runtime_environment"]
    if (
        not interpreter.is_absolute()
        or str(interpreter) != runtime["python_launcher"]
        or str(interpreter.resolve(strict=True)) != runtime["python_executable"]
    ):
        raise ValueError("fixture launcher differs from the admitted selected SDK runtime")
    arguments = (
        _epub_arguments(root, directory, epubcheck_jar, java_executable, frozen_epub_engine, deadline)
        if kind == "epub"
        else []
    )
    _check_arguments(kind, arguments)
    hook = source.current_source_reader.read("infrastructure/core/bytecode_audit.py").content
    if hashlib.sha256(hook).hexdigest() != selected["files"]["infrastructure/core/bytecode_audit.py"]:
        raise ValueError("fixture child audit hook differs from the admitted installed SDK")
    if verified is not None and (type(verified) is not list or verified):
        raise ValueError("native fixture prefix must be empty on entry")
    records = verified if verified is not None else []
    for ordinal, (name, finding) in enumerate(selected_roster):
        remaining(deadline)
        child_deadline = _child_deadline(deadline)
        leaf = directory / _control_leaf(kind, ordinal, name)
        create_private_native_directory(root, leaf)
        create_private_native_directory(root, leaf / "closure")
        identity = (leaf / "closure").stat()
        implementation_path = leaf / "implementation.json"
        atomic_write_bytes_confined(
            root, implementation_path, source.bindings.expected_implementation_bytes, mode=0o600
        )
        implementation = parent.read(implementation_path.relative_to(root).as_posix())
        expected = int(finding is not None)
        spec = write_json(
            root,
            leaf / "specification.json",
            {
                "schema_version": role.schema,
                "scope": scope,
                **({"kind": kind, "epub_arguments": arguments} if role is FIXTURE_ROLE else {}),
                "name": name,
                "run_id": run_id,
                "directory": leaf.relative_to(root).as_posix(),
                "source": json.loads(source.descriptor(scope, deadline=child_deadline)),
                "implementation": {"path": implementation.relative, "sha256": implementation.sha256},
                "expected_exit": expected,
                "parent_pid": os.getpid(),
                "parent_platform": platform.system(),
                "deadline_monotonic": child_deadline,
                "caller_deadline_monotonic": deadline,
                "closure_identity": [identity.st_dev, identity.st_ino],
            },
        )
        # descriptor() checked Source. Recheck the parent observations held
        # across earlier controls before this child can start.
        current_role, current_roster = _producer_role(kind)
        if current_role is not role or tuple(current_roster.items()) != selected_roster or not parent.unchanged():
            raise ValueError("producer inputs changed before launching the next control")
        bootstrap = format_selected_sdk_native_bootstrap(
            hook,
            source.bindings.selected_sdk_package_root,
            (),
            implementation_path,
            implementation.sha256,
            leaf / "closure",
            (identity.st_dev, identity.st_ino),
            child_deadline,
            required_worker_module=role.worker,
        )
        process = native_tool_record(
            root,
            leaf,
            str(interpreter),
            [
                "-I",
                "-c",
                bootstrap,
                "--root",
                str(root),
                "--specification",
                spec["path"],
                "--specification-sha256",
                spec["sha256"],
                "--implementation-sha256",
                implementation.sha256,
                "--deadline",
                repr(child_deadline),
                "--run-id",
                run_id,
            ],
            env=env,
            deadline=child_deadline,
            phase_deadline=child_deadline,
            run_id=run_id,
            purpose=role.purpose,
            preserve_nominated_launcher=True,
        )
        if role is FIXTURE_ROLE and process["original_exit_code"] == 75:
            raise NativeToolUnavailable(f"actual {kind} fixture {name} requires its native engine")
        if process["exit_code"] != expected or process["original_exit_code"] != expected:
            raise ValueError(f"actual {kind} fixture {name} did not preserve its intended native exit")
        observation = parent.read((leaf / _OBSERVATION).relative_to(root).as_posix())
        closure = parent.read((leaf / "closure/receipt.json").relative_to(root).as_posix())
        item = {
            "name": name,
            "artifact": {"path": observation.relative, "sha256": observation.sha256},
            "process_artifact": process["artifact"],
            "specification_artifact": spec,
            "closure_artifact": {"path": closure.relative, "sha256": closure.sha256},
            "original_exit_code": process["original_exit_code"],
        }
        _verify_produced_fixture(item, parent, leaf, scope, kind, ordinal, run_id=run_id, deadline=deadline)
        closing_role, closing_roster = _producer_role(kind)
        if closing_role is not role or tuple(closing_roster.items()) != selected_roster:
            raise ValueError("producer roster changed while running a control")
        # Retain only records whose complete closing checks also succeeded.
        records.append(item)
    return records


def _execute(root: Path, leaf: Path, spec: dict[str, Any], *, run_id: str, deadline: float) -> int:
    kind, name = spec["kind"], spec["name"]
    output = leaf / _OBSERVATION
    if kind == "pdf":
        from infrastructure.reporting.native_format_worker_controls import run_pdf_oracle_control

        return run_pdf_oracle_control(root, output, name, run_id, deadline)
    env = native_environment(root, Path(sys.executable), leaf)
    if kind in {"docx", "pptx"}:
        from infrastructure.reporting.native_office_observer import run_office_control

        raw = run_office_control(root, leaf, kind, name, env=env, deadline=deadline, run_id=run_id)
    elif kind == "epub":
        from infrastructure.reporting.native_epub_observer import run_epub_control

        jar, java, frozen = map(Path, spec["epub_arguments"][1::2])
        raw = run_epub_control(
            root,
            leaf,
            name,
            env=env,
            deadline=deadline,
            run_id=run_id,
            epubcheck_jar=jar,
            java_executable=java,
            frozen_engine=frozen,
        )
    elif kind == "projection":
        from infrastructure.reporting.native_projection_checks import run_projection_control

        raw = run_projection_control(root, leaf, name, env=env, deadline=deadline, run_id=run_id)
    else:
        raise ValueError("unknown native fixture child role")
    write_json(root, output, raw)
    code = raw["oracle_exit_code"]
    if type(code) is not int:
        raise ValueError("native fixture requires an integer oracle exit")
    return code


def main() -> int:
    """Admit the exact installed child before invoking its source-owned oracle."""
    import infrastructure
    from infrastructure.reporting.native_format_joint_source import NativeSDKSelection, admit_native_source_operation

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--specification", required=True)
    parser.add_argument("--specification-sha256", required=True)
    parser.add_argument("--implementation-sha256", required=True)
    parser.add_argument("--deadline", type=float, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    remaining(args.deadline)
    with native_deadline_guard(args.deadline):
        root = args.root.absolute()
        reader = SnapshotReader(root, operation_deadline=args.deadline)
        original = reader.read(args.specification)
        spec = original.json_object()
        leaf = original.path.parent
        kind, name = spec["kind"], spec["name"]
        roster = _roster(kind)
        _check_arguments(kind, spec["epub_arguments"])
        if (
            original.sha256 != args.specification_sha256
            or spec["schema_version"] != FIXTURE_ROLE.schema
            or spec["deadline_monotonic"] != args.deadline
            or not args.deadline <= spec["caller_deadline_monotonic"]
            or spec["run_id"] != args.run_id
            or name not in roster
            or type(spec["expected_exit"]) is not int
            or spec["expected_exit"] != int(roster[name] is not None)
            or spec["directory"] != leaf.relative_to(root).as_posix()
            or leaf.name != f"{kind}-control-{tuple(roster).index(name)}"
            or original.path != leaf / "specification.json"
            or spec["parent_pid"] != os.getppid()
            or spec["parent_platform"] != platform.system()
        ):
            raise ValueError("fixture child differs from the actual parent, roster, directory or clock")
        implementation = reader.read(spec["implementation"]["path"])
        closure = (leaf / "closure").lstat()
        if (
            spec["closure_identity"] != [closure.st_dev, closure.st_ino]
            or implementation.path != leaf / "implementation.json"
            or implementation.sha256 != args.implementation_sha256
            or implementation.sha256 != spec["implementation"]["sha256"]
            or infrastructure.__file__ is None
        ):
            raise ValueError("fixture child selected SDK or closure differs from the original nomination")
        source = admit_native_source_operation(
            root,
            NativeSDKSelection(Path(infrastructure.__file__).absolute().parent, implementation.content),
            environment=dict(os.environ),
            run_id=args.run_id,
            deadline=args.deadline,
        )
        if json.loads(source.descriptor(spec["scope"], deadline=args.deadline)) != spec["source"]:
            raise ValueError("fixture child lacks fresh Source and installed SDK correspondence")
        with native_producer_operation(source, run_id=args.run_id, deadline=args.deadline) as owner:
            try:
                code = _execute(root, leaf, spec, run_id=args.run_id, deadline=args.deadline)
            except NativeToolUnavailable:
                return 75
            if type(code) is not int or code != spec["expected_exit"]:
                raise ValueError("fixture setup failure cannot replace the intended native exit")
            observation = reader.read((leaf / _OBSERVATION).relative_to(root).as_posix())
            _check_observation(kind, name, roster[name], spec, observation.json_object())
            owner.verify(reader, run_id=args.run_id, deadline=args.deadline)
            if os.getppid() != spec["parent_pid"]:
                raise ValueError("fixture child lost its original parent")
            sys.stdout.write(
                f"{FIXTURE_ROLE.observation_seal} {original.sha256} {observation.sha256} {args.run_id} {code}\n"
            )
            sys.stdout.flush()
            return code


if __name__ == "__main__":
    raise SystemExit(main())
