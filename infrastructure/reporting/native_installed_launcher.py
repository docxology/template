"""Prepare a fresh Source-declared wheel and supervise its cold native role.

This outer build/transport harness nominates inputs and retains genuine process
results. Original/native authority is constructed only inside the separately
installed Source controller/reader and the authenticated hosted collector.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.core.implementation_custody import source_file_bytes
from infrastructure.reporting._native_hosted_launch import validate_reader_cell_options
from infrastructure.reporting.native_installed_invocation import (
    NativeInstalledInvocationFailure,
    capture_prepared_sdk,
    launch_prepared_native,
)
from infrastructure.reporting.native_installed_preparation import (
    NativePreparationFailure,
    prepare_native_installed_runtime,
)
from infrastructure.reporting.native_preflight_budget import (
    LAUNCH_RETENTION_RESERVE_SECONDS,
    MAX_NATIVE_OPERATION_SECONDS,
    PREFLIGHT_MAX_OPERATION_SECONDS,
    preflight_inner_timeout_seconds,
)
from infrastructure.reporting.native_prepared_pdfium import prepare_pdfium_nomination
from infrastructure.reporting.native_source_provider_bootstrap import (
    NATIVE_CONTROLLER_MODULE,
    NATIVE_READER_MODULE,
    NATIVE_PREFLIGHT_MODULE,
)
from infrastructure.reporting.native_tool_process import run_native_tool_process
from infrastructure.project.public_package_dependencies import local_dependency_closure
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES, public_cell_scope
from infrastructure.reporting.native_cell_selection import native_cell_directories
from infrastructure.reporting.native_preparation_resources import PREPARATION_PEAK_BYTES, require_native_capacity
from infrastructure.reporting.native_readiness_input_copy import copy_original_common_readiness, copy_source_mirror_data


native_cell_scope = public_cell_scope


def native_preparation_scopes(mode: str, source: Path, cell: str | None = None) -> tuple[str, ...]:
    """Keep complete native roles distinct from the explicitly narrow diagnostic.

    A sharded original cell prepares its own declared scope plus that scope's
    non-root local dependency closure. The cell's declared *selection* is
    unchanged -- it still executes exactly one exemplar -- but preparation must
    build a wheel for every scope the provider install will look up.

    Hosted run 41940842593, cell `template_advanced_literature_review` (job
    126961680263): preparation built wheels only for `("root", cell)` while
    `native_provider_scopes` demanded the transitive closure, which includes
    `templates/template_literature_meta_analysis` through that exemplar's
    `path = "../template_literature_meta_analysis"` source. The lookup raised
    `KeyError: 'templates/template_literature_meta_analysis'` at
    `native_installed_preparation.py:420` after 8m51s, before the bounded work
    began. `--matrix-cell` sharded the scope but not the closure.

    Every reader, including a single Current check, and the handoff prepare
    the complete provider set. Diagnostic preflight keeps its own narrow scope.
    """
    if mode == "preflight":
        from infrastructure.reporting.native_installed_preflight import preflight_provider_scopes

        return preflight_provider_scopes(source)
    if mode not in {"original", "reader", "handoff"}:
        raise ValueError("unknown native installed preparation mode")
    if cell is not None:
        if mode == "original":
            selection = native_cell_scope(cell)
            # `root` is prepared unconditionally by the preparation loop, so it
            # is not a member of this closure. Local closure order is
            # dependency-first, which keeps the prepared tuple deterministic.
            providers = tuple(
                provider for provider in local_dependency_closure(source, selection) if provider != "root"
            )
            return tuple(dict.fromkeys((selection, *providers)))
        if mode == "reader":
            # A scope query always describes the whole reader roster. A valid
            # provider nomination cannot authorize a single-cell reader launch.
            native_cell_scope(cell)
            return PUBLIC_PROJECT_NAMES
        raise ValueError("native matrix cell scoping applies only to the original and reader roles")
    return PUBLIC_PROJECT_NAMES


def _epub_arguments(root: Path, cell: str | None, jar: Path | None, java: Path | None) -> tuple[str, ...]:
    """Do not freeze or relocate a toolchain for a cell with no EPUB obligations."""
    if jar is None and java is None:
        return ()
    if jar is None or java is None:
        raise ValueError("actual EPUB tools require both explicit nominations")
    if cell is not None:
        import yaml
        from infrastructure.rendering.config import RenderingConfig
        from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

        scope = native_cell_scope(cell)
        reader = SnapshotReader(root)
        config = yaml.safe_load(reader.read(f"projects/{scope}/manuscript/config.yaml").content)
        if not isinstance(config, dict) or not reader.unchanged():
            raise ValueError("native cell needs the unchanged Source render configuration")
        if not RenderingConfig.from_project_config(config, env={}).enable_epub:
            return ()
    return ("--epubcheck-jar", str(jar), "--java-executable", str(java))


def _signed_failure(result: dict[str, object]) -> int:
    actual = result.get("original_exit_code")
    if actual in (130, -2):
        return 130
    if result.get("timed_out") is True:
        return 124
    if type(actual) is int and actual != 0:
        return actual if actual > 0 else 128 - actual
    return 75


def _add_source_selection_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mode", required=True, choices=("original", "reader", "handoff", "preflight"))
    parser.add_argument("--source-root", required=True, type=Path)


def _add_cell_selection_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--matrix-cell", help="run one declared public exemplar in original mode")
    parser.add_argument("--reader-cell", help="verify Current for one declared exemplar without staging acceptance")
    parser.add_argument("--native-cell-union", action="store_true", help="read every genuine native matrix cell")


def _selected_cell_scope(parser: argparse.ArgumentParser, args: argparse.Namespace) -> str | None:
    if args.reader_cell is not None:
        if args.mode != "reader":
            parser.error("--reader-cell requires --mode reader")
        try:
            native_cell_scope(args.reader_cell)
        except ValueError as error:
            parser.error(str(error))
        # Select only the Current check. Keep the complete provider preparation.
        return None
    if args.native_cell_union and (args.mode not in {"reader", "handoff"} or args.matrix_cell is not None):
        parser.error("native cell union is exclusive to the complete reader or handoff")
    if args.matrix_cell is None:
        return None
    if args.mode not in {"original", "reader"}:
        parser.error("native matrix cell scoping applies only to the original and reader roles")
    try:
        return native_cell_scope(args.matrix_cell)
    except ValueError as error:
        parser.error(str(error))


def _require_complete_reader(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.mode == "reader" and args.matrix_cell is not None:
        parser.error("the reader requires all originals. Use --native-cell-union for sharded production")


def _print_preparation_scopes(argv: list[str]) -> int:
    """Report the project scopes this invocation would prepare; acquire nothing.

    Offline cache warming happens before custody, so it must be able to ask what
    the preparation loop will install without creating a mirror, a scratch
    destination or any evidence. Taking the selection from here keeps one
    predicate: Root alone pins different versions of four packages, so a cell
    whose own lock diverges cannot install offline from a Root-only warm.
    """
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    _add_source_selection_arguments(parser)
    _add_cell_selection_arguments(parser)
    parser.add_argument("--print-preparation-scopes", action="store_true", required=True)
    # Ignore the launch nominations this report does not consume, so the workflow
    # can pass the same argument vocabulary as the real invocation.
    args, _unknown = parser.parse_known_args(argv)
    _selected_cell_scope(parser, args)
    _require_complete_reader(parser, args)
    for scope in native_preparation_scopes(args.mode, args.source_root.resolve(strict=True), cell=args.matrix_cell):
        sys.stdout.write(scope + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    # Warming runs before custody, so the scope report is deliberately a separate
    # parser: it needs neither a mirror, a scratch destination nor any nomination,
    # and it must not acquire either. Offline cache warming asks this instead of
    # re-deriving the preparation selection in shell.
    if argv is None:
        argv = sys.argv[1:]
    try:
        validate_reader_cell_options(argv)
    except ValueError as error:
        parser.error(str(error))
    if "--print-preparation-scopes" in argv:
        return _print_preparation_scopes(argv)
    _add_source_selection_arguments(parser)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--source-identity", required=True)
    parser.add_argument("--current-root", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--uv", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=MAX_NATIVE_OPERATION_SECONDS)
    _add_cell_selection_arguments(parser)
    parser.add_argument("--expected-platform", required=True, choices=("Linux", "Darwin"))
    parser.add_argument("--mermaid-package-root", required=True, type=Path)
    parser.add_argument("--mermaid-dependency-root", required=True, type=Path)
    parser.add_argument("--mermaid-node-executable", required=True, type=Path)
    parser.add_argument("--mermaid-chrome-executable", required=True, type=Path)
    parser.add_argument("--pdfium-wheel", type=Path)
    parser.add_argument("--office-font-file", action="append", default=[], type=Path)
    parser.add_argument("--office-font-directory", action="append", default=[], type=Path)
    parser.add_argument("--epubcheck-jar", type=Path)
    parser.add_argument("--java-executable", type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    parser.add_argument("--receipt", action="append", default=[])
    parser.add_argument("--root-receipt", action="append", default=[])
    parser.add_argument("--auxiliary-receipt", action="append", default=[])
    parser.add_argument("--stage-bundle", action="store_true")
    parser.add_argument("--acceptance-artifact-id", type=int)
    parser.add_argument("--acceptance-receipt-sha256")
    parser.add_argument(
        "--print-preparation-scopes",
        action="store_true",
        help=(
            "Print the project scopes this invocation would prepare (one per line) "
            "and exit without launching. Offline cache warming needs the same "
            "selection the preparation loop uses, so ask here instead of "
            "re-deriving it in shell."
        ),
    )
    args = parser.parse_args(argv)
    started = time.monotonic()
    if not 0 < args.timeout <= MAX_NATIVE_OPERATION_SECONDS:
        parser.error("native installed launch requires the existing whole-operation budget")
    if args.mode == "preflight" and args.timeout > PREFLIGHT_MAX_OPERATION_SECONDS:
        parser.error(
            f"diagnostic preflight requires an explicit timeout at most {PREFLIGHT_MAX_OPERATION_SECONDS} seconds"
        )
    cell_scope = _selected_cell_scope(parser, args)
    deadline = started + args.timeout

    # The inner owner must return and retain its receipts inside the outer
    # watcher's clock; an identical nested deadline lets the outer watcher kill
    # it before worker process/cleanup/guardian evidence is written.
    inner_timeout = preflight_inner_timeout_seconds(args.timeout) if args.mode == "preflight" else args.timeout
    if args.mode == "original":
        # The installed owner and worker still derive both stops from started.
        # Leave the existing preflight tail for launcher closure and receipts.
        inner_timeout -= min(LAUNCH_RETENTION_RESERVE_SECONDS, args.timeout // 10)
    launch_retention_reserve = args.timeout - inner_timeout
    source = args.source_root.resolve(strict=True)
    mirror = args.current_root.absolute()
    scratch = args.scratch.absolute()
    if mirror.exists() or mirror.is_symlink() or scratch.exists() or scratch.is_symlink():
        parser.error("native installed launch requires fresh owner-controlled mirror and scratch destinations")
    _require_complete_reader(parser, args)
    require_native_capacity(scratch, peak_bytes=PREPARATION_PEAK_BYTES, deadline=deadline)
    scratch.mkdir(parents=True, mode=0o700)
    diagnostics = scratch / "outer-processes"
    diagnostics.mkdir(mode=0o700)
    env = dict(os.environ, UV_LINK_MODE="copy", UV_PYTHON_DOWNLOADS="never")
    for name in ("PYTHONPATH", "PYTHONHOME", "PYTHONPYCACHEPREFIX", "PYTHONDONTWRITEBYTECODE"):
        env.pop(name, None)
    try:
        clone = run_native_tool_process(
            diagnostics,
            "git",
            ["clone", "--no-hardlinks", "--no-local", "--recurse-submodules", str(source), str(mirror)],
            cwd=source,
            env=env,
            deadline=deadline,
            purpose="actual-native-full-git-mirror",
        )
        if clone["accepted"] is not True or clone["original_exit_code"] != 0:
            raise NativeInstalledInvocationFailure(clone)
        copy_source_mirror_data(source, mirror, expected_identity=args.source_identity, deadline=deadline)
        copy_original_common_readiness(source, mirror, deadline=deadline)
        install = scratch / "installed"
        install.mkdir(mode=0o700)
        evidence = mirror / "output/readiness/native-preparation"
        evidence.mkdir(parents=True, mode=0o700)
        prepared = prepare_native_installed_runtime(
            source,
            mirror,
            install,
            evidence,
            python=args.python.absolute(),
            uv=args.uv.absolute(),
            source_commit=args.source_commit,
            source_identity=args.source_identity,
            operation_started=started,
            deadline=deadline,
            env=env,
            scopes=native_preparation_scopes(args.mode, source, cell=args.matrix_cell),
        )
        env.update(
            TEMPLATE_PUBLIC_REFERENCE_ROOT=str(source),
            TEMPLATE_PUBLIC_REFERENCE_COMMIT=args.source_commit,
            TEMPLATE_PUBLIC_REFERENCE_FINGERPRINT=args.source_identity,
        )
        implementation, raw = capture_prepared_sdk(prepared, environment=env)
        wheel, pdfium_roots, pdfium_sources = prepare_pdfium_nomination(
            prepared, environment=env, nominated=args.pdfium_wheel
        )
        fonts = list(args.office_font_file)
        for directory in args.office_font_directory:
            if not directory.is_absolute() or directory.is_symlink():
                raise ValueError("Office fonts require explicit real nominated directories")
            fonts.extend(
                sorted(path for path in directory.rglob("*") if path.suffix.lower() in {".ttf", ".otf", ".ttc"})
            )
            if len(fonts) > 4096:
                raise ValueError("Office font nomination exceeds its existing bounded census")
        fonts = list(dict.fromkeys(path.absolute() for path in fonts))
        provider_paths: dict[str, Path] = {}
        for scope, admitted in prepared.provider_wheels.items():
            body = source_file_bytes(admitted.path)
            if hashlib.sha256(body).hexdigest() != admitted.sha256:
                raise ValueError("frozen provider wheel changed before current-root DATA retention")
            provider_directory = mirror / "output/readiness" / ("native-provider-wheels-" + args.mode)
            if args.matrix_cell is not None:
                provider_directory /= args.matrix_cell
            target = provider_directory / scope / admitted.path.name
            atomic_write_bytes_confined(mirror, target, body, mode=0o600)
            if source_file_bytes(target) != body:
                raise ValueError("current-root provider DATA differs from the Source-frozen wheel")
            provider_paths[scope] = target
        common = (
            "--sdk-package-root",
            str(prepared.sdk_package_root),
            "--implementation-input",
            str(implementation),
            "--implementation-sha256",
            hashlib.sha256(raw).hexdigest(),
            "--pdfium-site",
            str(prepared.site),
            "--pdfium-wheel",
            str(wheel),
            "--mermaid-package-root",
            str(args.mermaid_package_root),
            "--mermaid-dependency-root",
            str(args.mermaid_dependency_root),
            "--mermaid-node-executable",
            str(args.mermaid_node_executable),
            "--mermaid-chrome-executable",
            str(args.mermaid_chrome_executable),
            *(item for font in fonts for item in ("--office-font-file", str(font))),
            *(item for scope, path in provider_paths.items() for item in ("--provider-wheel", f"{scope}={path}")),
            "--operation-started-monotonic",
            str(started),
            "--timeout",
            str(inner_timeout),
            *_epub_arguments(mirror, args.matrix_cell or args.reader_cell, args.epubcheck_jar, args.java_executable),
        )
        if args.mode in {"original", "preflight"}:
            arguments = (
                "--repo-root",
                str(mirror),
                "--expected-platform",
                args.expected_platform,
                "--current-analysis-root",
                str(scratch / "native-analysis-current"),
                "--evidence-dir",
                str(mirror / "output/readiness/native-preflight")
                if args.mode == "preflight"
                else str(mirror / native_cell_directories(args.matrix_cell)[0]),
                *common,
            )
            if args.mode == "original":
                arguments += (
                    "--hosted-transport-dir",
                    str(mirror / native_cell_directories(args.matrix_cell)[1]),
                    "--hosted-repository",
                    args.repository,
                    "--hosted-run-id",
                    str(args.run_id),
                )
            if cell_scope is not None:
                arguments += ("--project", cell_scope)
            role = NATIVE_PREFLIGHT_MODULE if args.mode == "preflight" else NATIVE_CONTROLLER_MODULE
        else:
            arguments = (
                "--repo-root",
                str(mirror),
                "--current-analysis-root",
                str(scratch / "native-analysis-current"),
                "--revision",
                args.source_commit,
                "--repository",
                args.repository,
                "--run-id",
                str(args.run_id),
                *common,
                *(item for receipt in args.receipt for item in ("--receipt", receipt)),
                *(item for receipt in args.root_receipt for item in ("--root-receipt", receipt)),
                *(item for receipt in args.auxiliary_receipt for item in ("--auxiliary-receipt", receipt)),
            )
            if args.native_cell_union:
                arguments += ("--native-cell-union",)
            if args.reader_cell is not None:
                arguments += ("--reader-cell", args.reader_cell)
            if args.stage_bundle:
                arguments += ("--stage-bundle",)
            role = NATIVE_READER_MODULE
        if args.mode == "handoff":
            if args.acceptance_artifact_id is None or args.acceptance_receipt_sha256 is None:
                raise ValueError("handoff requires the exact existing run/artifact/receipt identity")
            arguments += (
                "--acceptance-artifact-id",
                str(args.acceptance_artifact_id),
                "--acceptance-receipt-sha256",
                args.acceptance_receipt_sha256,
            )
        result = launch_prepared_native(
            prepared,
            implementation,
            raw,
            role=role,
            arguments=arguments,
            pdfium_roots=pdfium_roots,
            pdfium_sources=pdfium_sources,
            environment=env,
        )
        if args.reader_cell is not None:
            # Only a verified process result and installed Code can seal this cell.
            from infrastructure.reporting.native_reader_matrix import seal_reader_cell

            seal_reader_cell(
                mirror,
                cell=args.reader_cell,
                repository=args.repository,
                run_id=args.run_id,
                revision=args.source_commit,
                source_identity=args.source_identity,
                implementation=raw,
                result=result,
                deadline=deadline,
            )
        record = {
            "mode": args.mode,
            "original_started_monotonic": started,
            "original_deadline_monotonic": deadline,
            "operation_timeout_seconds": args.timeout,
            "inner_operation_timeout_seconds": inner_timeout,
            "launch_retention_reserve_seconds": launch_retention_reserve,
            "current_root": str(mirror),
            "source_commit": args.source_commit,
            "source_identity": args.source_identity,
            "matrix_cell": args.matrix_cell,
            "matrix_cell_scope": cell_scope,
            "reader_cell": args.reader_cell,
            "actual_original_result": result,
            "native_transport": str(mirror / native_cell_directories(args.matrix_cell)[1])
            if args.mode == "original"
            else None,
        }
        if args.mode in {"original", "reader"}:
            if args.mode == "original":
                transport = mirror / native_cell_directories(args.matrix_cell)[1]
            elif args.reader_cell is not None:
                transport = mirror / "output/readiness/reader-cell-transport"
            else:
                transport = mirror / "output/readiness/candidate-transport"
            sys.stdout.write(f"transport_directory={transport}\n")
        atomic_write_bytes_confined(
            scratch,
            scratch / "completed-installed-launch.json",
            (json.dumps(record, sort_keys=True) + "\n").encode(),
            mode=0o600,
        )
        sys.stdout.write(
            json.dumps({"original_os_exit": result["original_exit_code"], "current_root": str(mirror)}, sort_keys=True)
            + "\n"
        )
        return 0
    except (NativeInstalledInvocationFailure, NativePreparationFailure) as error:
        try:
            atomic_write_bytes_confined(
                scratch,
                scratch / "failed-installed-launch.json",
                (
                    json.dumps(
                        {
                            "mode": args.mode,
                            "matrix_cell": args.matrix_cell,
                            "matrix_cell_scope": cell_scope,
                            "reader_cell": args.reader_cell,
                            "actual_original_result": error.result,
                            "refused_because": f"{type(error).__name__}: {error}",
                            "original_deadline_monotonic": deadline,
                            "operation_timeout_seconds": args.timeout,
                            "inner_operation_timeout_seconds": inner_timeout,
                            "launch_retention_reserve_seconds": launch_retention_reserve,
                        },
                        sort_keys=True,
                    )
                    + "\n"
                ).encode(),
                mode=0o600,
            )
        except (OSError, ValueError, TypeError):
            sys.stderr.write("failed launch summary could not be retained; original tool files remain" + "\n")
        sys.stderr.write(
            "installed native original refused; genuine process/raw evidence retained: "
            + f"{type(error).__name__}: {error}"
            + "\n"
        )
        return _signed_failure(error.result)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        sys.stderr.write("installed native Source/Code admission refused: " + str(error) + "\n")
        return 124 if time.monotonic() >= deadline else 1


if __name__ == "__main__":
    raise SystemExit(main())
