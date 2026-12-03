"""Real complete Git Source controls for preimport provider batching.

These controls use the production Source admission factory and the existing
owned complete-public-source fixture. They do not grant installed acceptance.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping
from pathlib import Path
from textwrap import indent
from uuid import uuid4

import pytest

import infrastructure
from infrastructure.core.implementation_custody import bytecode_audit_bootstrap, capture_implementation_custody
from infrastructure.project.copy_exemplar import export_exemplar
from infrastructure.project.public_acceptance_dependencies import MissingRuntimeProvider
from infrastructure.project.public_package_dependencies import local_dependency_closure
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_project_provider_batch import admitted_native_provider_batch
from infrastructure.reporting.native_source_provider_bootstrap import (
    native_project_audit_roots,
    selected_sdk_native_command,
)
from infrastructure.reporting.native_format_joint_source import admitted_native_providers
from infrastructure.reporting.native_source_external_admission import (
    NativeExternalSourceBindings,
    NativeSourceContext,
    admit_external_native_source,
    _anchored_directory_identity,
    _verify_source_directory_identities,
)
from tests.infra_tests.project.test_public_reference import (
    _clone_complete_reference,
    complete_reference as complete_reference,
)

pytestmark = pytest.mark.timeout(1800)


@pytest.mark.parametrize("scope", ("templates/template_formal", "templates/template_prose_project"))
@pytest.mark.parametrize("case", ("owned", "foreign", "provider-only"))
def test_native_suite_admits_exact_project_audit_roots(tmp_path: Path, scope: str, case: str) -> None:
    project = tmp_path / "projects" / scope
    files = tuple(project / name for name in ("src/owned.py", "scripts/owned.py", "tests/test_owned.py", "conftest.py"))
    foreign_scope = "templates/template_storybook"
    foreign = tmp_path / "projects" / foreign_scope / "src/foreign.py"
    for path in (*files, foreign):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("VALUE = 23\n", encoding="utf-8")

    roots = native_project_audit_roots(tmp_path, scope)
    assert roots == (project / "src", project / "scripts", project / "tests", project / "conftest.py")
    origin = tmp_path / "retired-origin"
    assert native_project_audit_roots(tmp_path, scope, original_root=origin) == tuple(
        origin / path.relative_to(tmp_path) for path in roots
    )

    sdk = Path(infrastructure.__file__).resolve().parent
    audit = bytecode_audit_bootstrap((sdk,) if case == "provider-only" else (sdk, *roots), None)
    program = (
        "import runpy,sys,tempfile\nfrom pathlib import Path\n"
        "with tempfile.TemporaryDirectory() as cache:\n"
        "    sys.pycache_prefix = str(Path(cache).resolve())\n" + indent(audit, "    ") + "\n"
        "    sys.path.insert(0, sys.argv[1])\n"
        "    from infrastructure.project.public_acceptance_evidence import verify_runtime_execution\n"
        "    root, scope = Path(sys.argv[2]), sys.argv[3]\n"
        "    for path in sys.argv[4:]:\n"
        "        assert runpy.run_path(path)['VALUE'] == 23\n"
        "    verify_runtime_execution(root / 'projects' / scope, root=root, scope=scope)\n"
        "    assert all(path in sys._template_executed_bytecode_audit['snapshot']() for path in sys.argv[4:])\n"
    )
    observed_scope, executed = (foreign_scope, (foreign,)) if case == "foreign" else (scope, files)
    result = subprocess.run(
        [sys.executable, "-IB", "-c", program, str(sdk.parent), str(tmp_path), observed_scope, *map(str, executed)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if case == "owned":
        assert result.returncode == 0, result.stderr
    else:
        assert result.returncode != 0 and "public source is outside the pre-import audit roots" in result.stderr


@pytest.mark.parametrize("control", ("search-only", "symlink", "replacement"))
def test_native_directory_identity_keeps_confined_search_only_witnesses(tmp_path: Path, control: str) -> None:
    directory = tmp_path.resolve() / "runner"
    directory.mkdir()
    deadline = time.monotonic() + 30
    expected = directory.stat().st_dev, directory.stat().st_ino
    assert _anchored_directory_identity(directory, deadline) == expected
    if control == "search-only":
        directory.chmod(0o111)
        try:
            if os.geteuid() != 0:
                with pytest.raises(PermissionError):
                    tuple(directory.iterdir())
            if hasattr(os, "O_PATH") or os.geteuid() == 0:
                assert _anchored_directory_identity(directory, deadline) == expected
                _verify_source_directory_identities(((directory, expected),), deadline)
            else:
                # Platforms without search-only descriptors retain the
                # existing readable-directory fallback and fail closed.
                with pytest.raises(ValueError):
                    _anchored_directory_identity(directory, deadline)
            assert directory.stat().st_mode & 0o777 == 0o111
        finally:
            directory.chmod(0o700)
    elif control == "symlink":
        alias = directory.with_name("runner-alias")
        alias.symlink_to(directory, target_is_directory=True)
        with pytest.raises(ValueError):
            _anchored_directory_identity(alias, deadline)
    else:
        directory.rename(directory.with_name("runner-original"))
        directory.mkdir()
        with pytest.raises(ValueError):
            _verify_source_directory_identities(((directory, expected),), deadline)


class _ABANominations(Mapping[str, Path]):
    """An external nomination input mutates owned DATA during enumeration.

    No application function is substituted. Iteration is deliberately hostile
    input behavior at the production Mapping boundary, after opening custody.
    """

    def __init__(self, target: Path, entries: Mapping[str, Path]) -> None:
        self.target = target
        self.entries = dict(entries)
        self.mutated = False

    def __iter__(self) -> Iterator[str]:
        if not self.mutated:
            original = self.target.read_bytes()
            try:
                self.target.write_bytes(original + b"\nOwned nomination ABA control.\n")
            finally:
                self.target.write_bytes(original)
            self.mutated = True
        return iter(self.entries)

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, key: str) -> Path:
        return self.entries[key]


class _ABANativeArguments(tuple[str, ...]):
    """A genuine tuple input restores Source bytes during argument expansion.

    The constructor accepts tuple arguments and expands them inside its Source
    boundary. This input exercises that actual Python iteration protocol; no
    application callable, dependency, owner or provider is substituted.
    """

    target: Path
    mutated: bool

    def __new__(cls, target: Path, entries: tuple[str, ...]) -> _ABANativeArguments:
        result = super().__new__(cls, entries)
        result.target = target
        result.mutated = False
        return result

    def __iter__(self) -> Iterator[str]:
        if not self.mutated:
            original = self.target.read_bytes()
            try:
                self.target.write_bytes(original + b"\nOwned command argument ABA control.\n")
            finally:
                self.target.write_bytes(original)
            self.mutated = True
        return super().__iter__()


def test_genuine_batch_matches_single_factories_and_refuses_changed_source(
    complete_reference: tuple[Path, str, str], tmp_path: Path
) -> None:
    """One real admitted mirror covers selection, input refusal and mutation.

    Keep the final mutation in this same case: a restored file still invalidates
    held custody, so no later test may accidentally reuse this Source context.
    The two complete owned trees require roughly twice the public source size.
    """
    original, commit, fingerprint = complete_reference
    deadline = time.monotonic() + 1200
    mirror = _clone_complete_reference(complete_reference, tmp_path / "current-full-git-mirror", deadline=deadline)
    selected_sdk = Path(infrastructure.__file__).absolute().parent
    metadata = mirror.stat()

    def admit_context() -> NativeSourceContext:
        return admit_external_native_source(
            NativeExternalSourceBindings(
                original,
                commit,
                fingerprint,
                mirror,
                (metadata.st_dev, metadata.st_ino),
                selected_sdk,
                json.dumps(capture_implementation_custody(), sort_keys=True).encode(),
                uuid4().hex,
            ),
            deadline=deadline,
        )

    context = admit_context()
    interpreter = Path(sys.executable)
    reader = context.current_source_reader
    independent = tuple(
        scope
        for scope in PUBLIC_PROJECT_NAMES
        if not any(provider != "root" for provider in local_dependency_closure(mirror, scope, reader=reader))
    )
    assert independent, "The genuine public roster must contain an independent no-provider scope"
    consumer = "templates/template_advanced_literature_review"
    meta = "templates/template_literature_meta_analysis"
    scopes = independent[0], consumer
    scratch = tmp_path / "meta-build"
    scratch.mkdir()
    evidence = mirror / "output/readiness/provider-batch-control"
    evidence.mkdir(parents=True)
    implementation_input = evidence / "selected-sdk-implementation.json"
    implementation_input.write_bytes(context.bindings.expected_implementation_bytes)
    positive_closure = evidence / "selected-sdk-positive-closure"
    positive_closure.mkdir()
    worker_arguments = ("owned-native-construction-control", "--no-child-is-launched")
    command = selected_sdk_native_command(
        interpreter.absolute(),
        context,
        worker_arguments,
        scope=scopes[0],
        provider_audit_roots=(),
        implementation_binding_path=implementation_input,
        audit_closure_directory=positive_closure,
        deadline=deadline,
    )
    audit = bytecode_audit_bootstrap((selected_sdk, *native_project_audit_roots(mirror, scopes[0])), None)
    assert audit.splitlines()[-1] in command[3]
    assert not tuple(positive_closure.iterdir())
    assert context.current_source_reader.unchanged()
    source = scratch / "template_literature_meta_analysis"
    # The complete fixture can commit existing root egg-info's five runtime
    # records (PKG-INFO, SOURCES.txt, dependency_links.txt, requires.txt and
    # top_level.txt). The canonical copier omits installation metadata. This
    # test exercises provider wheel admission, not the full archive contract;
    # every wheel code/data byte still passes genuine Source inspection.
    export_exemplar(mirror, meta, source, deadline_monotonic=deadline)
    wheel_directory = evidence / "wheels"
    uv = shutil.which("uv")
    assert uv is not None
    built = subprocess.run(
        [
            uv,
            "build",
            "--wheel",
            "--offline",
            "--no-config",
            "--no-python-downloads",
            "--no-build-isolation",
            "--python",
            str(interpreter),
            "--out-dir",
            str(wheel_directory),
            str(source),
        ],
        cwd=scratch,
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert built.returncode == 0, built.stderr.decode(errors="replace")
    actual_wheels = tuple(wheel_directory.glob("*.whl"))
    assert len(actual_wheels) == 1
    nominations = {meta: actual_wheels[0]}
    expected = {
        scope: admitted_native_providers(context, scope, nominations, interpreter, deadline=deadline)
        for scope in scopes
    }
    assert expected[independent[0]] == ({}, ())
    assert set(expected[consumer][0]) == {meta}
    assert expected[consumer][1] and all(
        path.name == "template_literature_meta_analysis" for path in expected[consumer][1]
    )
    assert admitted_native_provider_batch(context, scopes, nominations, interpreter, deadline=deadline) == expected
    # The first scope succeeds, but the later genuine dependency has no wheel.
    # No partial result may escape the batch when that later admission fails.
    with pytest.raises(MissingRuntimeProvider):
        admitted_native_provider_batch(context, scopes, {}, interpreter, deadline=deadline)

    for invalid in (
        (),
        (scopes[0], scopes[0]),
        ("root",),
        ("working/untrusted",),
        (PUBLIC_PROJECT_NAMES[0] + "-other",),
    ):
        with pytest.raises(ValueError, match="distinct public scopes"):
            admitted_native_provider_batch(context, invalid, {}, interpreter, deadline=deadline)
    with pytest.raises(ValueError, match="distinct public scopes"):
        admitted_native_provider_batch(context, list(scopes), {}, interpreter, deadline=deadline)  # type: ignore[arg-type]
    with pytest.raises(TimeoutError):
        admitted_native_provider_batch(context, scopes, {}, interpreter, deadline=time.monotonic() - 1)

    target = mirror / "README.md"
    original_bytes = target.read_bytes()
    try:
        target.write_bytes(original_bytes + b"\nOwned changed Source negative control.\n")
        assert not reader.unchanged()
        with pytest.raises(ValueError):
            admitted_native_provider_batch(context, scopes, {}, interpreter, deadline=deadline)
    finally:
        target.write_bytes(original_bytes)
    assert original.joinpath("README.md").read_bytes() == original_bytes
    # Restoring bytes cannot restore held inode/mtime/ctime custody. A fresh
    # production admission is needed before each separate mid-batch ABA.
    context = admit_context()
    wheel = actual_wheels[0]
    wheel_bytes = wheel.read_bytes()
    context.current_source_reader.read(wheel.relative_to(mirror).as_posix())
    hostile_wheel = _ABANominations(wheel, nominations)
    with pytest.raises(ValueError):
        admitted_native_provider_batch(context, scopes, hostile_wheel, interpreter, deadline=deadline)
    assert hostile_wheel.mutated and wheel.read_bytes() == wheel_bytes
    assert not context.current_source_reader.unchanged()

    context = admit_context()
    hostile = _ABANominations(target, nominations)
    with pytest.raises(ValueError):
        admitted_native_provider_batch(context, scopes, hostile, interpreter, deadline=deadline)
    assert hostile.mutated and target.read_bytes() == original_bytes
    assert not context.current_source_reader.unchanged()
    assert original.joinpath("README.md").read_bytes() == original_bytes

    # The actual command constructor must also retain its closing boundary when
    # an accepted tuple's iteration restores Source bytes before returning.
    context = admit_context()
    implementation_input.write_bytes(context.bindings.expected_implementation_bytes)
    hostile_closure = evidence / "selected-sdk-aba-closure"
    hostile_closure.mkdir()
    hostile_arguments = _ABANativeArguments(target, worker_arguments)
    with pytest.raises(ValueError):
        selected_sdk_native_command(
            interpreter.absolute(),
            context,
            hostile_arguments,
            scope=scopes[0],
            provider_audit_roots=(),
            implementation_binding_path=implementation_input,
            audit_closure_directory=hostile_closure,
            deadline=deadline,
        )
    assert hostile_arguments.mutated
    assert target.read_bytes() == original_bytes
    assert original.joinpath("README.md").read_bytes() == original_bytes
    assert not context.current_source_reader.unchanged()
    assert not tuple(hostile_closure.iterdir())


def test_provider_batch_refuses_context_free_inputs_without_source_authority(tmp_path: Path) -> None:
    """Invalid objects never become Source by satisfying a structural interface."""
    for invalid in (None, object()):
        with pytest.raises(ValueError, match="genuine Source"):
            admitted_native_provider_batch(
                invalid,  # type: ignore[arg-type]
                (PUBLIC_PROJECT_NAMES[0],),
                {},
                tmp_path / "python",
                deadline=time.monotonic() + 60,
            )
