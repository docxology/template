"""Fixed basic/semantic browser children with genuine Source and native custody."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.reporting.native_print_child_custody import _ControlRole
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _role(semantic: bool) -> tuple[_ControlRole, dict[str, str | None]]:
    from infrastructure.reporting.native_format_browser_oracles import BROWSER_CONTROL_CODES
    from infrastructure.reporting.native_format_browser_semantic_controls import SEMANTIC_CONTROL_CODES
    from infrastructure.reporting.native_print_child_custody import _BROWSER_ROLE, _SEMANTIC_BROWSER_ROLE

    if type(semantic) is not bool:
        raise ValueError("browser child requires a Source-owned fixed basic/semantic role")
    return (_SEMANTIC_BROWSER_ROLE, SEMANTIC_CONTROL_CODES) if semantic else (_BROWSER_ROLE, BROWSER_CONTROL_CODES)


def supervise_browser_source_controls(
    root: Path,
    directory: Path,
    scope: str,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    interpreter: Path,
    semantic: bool,
) -> list[dict[str, Any]]:
    """Actual parent ToolAPI holds every child; original outcome DATA is separate."""
    from infrastructure.reporting.native_fixture_control import _supervise_controls

    if type(semantic) is not bool:
        raise ValueError("browser child requires a Source-owned fixed basic/semantic role")
    return _supervise_controls(
        root,
        directory,
        scope,
        "html_semantic" if semantic else "html",
        env=env,
        deadline=deadline,
        run_id=run_id,
        interpreter=interpreter,
    )


def browser_source_child_main(*, semantic: bool) -> int:
    """Admit the actual child before any control execution and emit raw OS seals."""
    from infrastructure.reporting.native_format_acceptance_contracts import native_deadline_guard, native_environment
    from infrastructure.reporting.native_source_external_admission import admit_explicitly_bound_native_source
    from infrastructure.reporting.native_tool_producer import native_producer_operation
    import infrastructure

    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--specification", required=True)
    parser.add_argument("--specification-sha256", required=True)
    parser.add_argument("--implementation-sha256", required=True)
    parser.add_argument("--deadline", type=float, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    role, names = _role(semantic)
    with native_deadline_guard(args.deadline):
        root = args.root.absolute()
        reader = SnapshotReader(root)
        original = reader.read(args.specification)
        spec = original.json_object()
        if (
            original.sha256 != args.specification_sha256
            or spec.get("schema_version") != role.schema
            or spec.get("deadline_monotonic") != args.deadline
            or spec.get("run_id") != args.run_id
            or spec.get("name") not in names
            or spec.get("expected_exit") != (0 if names[spec["name"]] is None else 1)
        ):
            raise ValueError("browser child differs from exact parent Source-owned roster/role/clock")
        implementation = reader.read(spec["implementation"]["path"])
        if (
            implementation.sha256 != args.implementation_sha256
            or implementation.sha256 != spec["implementation"]["sha256"]
        ):
            raise ValueError("browser child selected implementation differs from actual parent nomination")
        if infrastructure.__file__ is None:
            raise ValueError("browser child actual selected SDK origin is unavailable")
        identity = root.stat()
        source = admit_explicitly_bound_native_source(
            root,
            environment=dict(os.environ),
            current_root_identity=(identity.st_dev, identity.st_ino),
            selected_sdk_package_root=Path(infrastructure.__file__).absolute().parent,
            expected_implementation_bytes=implementation.content,
            run_id=args.run_id,
            deadline=args.deadline,
            fresh_pycache_prefix=Path(sys.pycache_prefix) if sys.pycache_prefix else None,
        )
        if (
            source is None
            or json.loads(source._descriptor_data(spec["scope"], deadline=args.deadline)) != spec["source"]
        ):
            raise ValueError("browser child lacks genuine fresh Source/current selected SDK correspondence")
        directory = root / spec["directory"]
        if (
            original.path != directory / "specification.json"
            or spec["parent_pid"] != os.getppid()
            or spec["parent_platform"] != platform.system()
        ):
            raise ValueError("browser child differs from actual original parent/root/platform")
        with native_producer_operation(source, run_id=args.run_id, deadline=args.deadline) as owner:
            reader = SnapshotReader(root, native_producer_operation=owner)
            env = native_environment(root, Path(sys.executable), directory)
            if semantic:
                from infrastructure.reporting.native_format_browser_semantic_controls import run_semantic_control

                raw = run_semantic_control(
                    root, directory, spec["name"], env=env, deadline=args.deadline, run_id=args.run_id
                )
            else:
                from infrastructure.reporting.native_format_observer_dispatch import _chrome
                from infrastructure.reporting.native_format_browser_oracles import (
                    audit_browser_html,
                    browser_control_bytes,
                    browser_control_contract,
                    require_browser_control_result,
                )

                observed = audit_browser_html(
                    root,
                    directory,
                    browser_control_bytes(spec["name"]),
                    browser_control_contract(),
                    chrome=_chrome(env),
                    env=env,
                    deadline=args.deadline,
                    run_id=args.run_id,
                )
                raw = {
                    "schema_version": "template-native-browser-valid-control-v1",
                    "name": spec["name"],
                    "run_id": args.run_id,
                    "observation": observed,
                    "oracle_exit_code": require_browser_control_result(spec["name"], observed),
                }
            code = raw["oracle_exit_code"]
            if type(code) is not int or code != spec["expected_exit"]:
                raise ValueError("browser child setup failure cannot replace its actual intended native diagnostic")
            binding = write_json(root, directory / "control-observation.json", raw)
            source.verify_correspondence(source.reference, root, reader, args.deadline)
            observation = reader.read(binding["path"])
            sys.stdout.write(f"{role.observation_seal} {original.sha256} {observation.sha256} {args.run_id} {code}\n")
            sys.stdout.flush()
            return int(code)
