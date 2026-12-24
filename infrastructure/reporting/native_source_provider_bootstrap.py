"""Explicit admitted SDK package loading without a SourceDATA import root.

The actual supervisor uses these exact command bytes before its real Popen.
Source inputs, original guardian facts and portable command reproduction remain
separate authenticated custody boundaries.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import stat
import sys
import types
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.bytecode_audit import MAX_CACHE_BYTES, MAX_EXECUTIONS
from infrastructure.core.files.secure_write import (
    atomic_write_bytes_confined,
    read_bytes_confined,
)
from infrastructure.core.pipeline.fingerprint_files import (
    anchored_parent,
    open_directory,
)
from infrastructure.core.implementation_custody import (
    _format_bytecode_audit_bootstrap,
    source_file_bytes,
    verify_implementation_custody,
)
from infrastructure.project.public_acceptance_scope import RuntimeScope
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_source_external_admission import (
    NativeSourceContext,
)
from infrastructure.reporting.release_readiness_snapshot import json_object_from_bytes

from infrastructure.reporting.native_code_runtime import observe_native_code_runtime

if TYPE_CHECKING:
    from infrastructure.reporting.native_stage_payloads import StagePayloadWriter


NATIVE_WORKER_MODULE = "infrastructure.reporting.native_format_acceptance_worker"
OFFICE_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_office_diagram_control_worker"
MERMAID_SOURCE_WORKER_MODULE = "infrastructure.reporting.native_mermaid_all_source_worker"
NATIVE_CONTROLLER_MODULE = "infrastructure.reporting.native_format_acceptance"
NATIVE_READER_MODULE = "infrastructure.reporting.native_hosted_reader"
NATIVE_PREFLIGHT_MODULE = "infrastructure.reporting.native_installed_preflight"
NATIVE_CAPTURE_MODULE = "infrastructure.reporting.native_installed_custody_capture"
PRINT_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_print_artifact_controls"
SLIDE_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_slide_controls"
BROWSER_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_format_browser_oracles"
SEMANTIC_BROWSER_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_format_browser_semantic_controls"
FIXTURE_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_fixture_control"
OFFICE_SCIENTIFIC_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_office_scientific_controls"
WHOLE_PDF_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_pdf_whole_control_worker"
CROSSREF_FILTER_WORKER_MODULE = "infrastructure.reporting.native_crossref_worker"
STAGE_CHILD_WORKER_MODULE = "infrastructure.reporting.native_stage_child_worker"
PITCH_CONTROL_WORKER_MODULE = "infrastructure.reporting.native_pitch_control_worker"


_CONTROL_WORKERS = (
    PRINT_CONTROL_WORKER_MODULE,
    SLIDE_CONTROL_WORKER_MODULE,
    BROWSER_CONTROL_WORKER_MODULE,
    SEMANTIC_BROWSER_CONTROL_WORKER_MODULE,
    FIXTURE_CONTROL_WORKER_MODULE,
    OFFICE_SCIENTIFIC_CONTROL_WORKER_MODULE,
    WHOLE_PDF_CONTROL_WORKER_MODULE,
    CROSSREF_FILTER_WORKER_MODULE,
    PITCH_CONTROL_WORKER_MODULE,
)


def _worker_module(value: str) -> str:
    if value not in (
        NATIVE_WORKER_MODULE,
        OFFICE_CONTROL_WORKER_MODULE,
        MERMAID_SOURCE_WORKER_MODULE,
        NATIVE_CONTROLLER_MODULE,
        NATIVE_READER_MODULE,
        NATIVE_PREFLIGHT_MODULE,
        NATIVE_CAPTURE_MODULE,
        STAGE_CHILD_WORKER_MODULE,
        *_CONTROL_WORKERS,
    ):
        raise ValueError("selected SDK bootstrap requires an exact Source-owned worker role")
    return value


CLOSURE_SCHEMA = "template-native-selected-sdk-execution-closure-v3"


def _invalidate_retained_sdk_receipt(directory: Path, expected_identity: tuple[int, int]) -> None:
    """Remove only our receipt from the same actual held private directory.

    Invalidation is failure cleanup, never a fresh operation or a successful
    late completion. The original hard guardian deadline remains in force.
    """
    with anchored_parent(directory) as parent:
        if parent is None:
            raise ValueError("selected SDK failed receipt directory is no longer held")
        with open_directory(parent, directory.name) as descriptor:
            observed = os.fstat(descriptor)
            if (observed.st_dev, observed.st_ino) != expected_identity:
                raise ValueError("selected SDK failed receipt directory was replaced")
            try:
                receipt = os.stat("receipt.json", dir_fd=descriptor, follow_symlinks=False)
            except FileNotFoundError:
                return
            if not stat.S_ISREG(receipt.st_mode):
                raise ValueError("selected SDK refuses invalidating a substituted non-file receipt")
            os.unlink("receipt.json", dir_fd=descriptor)


def retain_selected_sdk_execution_closure(
    audit_scope: Mapping[str, Any],
    hook_bytes: bytes,
    sdk_package_root: Path,
    provider_audit_roots: tuple[Path, ...],
    implementation_binding_path: Path,
    externally_bound_implementation_sha256: str,
    closure_directory: Path,
    closure_directory_identity: tuple[int, int],
    worker_outcome: dict[str, Any],
    *,
    deadline: float,
    required_worker_module: str = NATIVE_WORKER_MODULE,
) -> None:
    """Retain actual hook/source/executed-code/cache bytes before prefix removal.

    Failure is retained as a failed closure and cannot approve execution. The
    launcher preserves the original worker result/exception; the enclosing
    guardian supplies the actual native OS exit independently. No receipt code
    or SystemExit value substitutes for that OS observation.
    """
    _worker_module(required_worker_module)
    observed = closure_directory.lstat()
    if (
        not stat.S_ISDIR(observed.st_mode)
        or closure_directory.absolute() != closure_directory.resolve(strict=True)
        or (observed.st_dev, observed.st_ino) != closure_directory_identity
        or any(closure_directory.iterdir())
    ):
        raise ValueError("selected SDK closure requires its supervisor-held fresh real directory")
    value: dict[str, Any] = {
        "schema_version": CLOSURE_SCHEMA,
        "status": "failed",
        "worker_outcome": worker_outcome,
        "native_os_exit_authority": "original external process guardian only",
        "selected_sdk_package_root": str(sdk_package_root),
        "original_operation_deadline": deadline,
        "hook_sha256": hashlib.sha256(hook_bytes).hexdigest(),
        "implementation_input": {
            "path": str(implementation_binding_path),
            "sha256": externally_bound_implementation_sha256,
        },
        "executions": [],
        "errors": [],
    }
    stage_payloads: StagePayloadWriter | None = None
    retained_bytes = 0
    payload_count = 0
    retained_bindings: list[dict[str, Any]] = []

    def retain(raw: bytes) -> dict[str, Any]:
        nonlocal retained_bytes, payload_count
        remaining(deadline)
        retained_bytes += len(raw)
        if retained_bytes > MAX_CACHE_BYTES:
            raise ValueError("selected SDK closure exceeds the existing 64 MiB byte ceiling")
        if stage_payloads is not None:
            return stage_payloads.retain(raw)
        name = f"payload-{payload_count:06d}.bin"
        payload_count += 1
        atomic_write_bytes_confined(
            closure_directory,
            closure_directory / name,
            raw,
            mode=0o600,
            expected_root_identity=closure_directory_identity,
        )
        binding = {
            "path": name,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
        }
        retained_bindings.append(binding)
        return binding

    try:
        remaining(deadline)
        if required_worker_module == STAGE_CHILD_WORKER_MODULE or required_worker_module in _CONTROL_WORKERS:
            from infrastructure.reporting import native_stage_payloads

            value["schema_version"] = (
                native_stage_payloads.STAGE_CLOSURE_SCHEMA
                if required_worker_module == STAGE_CHILD_WORKER_MODULE
                else native_stage_payloads.CONTROL_CLOSURE_SCHEMA
            )
            stage_payloads = native_stage_payloads.StagePayloadWriter(deadline=deadline)
        if sys.pycache_prefix is None:
            raise ValueError("selected SDK closure lost the original fresh bytecode prefix")
        prefix = Path(sys.pycache_prefix).absolute()
        registry = getattr(sys, "_template_executed_bytecode_audit", None)
        if not isinstance(registry, types.MappingProxyType):
            raise ValueError("selected SDK closure lacks the actual original audit registry")
        roots = (sdk_package_root, *provider_audit_roots)
        if (
            registry.get("schema_version") != "template/executed-bytecode-audit/1"
            or registry.get("prefix") != str(prefix)
            or registry.get("source_roots") != tuple(str(root.absolute()) for root in roots)
            or registry.get("hook_source_path") != str(sdk_package_root / "core/bytecode_audit.py")
            or registry.get("hook_source_sha256") != value["hook_sha256"]
        ):
            raise ValueError("selected SDK closure registry differs from original hook/root/prefix bindings")
        package = sys.modules.get("infrastructure")
        if (
            package is None
            or getattr(package, "__file__", None) != str(sdk_package_root / "__init__.py")
            or tuple(getattr(package, "__path__", ())) != (str(sdk_package_root),)
        ):
            raise ValueError("selected SDK closure imported a different package origin")
        implementation_bytes = source_file_bytes(implementation_binding_path)
        if hashlib.sha256(implementation_bytes).hexdigest() != externally_bound_implementation_sha256:
            raise ValueError("selected SDK closure implementation input changed from external supervisor binding")
        implementation = json_object_from_bytes(implementation_bytes)
        for root in roots:
            remaining(deadline)
            audit_scope["verify_executed_source_code"](root, prefix)
        verify_implementation_custody(implementation, fresh_pycache_prefix=prefix)
        value["prefix"] = str(prefix)
        value["source_roots"] = registry["source_roots"]
        value["runtime"] = observe_native_code_runtime()
        value["raw_hook"] = retain(hook_bytes)
        value["implementation_bytes"] = retain(implementation_bytes)
        snapshot = registry["snapshot"]()
        if not isinstance(snapshot, types.MappingProxyType) or len(snapshot) > MAX_EXECUTIONS:
            raise ValueError("selected SDK closure actual execution snapshot exceeds its existing bound")
        executions: list[dict[str, Any]] = value["executions"]
        total_executions = 0
        for filename, runs in sorted(snapshot.items()):
            remaining(deadline)
            if not isinstance(filename, str) or not any(Path(filename).is_relative_to(root) for root in roots):
                raise ValueError("selected SDK closure contains an execution outside admitted audit roots")
            raw_source = audit_scope["_read_cache"](Path(filename))
            source_binding = retain(raw_source)
            row: dict[str, Any] = {
                "source_path": filename,
                "source": source_binding,
                "runs": [],
            }
            for code, cache_path, cache_sha256 in runs:
                total_executions += 1
                if total_executions > MAX_EXECUTIONS or not isinstance(code, types.CodeType):
                    raise ValueError("selected SDK closure has invalid/excess actual code executions")
                canonical = audit_scope["canonical_code"](code)
                actual_run: dict[str, Any] = {
                    "executed_code": retain(canonical),
                    "cache": None,
                }
                if cache_path is not None:
                    cached = Path(cache_path)
                    if not cached.is_relative_to(prefix):
                        raise ValueError("selected SDK closure cache escaped the original prefix")
                    raw_cache = audit_scope["_read_cache"](cached)
                    if hashlib.sha256(raw_cache).hexdigest() != cache_sha256:
                        raise ValueError("selected SDK closure cache changed from actual execution-time bytes")
                    actual_run["cache"] = {
                        "original_path": cache_path,
                        "execution_sha256": cache_sha256,
                        "bytes": retain(raw_cache),
                    }
                row["runs"].append(actual_run)
            executions.append(row)
        worker_path = str(
            sdk_package_root / (required_worker_module.removeprefix("infrastructure.").replace(".", "/") + ".py")
        )
        if not any(row["source_path"] == worker_path and row["runs"] for row in executions):
            raise ValueError("selected SDK closure lacks actual selected native worker execution")
        if stage_payloads is not None:
            if required_worker_module in _CONTROL_WORKERS:
                # The launcher's root supplies only the portable label. The physical
                # destination is derived from the independently held closure. Help
                # invocations have no Source root and run in their own directory.
                if len(sys.argv) > 2 and sys.argv[1] == "--root":
                    root_label = Path(sys.argv[2])
                elif sys.argv[1:] in (["--help"], ["-h"]):
                    root_label = Path.cwd()
                else:
                    raise ValueError("selected SDK control lacks its original root argument")
                value["payload_bundle"] = stage_payloads.publish_control(
                    root_label, closure_directory, closure_directory_identity
                )
            else:
                value["payload_bundle"] = stage_payloads.publish(closure_directory, closure_directory_identity)
                retained_bindings.append(value["payload_bundle"])
        # These closing checks occur while the original prefix still exists.
        verify_implementation_custody(implementation, fresh_pycache_prefix=prefix)
        for root in roots:
            remaining(deadline)
            audit_scope["verify_executed_source_code"](root, prefix)
        if registry["snapshot"]() != snapshot:
            raise ValueError("selected SDK execution closure changed during retention")
        if source_file_bytes(implementation_binding_path) != implementation_bytes:
            raise ValueError("selected SDK closure input changed during retention")
        if stage_payloads is not None and required_worker_module in _CONTROL_WORKERS:
            stage_payloads.verify_control(closure_directory, closure_directory_identity)
        for binding in retained_bindings:
            remaining(deadline)
            retained = read_bytes_confined(
                closure_directory,
                closure_directory / binding["path"],
                max_bytes=MAX_CACHE_BYTES,
                expected_root_identity=closure_directory_identity,
            )
            if hashlib.sha256(retained).hexdigest() != binding["sha256"]:
                raise ValueError("selected SDK retained closure payload bytes changed during retention")
        remaining(deadline)
        value["retained_payload_bytes"] = retained_bytes
        value["status"] = "pass"
    except BaseException as error:
        value["errors"].append({"class": type(error).__name__, "message": str(error)})
    try:
        remaining(deadline)
        receipt = (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
        stored_bytes = stage_payloads.stored_bytes if stage_payloads is not None else retained_bytes
        if max(retained_bytes, stored_bytes) + len(receipt) > MAX_CACHE_BYTES:
            raise ValueError("selected SDK closure receipt exceeds the existing byte ceiling")
        atomic_write_bytes_confined(
            closure_directory,
            closure_directory / "receipt.json",
            receipt,
            mode=0o600,
            expected_root_identity=closure_directory_identity,
        )
        # Serialization, complete atomic write and writer custody are included.
        # A passing JSON written after the original clock expires is invalid.
        remaining(deadline)
    except BaseException:
        _invalidate_retained_sdk_receipt(closure_directory, closure_directory_identity)
        raise


def format_selected_sdk_native_script(python: str, body: str) -> bytes:
    """Exec the bound launcher without OS shebang path-length or splitting limits.

    The shell replaces itself, preserving the actual Pandoc child PID. This
    standard shell/Python header is also valid when the paired dispatcher
    executes the already digest-checked Python body directly.
    """
    if not isinstance(python, str) or not Path(python).is_absolute() or "\0" in python:
        raise ValueError("native script requires its absolute admitted Python launcher")
    return ("#!/bin/sh\n'''exec' " + shlex.quote(python) + " -I \"$0\" \"$@\"\n' '''\n" + body).encode()


def native_project_audit_roots(
    current_root: Path, scope: str, *, original_root: Path | None = None
) -> tuple[Path, ...]:
    """Project the selected suite's exact Python roots without reopening the original."""
    selected = RuntimeScope(current_root, scope)
    if selected.name == "root":
        raise ValueError("native project audit requires one canonical exemplar")
    roots = selected.python_roots()
    if any(path.is_symlink() or not path.is_file() for path in roots[3:]):
        raise ValueError("native project audit requires exact root Python files")
    if original_root is None:
        return roots
    return tuple(original_root / path.relative_to(selected.root) for path in roots)


def stage_bytecode_prefix(root: Path, leaf: Path) -> Path:
    """Give one stage its own private scratch outside the original packet tree.

    Only executed cache bytes belong in the child closure. The prefix itself
    also holds Python's incidental imports from the installed environment.
    """
    relative = leaf.relative_to(root / "output" / "readiness")
    if not relative.parts or ".." in relative.parts or "native-stage" not in relative.parts:
        raise ValueError("stage bytecode needs a confined native stage directory")
    key = hashlib.sha256(relative.as_posix().encode()).hexdigest()
    return root / "output" / "readiness" / "native-stage-bytecode" / key


def format_selected_sdk_native_bootstrap(
    hook_bytes: bytes,
    sdk_package_root: Path,
    provider_audit_roots: tuple[Path, ...],
    implementation_binding_path: Path,
    externally_bound_implementation_sha256: str,
    closure_directory: Path,
    closure_directory_identity: tuple[int, int],
    deadline: float,
    *,
    required_worker_module: str = NATIVE_WORKER_MODULE,
    project_audit_roots: tuple[Path, ...] = (),
) -> str:
    """Pure original command reconstruction from separately admitted hook bytes.

    Project audit roots come from the selected suite's owned Source paths.
    Existing runtime-provider admission remains a separate caller obligation.
    Audit coverage itself grants no provider/source authority.
    Original producer paths are labels here; current readers admit separately.
    """
    _worker_module(required_worker_module)
    worker_keyword = (
        "" if required_worker_module == NATIVE_WORKER_MODULE else f",required_worker_module={required_worker_module!r}"
    )
    audit_roots = (*provider_audit_roots, *project_audit_roots)
    audit = _format_bytecode_audit_bootstrap(
        hook_bytes,
        sdk_package_root / "core/bytecode_audit.py",
        (sdk_package_root, *audit_roots),
        None,
    )
    package_root = str(sdk_package_root)
    closure_seal = {
        OFFICE_CONTROL_WORKER_MODULE: "OFFICE_CLOSURE_V1 ",
        PRINT_CONTROL_WORKER_MODULE: "PRINT_CLOSURE_V2 ",
        SLIDE_CONTROL_WORKER_MODULE: "SLIDE_CLOSURE_V1 ",
        BROWSER_CONTROL_WORKER_MODULE: "BROWSER_CLOSURE_V1 ",
        SEMANTIC_BROWSER_CONTROL_WORKER_MODULE: "BROWSER_SEMANTIC_CLOSURE_V1 ",
        FIXTURE_CONTROL_WORKER_MODULE: "FIXTURE_CLOSURE_V1 ",
        OFFICE_SCIENTIFIC_CONTROL_WORKER_MODULE: "OFFICE_SCIENTIFIC_CLOSURE_V1 ",
        WHOLE_PDF_CONTROL_WORKER_MODULE: "WHOLE_PDF_CLOSURE_V1 ",
        STAGE_CHILD_WORKER_MODULE: "STAGE_CHILD_CLOSURE_V1 ",
        PITCH_CONTROL_WORKER_MODULE: "PITCH_CLOSURE_V1 ",
    }.get(required_worker_module)
    office_seal = (
        ""
        if closure_seal is None
        else (
            "   import hashlib\n"
            f"   _office_closure=Path({str(closure_directory / 'receipt.json')!r}).read_bytes()\n"
            f"   sys.stdout.write({closure_seal!r}+hashlib.sha256(_office_closure).hexdigest()+'\\n')\n"
            "   sys.stdout.flush()\n"
        )
    )
    if required_worker_module == STAGE_CHILD_WORKER_MODULE:
        if not provider_audit_roots or provider_audit_roots[0].name != "scripts":
            raise ValueError("stage bytecode requires the original Source scripts root")
        prefix = stage_bytecode_prefix(provider_audit_roots[0].parent, closure_directory.parent)
        cache_context = f"with __import__('contextlib').nullcontext({str(prefix)!r}) as cache:\n"
    else:
        cache_context = "with tempfile.TemporaryDirectory(prefix='template-native-sdk-bytecode-') as cache:\n"
    stage_prefix_guard = (
        " import os,stat\n"
        " _stage_prefix=Path(cache)\n"
        " _stage_identity=_stage_prefix.lstat()\n"
        " if (not stat.S_ISDIR(_stage_identity.st_mode) or _stage_prefix.is_symlink() "
        "or _stage_prefix.absolute()!=_stage_prefix.resolve(strict=True) or any(_stage_prefix.iterdir())):\n"
        "  raise ValueError('native stage requires the parent-held fresh real bytecode directory')\n"
        if required_worker_module == STAGE_CHILD_WORKER_MODULE
        else ""
    )
    body = (
        "import importlib.util,runpy,sys,tempfile\nfrom pathlib import Path\n"
        + cache_context
        + stage_prefix_guard
        + " sys.pycache_prefix=str(Path(cache).resolve())\n"
        + "\n".join(" " + line for line in audit.splitlines())
        + "\n"
        " outcome={'kind':'not_started'}\n"
        " try:\n"
        "  if any(name=='infrastructure' or name.startswith('infrastructure.') for name in sys.modules):\n"
        "   raise ValueError('native SDK was imported before the original audited package selection')\n"
        f"  selected=Path({package_root!r})\n"
        "  spec=importlib.util.spec_from_file_location('infrastructure',selected/'__init__.py',"
        "submodule_search_locations=[str(selected)])\n"
        "  if spec is None or spec.loader is None:\n"
        "   raise ValueError('actual admitted SDK package cannot be loaded')\n"
        "  package=importlib.util.module_from_spec(spec)\n"
        "  sys.modules['infrastructure']=package\n"
        "  spec.loader.exec_module(package)\n"
        "  outcome={'kind':'started'}\n"
        f"  runpy.run_module({required_worker_module!r},run_name='__main__')\n"
        "  outcome={'kind':'returned_normally'}\n"
        " except BaseException as worker_error:\n"
        "  outcome={'kind':'raised','class':type(worker_error).__name__,'module':type(worker_error).__module__}\n"
        "  if isinstance(worker_error,SystemExit):\n"
        "   code=worker_error.code\n"
        "   outcome['system_exit_code']=code if type(code) in (int,str,type(None)) else {'type':type(code).__name__}\n"
        "  raise\n"
        " finally:\n"
        "  try:\n"
        "   from infrastructure.reporting.native_source_provider_bootstrap import "
        "retain_selected_sdk_execution_closure\n"
        "   retain_selected_sdk_execution_closure(\n"
        f"    _audit_scope,_audit_bytes,Path({package_root!r}),"
        f"tuple(Path(root) for root in {tuple(str(root) for root in audit_roots)!r}),\n"
        f"    Path({str(implementation_binding_path)!r}),{externally_bound_implementation_sha256!r},\n"
        f"    Path({str(closure_directory)!r}),{closure_directory_identity!r},"
        f"outcome,deadline={deadline!r}{worker_keyword})\n"
        + office_seal
        + "  except BaseException as retention_error:\n"
        "   sys.stderr.write('selected SDK execution closure retention failed: '"
        "+type(retention_error).__name__+'\\n')\n"
    )
    if required_worker_module == NATIVE_WORKER_MODULE:
        from infrastructure.reporting.native_worker_startup_diagnostics import wrap_native_worker_startup

        return wrap_native_worker_startup(body, sdk_package_root, deadline)
    return body


def selected_sdk_native_command(
    interpreter: Path,
    context: NativeSourceContext,
    worker_arguments: tuple[str, ...],
    *,
    scope: str,
    provider_audit_roots: tuple[Path, ...],
    implementation_binding_path: Path,
    audit_closure_directory: Path,
    deadline: float,
) -> tuple[str, ...]:
    """Select the explicit already-admitted SDK while preserving the VENV launcher.

    worker_arguments must include supervisor-bound source/SDK input paths and
    hashes after Root's separately reviewed CLI/spec wiring. This function does
    not invent those bindings, launch a process or extend its deadline.
    """
    remaining(deadline)
    with context._correspondence_guard(
        context.reference,
        context.bindings.current_root,
        context.current_source_reader,
        deadline,
    ):
        expected = json_object_from_bytes(context.bindings.expected_implementation_bytes)
        runtime = expected.get("runtime_environment")
        if (
            not interpreter.is_absolute()
            or not isinstance(runtime, dict)
            or str(interpreter.absolute()) != runtime.get("python_launcher")
            or str(interpreter.resolve(strict=True)) != runtime.get("python_executable")
        ):
            raise ValueError("native launcher differs from the externally admitted actual SDK runtime")
        sdk_root = context.bindings.selected_sdk_package_root
        relative = implementation_binding_path.relative_to(context.bindings.current_root).as_posix()
        held = context.current_source_reader.read(relative)
        if held.content != context.bindings.expected_implementation_bytes:
            raise ValueError("native implementation input differs from externally admitted actual SDK bytes")
        closure_relative = audit_closure_directory.relative_to(context.bindings.current_root).as_posix()
        if not audit_closure_directory.is_relative_to(context.bindings.current_root / "output/readiness"):
            raise ValueError("native SDK closure destination is outside the supervisor runtime evidence plane")
        context.current_source_reader.public_path(closure_relative + "/.closure-directory-policy")
        metadata = audit_closure_directory.lstat()
        if not stat.S_ISDIR(metadata.st_mode) or any(audit_closure_directory.iterdir()):
            raise ValueError("native SDK closure destination must be the supervisor's fresh real directory")
        closure_identity = metadata.st_dev, metadata.st_ino
        hook = source_file_bytes(sdk_root / "core/bytecode_audit.py")
        files = expected.get("files")
        if (
            not isinstance(files, dict)
            or files.get("infrastructure/core/bytecode_audit.py") != hashlib.sha256(hook).hexdigest()
        ):
            raise ValueError("native SDK audit hook differs from its independently admitted implementation")
        command = (
            str(interpreter.absolute()),
            "-I",
            "-c",
            format_selected_sdk_native_bootstrap(
                hook,
                sdk_root,
                provider_audit_roots,
                implementation_binding_path,
                held.sha256,
                audit_closure_directory,
                closure_identity,
                deadline,
                project_audit_roots=native_project_audit_roots(context.bindings.current_root, scope),
            ),
            *worker_arguments,
        )
    remaining(deadline)
    return command
