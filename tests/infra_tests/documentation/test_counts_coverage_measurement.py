"""Tests for the coverage measurement subprocess policy and workspace (split from test_counts_doc.py)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from infrastructure.core.pipeline.stages import PIPELINE_STAGE_TIMEOUT_SECONDS
from infrastructure.documentation.counts_doc import (
    COVERAGE_MEASUREMENT_TIMEOUT_SECONDS,
    EXEMPLAR_SNAPSHOT,
    _coverage_measurement_data_file,
)
from infrastructure.documentation.counts_coverage import (
    COVERAGE_MEASUREMENT_POLICY_OVERRIDES,
    _coverage_measurement_command,
    _coverage_measurement_environment,
    _coverage_measurement_process_policy,
    _coverage_measurement_workspace,
    _coverage_report_command,
    _coverage_support_identity,
    _fresh_coverage_measurement_data_file,
    _retain_coverage_result,
    _validated_diagnostics_directory,
    measure_exemplar_coverage,
)
from infrastructure.reporting.project_verifier import DEFAULT_PROJECT_VERIFIER_TIMEOUT_SECONDS

from tests.infra_tests.documentation._counts_doc_helpers import (
    _coverage_support_file_snapshot,
    _initialize_test_git_repository,
    _regular_file_snapshot,
    _repo_root,
    _write_test_coverage_support_closure,
)


# Several cases create temporary Git trees and exercise subprocess-backed
# provenance discovery. They are bounded, but can exceed the repository's
# 10-second default when the complete coverage suite is under load.
pytestmark = pytest.mark.timeout(30)


@pytest.mark.timeout(90)
def test_coverage_measurement_release_profile_executes_native_collection(tmp_path: Path) -> None:
    """The real documentation consumer includes slow tests, but not live services."""
    project = tmp_path / "native-coverage"
    project.mkdir()
    (project / ".venv").symlink_to(Path(sys.prefix), target_is_directory=True)
    (project / "src").mkdir()
    (project / "tests").mkdir()
    (project / "src/native_module.py").write_text("def answer():\n return 7\n")
    (project / "pyproject.toml").write_text(
        '[project]\nname = "native-coverage"\nversion = "0.0.0"\nrequires-python = ">=3.14"\n'
        "[tool.pytest.ini_options]\n"
        'addopts = "-p pytest_cov.plugin --strict-markers -m native_other"\n'
        'markers = ["native(payload): native signature", "native_other: native default", "slow: slow case"]\n'
    )
    (project / "tests/conftest.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))\n"
        "def pytest_configure(config):\n"
        " config.addinivalue_line('markers', 'network(reason): native plugin service')\n"
    )
    (project / "tests/test_native.py").write_text(
        "import pytest\nfrom native_module import answer\n"
        "@pytest.mark.native(payload='signature')\n@pytest.mark.slow\n"
        "def test_release_slow(pytestconfig):\n"
        " assert answer() == 7\n"
        " assert 'not slow' not in pytestconfig.option.markexpr\n"
        " assert 'not network' in pytestconfig.option.markexpr\n"
        "@pytest.mark.network(reason='service')\n"
        "def test_service():\n pytest.fail('excluded service ran')\n"
    )
    environment = _coverage_measurement_environment(project / ".coverage")
    environment["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    environment.pop("PYTEST_ADDOPTS", None)
    environment.pop("PYTEST_PLUGINS", None)
    # Prepare only this dependency-free fixture's genuine lock, offline; the
    # measurement itself must consume the existing runtime without syncing it.
    locked = subprocess.run(
        ["uv", "lock", "--offline", "--no-python-downloads", "--python", sys.executable, "--project", str(project)],
        env={**environment, "UV_LOCKED": "false"},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert locked.returncode == 0, locked.stdout + locked.stderr
    result = subprocess.run(
        _coverage_measurement_command(project),
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed, 1 deselected" in result.stdout
    from coverage import Coverage

    measured = Coverage(data_file=str(project / ".coverage"))
    measured.load()
    assert measured.report() == 100


def test_active_coverage_measurement_selects_only_the_chunked_verifier() -> None:
    canonical = Path("/repo/projects/templates/template_active_inference")
    disposable = Path("/tmp/coverage/template_active_inference")

    direct = _coverage_measurement_command(canonical)
    isolated = _coverage_measurement_command(disposable, environment_project_dir=canonical)

    expected_tail = [
        "--extra",
        "dev",
        str(canonical / ".venv/bin/python"),
        "scripts/run_full_verification.py",
        "--coverage-only",
        "--profile",
        "release",
    ]
    expected_prefix = [
        "uv",
        "run",
        "--locked",
        "--no-sync",
        "--offline",
        "--no-python-downloads",
        "--python",
        str(canonical / ".venv/bin/python"),
        "--project",
        str(canonical),
    ]
    assert direct == [*expected_prefix, "--directory", str(canonical), *expected_tail]
    assert isolated == [
        *expected_prefix,
        "--directory",
        str(disposable),
        *expected_tail,
    ]

    assert _coverage_report_command(disposable, environment_project_dir=canonical) == [
        *expected_prefix,
        "--directory",
        str(disposable),
        str(canonical / ".venv/bin/python"),
        "-m",
        "coverage",
        "report",
        "--precision=2",
    ]


def test_coverage_measurement_default_policy_stays_bounded() -> None:
    policy = _coverage_measurement_process_policy("template_code_project")

    assert policy.policy_id == "coverage-measurement"
    assert policy.timeout_seconds == COVERAGE_MEASUREMENT_TIMEOUT_SECONDS == 1800


def test_active_inference_coverage_measurement_has_scoped_ceiling() -> None:
    policy = _coverage_measurement_process_policy("template_active_inference")
    override = COVERAGE_MEASUREMENT_POLICY_OVERRIDES["template_active_inference"]

    assert policy.policy_id == "coverage-measurement-active-inference"
    assert policy.timeout_seconds == override.timeout_seconds == DEFAULT_PROJECT_VERIFIER_TIMEOUT_SECONDS == 6900
    assert policy.timeout_seconds < PIPELINE_STAGE_TIMEOUT_SECONDS == 12000
    assert override.strategy_id == "state-isolated-chunked-coverage"
    assert override.uv_run_args[-2:] == ("--profile", "release")


def test_coverage_timeout_overrides_are_public_and_drive_a_real_subprocess(tmp_path: Path) -> None:
    from infrastructure.core.subprocess_policy import INTENTIONAL_SUBPROCESS_POLICIES, run_with_policy

    public_names = {snapshot.name for snapshot in EXEMPLAR_SNAPSHOT}
    assert set(COVERAGE_MEASUREMENT_POLICY_OVERRIDES) == {"template_active_inference"}
    assert set(COVERAGE_MEASUREMENT_POLICY_OVERRIDES).issubset(public_names)

    policy = _coverage_measurement_process_policy("template_active_inference")
    inventory = {row.policy_id: row for row in INTENTIONAL_SUBPROCESS_POLICIES}
    assert inventory[policy.policy_id] == policy
    result = run_with_policy(
        (sys.executable, "-c", "print('coverage-policy-ok')"),
        cwd=tmp_path,
        env={"PATH": os.environ.get("PATH", "")},
        policy=policy,
    )

    assert result.returncode == 0
    assert result.timed_out is False
    assert result.stdout.strip() == "coverage-policy-ok"


def test_coverage_measurement_data_file_is_absolute_for_relative_checkout() -> None:
    """Coverage cleanup must target the same path the subprocess writes."""
    checkout = Path("relative-checkout")

    data_file = _coverage_measurement_data_file(checkout, "demo")

    assert data_file == checkout.resolve() / "projects" / "templates" / "demo" / ".coverage.measure_demo"
    assert data_file.is_absolute()


def test_coverage_measurement_starts_with_a_fresh_data_file(tmp_path: Path) -> None:
    stale = tmp_path / ".coverage.measure_demo"
    stale.write_bytes(b"stale coverage database")

    data_file = _fresh_coverage_measurement_data_file(tmp_path, "demo")

    assert data_file == stale
    assert not data_file.exists()


def test_coverage_measurement_environment_strips_conflicting_child_opt_ins(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEMPLATE_ACTIVE_INFERENCE_ALLOW_GATE_REBUILD", "1")
    monkeypatch.setenv("UV_FROZEN", "true")
    monkeypatch.setenv("UV_NO_SYNC", "true")
    monkeypatch.setenv("UV_LOCKED", "true")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "external.git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path / "external-worktree"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "external.index"))
    monkeypatch.setenv("GIT_OBJECT_DIRECTORY", str(tmp_path / "external-objects"))
    monkeypatch.setenv("GIT_ALTERNATE_OBJECT_DIRECTORIES", str(tmp_path / "external-alternates"))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setenv("GIT_COMMON_DIR", str(tmp_path / "external-common"))
    monkeypatch.setenv("GIT_DISCOVERY_ACROSS_FILESYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.hooksPath")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", str(tmp_path / "external-hooks"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "external-global-config"))
    monkeypatch.setenv("GIT_TEMPLATE_DIR", str(tmp_path / "external-template"))
    monkeypatch.setenv("GIT_NO_REPLACE_OBJECTS", "0")
    monkeypatch.setenv("GIT_REPLACE_REF_BASE", "refs/owned-substitution/")
    data_file = tmp_path / ".coverage.measure_demo"

    environment = _coverage_measurement_environment(data_file)

    assert "TEMPLATE_ACTIVE_INFERENCE_ALLOW_GATE_REBUILD" not in environment
    assert "UV_FROZEN" not in environment
    assert "UV_NO_SYNC" not in environment
    assert "GIT_DIR" not in environment
    assert "GIT_WORK_TREE" not in environment
    assert "GIT_INDEX_FILE" not in environment
    assert "GIT_OBJECT_DIRECTORY" not in environment
    assert "GIT_ALTERNATE_OBJECT_DIRECTORIES" not in environment
    assert "GIT_CEILING_DIRECTORIES" not in environment
    assert "GIT_COMMON_DIR" not in environment
    assert "GIT_DISCOVERY_ACROSS_FILESYSTEM" not in environment
    assert "GIT_CONFIG_COUNT" not in environment
    assert "GIT_CONFIG_KEY_0" not in environment
    assert "GIT_CONFIG_VALUE_0" not in environment
    assert environment["GIT_CONFIG_GLOBAL"] == os.devnull
    assert environment["GIT_CONFIG_NOSYSTEM"] == "1"
    assert environment["GIT_CONFIG_SYSTEM"] == os.devnull
    assert "GIT_TEMPLATE_DIR" not in environment
    assert environment["GIT_NO_REPLACE_OBJECTS"] == "1"
    assert "GIT_REPLACE_REF_BASE" not in environment
    assert environment["UV_LOCKED"] == "true"
    assert environment["COVERAGE_FILE"] == str(data_file)


# Consumes the canonical exemplar's prepared .venv; measurement never syncs or acquires.
@pytest.mark.slow
def test_active_locked_uv_measurement_and_report_probes_ignore_inherited_frozen_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy

    monkeypatch.setenv("UV_FROZEN", "true")
    monkeypatch.setenv("UV_NO_SYNC", "true")
    decoy = tmp_path / "unexpected-environment"
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(decoy))
    monkeypatch.setenv("UV_PYTHON", "/invented/unavailable-python")
    monkeypatch.setenv("UV_ACTIVE", "true")
    monkeypatch.setenv("VIRTUAL_ENV", str(decoy))
    project = _repo_root() / "projects" / "templates" / "template_active_inference"
    originals = {
        name: hashlib.sha256((project / name).read_bytes()).hexdigest() for name in ("pyproject.toml", "uv.lock")
    }
    environment = _coverage_measurement_environment(tmp_path / ".coverage.measure_probe")
    prefix = (
        "uv",
        "run",
        "--locked",
        "--no-sync",
        "--offline",
        "--no-python-downloads",
        "--python",
        str(project / ".venv/bin/python"),
        "--project",
        str(project),
        "--directory",
        str(tmp_path),
        str(project / ".venv/bin/python"),
    )
    commands = (
        (*prefix, "-c", "import json,sys;print(json.dumps({'prefix':sys.prefix,'executable':sys.executable}))"),
        (*prefix, "-m", "coverage", "--version"),
    )

    results = [
        run_with_policy(
            command,
            cwd=_repo_root(),
            env=environment,
            policy=SubprocessPolicy(
                policy_id=f"coverage-locked-probe-{index}",
                source_path="infrastructure/documentation/counts_coverage.py",
                timeout_seconds=30,
            ),
        )
        for index, command in enumerate(commands)
    ]

    assert all(result.returncode == 0 for result in results)
    assert all(result.timed_out is False for result in results)
    assert all(not result.command_error for result in results)
    observed = json.loads(results[0].stdout)
    assert Path(observed["prefix"]).resolve() == (project / ".venv").resolve()
    assert Path(observed["executable"]).absolute() == (project / ".venv/bin/python").absolute()
    assert "Coverage.py" in results[1].stdout
    assert not decoy.exists()
    assert originals == {name: hashlib.sha256((project / name).read_bytes()).hexdigest() for name in originals}


def test_coverage_measurement_refuses_missing_prepared_environment_before_uv(tmp_path: Path) -> None:
    project = tmp_path / "projects/templates/template_code_project"
    project.mkdir(parents=True)
    (project / "pyproject.toml").write_text('[project]\nname="invented-owned-project"\nversion="1.0.0"\n')
    with pytest.raises(RuntimeError, match="prepared own Python environment is required"):
        measure_exemplar_coverage(tmp_path, project.name)
    assert not (project / ".venv").exists()
    assert not (project / "uv.lock").exists()


@pytest.mark.parametrize("exit_code,phase", [(0, "report"), (7, "measurement")])
def test_coverage_diagnostics_preserve_real_complete_streams_and_prior_attempt(
    tmp_path: Path, exit_code: int, phase: str
) -> None:
    from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy

    policy = SubprocessPolicy(
        policy_id="coverage-diagnostic-control",
        source_path="infrastructure/documentation/counts_coverage.py",
        timeout_seconds=10,
    )
    result = run_with_policy(
        [
            sys.executable,
            "-c",
            "import sys; "
            "print('first stdout evidence'); "
            "print('\\n'.join('body line ' + str(i) for i in range(40))); "
            "print('first stderr evidence', file=sys.stderr); "
            f"sys.exit({exit_code})",
        ],
        cwd=tmp_path,
        env={"PATH": os.environ.get("PATH", "")},
        policy=policy,
    )
    assert result.returncode == exit_code and not result.timed_out
    attempt = tmp_path / "retained-attempt"
    attempt.mkdir()
    _retain_coverage_result(attempt, "owned-diagnostic-control", phase, result, policy, 1.0)
    before = {path.name: path.read_bytes() for path in attempt.iterdir()}
    assert (attempt / f"{phase}.stdout.log").read_text() == result.stdout
    assert (attempt / f"{phase}.stderr.log").read_text() == result.stderr
    assert "first stdout evidence" in result.stdout and "body line 39" in result.stdout
    record = json.loads((attempt / f"{phase}.json").read_text())
    assert record["returncode"] == exit_code
    assert record["original_returncode"] == result.original_returncode
    assert record["timed_out"] is False and record["custody_refused"] is False
    assert record["command_error"] == result.command_error
    assert record["phase"] == phase and record["timeout_seconds"] == 10
    with pytest.raises(FileExistsError):
        _retain_coverage_result(attempt, "owned-diagnostic-control", phase, result, policy, 2.0)
    assert {path.name: path.read_bytes() for path in attempt.iterdir()} == before


def test_coverage_diagnostics_refuse_source_directories_before_measurement(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(ValueError, match="outside the repository and selected SDK"):
        measure_exemplar_coverage(repo, "absent", diagnostics_directory=repo)
    with pytest.raises(ValueError, match="outside the repository and selected SDK"):
        _validated_diagnostics_directory(repo, Path(__file__).resolve().parents[3])
    assert list(repo.iterdir()) == []


@pytest.mark.parametrize(
    "mode, exit_code, delay",
    (("success", 0, 0.0), ("failure", 7, 0.0), ("timeout", 0, 30.0)),
)
def test_active_coverage_workspace_confines_mutation_and_cleans_after_subprocess(
    tmp_path: Path,
    mode: str,
    exit_code: int,
    delay: float,
) -> None:
    from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy

    repo_root = tmp_path / "repo"
    project = repo_root / "projects" / "templates" / "template_active_inference"
    source = project / "src" / "sentinel.py"
    output = project / "output" / "sentinel.json"
    coverage_config = project / ".coveragerc"
    stale_coverage_data = project / ".coverage.measure_stale"
    source.parent.mkdir(parents=True)
    output.parent.mkdir(parents=True)
    source.write_bytes(b"SOURCE-ORIGINAL\n")
    output.write_bytes(b"OUTPUT-ORIGINAL\n")
    coverage_config.write_bytes(b"[run]\nbranch = true\n")
    stale_coverage_data.write_bytes(b"STALE-COVERAGE\n")
    _write_test_coverage_support_closure(repo_root)
    _initialize_test_git_repository(repo_root)
    source_mtime = source.stat().st_mtime_ns
    output_mtime = output.stat().st_mtime_ns
    support_before = _coverage_support_file_snapshot(repo_root)
    worker = (
        "import pathlib,sys,time; "
        "root=pathlib.Path(sys.argv[1]); "
        "repo=root.parents[2]; "
        "(root/'src'/'sentinel.py').unlink(); "
        "(root/'output'/'sentinel.json').write_bytes(b'OUTPUT-MUTATED\\n'); "
        "(root/'output'/'created.json').write_bytes(b'CREATED\\n'); "
        "(repo/'projects'/'AGENTS.md').unlink(); "
        "(repo/'AGENTS.md').write_bytes(b'SUPPORT-MUTATED\\n'); "
        "(repo/'docs'/'RUN_GUIDE.md').write_bytes(b'SUPPORT-MUTATED\\n'); "
        "(repo/'docs'/'created-by-test.md').write_bytes(b'CREATED\\n'); "
        "time.sleep(float(sys.argv[2])); "
        "raise SystemExit(int(sys.argv[3]))"
    )

    with _coverage_measurement_workspace(repo_root, "template_active_inference") as (_, disposable):
        temporary_repository = disposable.parents[2]
        assert disposable.relative_to(temporary_repository) == Path("projects/templates/template_active_inference")
        assert (disposable / ".coveragerc").read_bytes() == b"[run]\nbranch = true\n"
        assert not (disposable / ".coverage.measure_stale").exists()
        result = run_with_policy(
            # This worker only needs the standard library. Avoid importing the
            # installed environment on the clock of a short-lived sentinel.
            (sys.executable, "-I", "-S", "-B", "-c", worker, str(disposable), str(delay), str(exit_code)),
            cwd=disposable,
            env={"PATH": os.environ.get("PATH", "")},
            policy=SubprocessPolicy(
                policy_id=f"coverage-copy-{mode}",
                source_path="infrastructure/documentation/counts_coverage.py",
                # The same clock covers guardian startup, worker launch and
                # mutations. Only the sleeping child should outlive it.
                timeout_seconds=10,
            ),
        )
        assert result.timed_out is (mode == "timeout"), (result.command_error, result.stderr[-500:])
        assert result.pid is not None and not result.custody_refused
        if mode == "timeout":
            assert result.returncode < 0
            assert result.original_returncode is not None and result.original_returncode < 0
        else:
            assert result.returncode == result.original_returncode == exit_code
        assert not (temporary_repository / "projects" / "AGENTS.md").exists()
        assert (temporary_repository / "AGENTS.md").read_bytes() == b"SUPPORT-MUTATED\n"
        assert (temporary_repository / "docs" / "created-by-test.md").is_file()
        assert source.read_bytes() == b"SOURCE-ORIGINAL\n"
        assert output.read_bytes() == b"OUTPUT-ORIGINAL\n"
        assert not (project / "output" / "created.json").exists()
        assert _coverage_support_file_snapshot(repo_root) == support_before
        assert not (repo_root / "docs" / "created-by-test.md").exists()

    assert not temporary_repository.exists()
    assert source.stat().st_mtime_ns == source_mtime
    assert output.stat().st_mtime_ns == output_mtime
    assert _coverage_support_file_snapshot(repo_root) == support_before


def test_active_coverage_workspace_has_exact_isolated_git_identity(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    project = repo_root / "projects" / "templates" / "template_active_inference"
    source = project / "src" / "sentinel.py"
    output = project / "output" / "sentinel.json"
    source.parent.mkdir(parents=True)
    output.parent.mkdir(parents=True)
    source.write_bytes(b"SOURCE\n")
    output.write_bytes(b"OUTPUT\n")
    _write_test_coverage_support_closure(repo_root)
    canonical_head = _initialize_test_git_repository(repo_root)
    canonical_git = repo_root / ".git"
    canonical_git_before = _regular_file_snapshot(canonical_git)

    with _coverage_measurement_workspace(repo_root, "template_active_inference") as (_, disposable):
        disposable_repository = disposable.parents[2]
        disposable_head = subprocess.run(
            ["git", "-C", str(disposable), "rev-parse", "--verify", "HEAD^{commit}"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        assert disposable_head == canonical_head
        assert disposable.relative_to(disposable_repository) == Path("projects/templates/template_active_inference")
        disposable_top_level = subprocess.run(
            ["git", "-C", str(disposable), "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        assert Path(disposable_top_level).resolve() == disposable_repository.resolve()
        assert _coverage_support_identity(disposable_repository) == _coverage_support_identity(repo_root)
        assert not (disposable / ".git").exists()
        assert (disposable_repository / ".git").is_dir()
        assert (disposable_repository / ".git").resolve() != canonical_git.resolve()
        disposable_git = (disposable_repository / ".git").resolve()
        for git_path_args in (
            ("--git-dir",),
            ("--git-common-dir",),
            ("--git-path", "index"),
            ("--git-path", "index.lock"),
            ("--git-path", "HEAD.lock"),
            ("--git-path", "logs"),
            ("--git-path", "objects"),
            ("--git-path", "packed-refs.lock"),
            ("--git-path", "refs"),
        ):
            raw_path = subprocess.run(
                ["git", "-C", str(disposable), "rev-parse", *git_path_args],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            resolved_path = (disposable / raw_path).resolve(strict=False)
            assert resolved_path == disposable_git or resolved_path.is_relative_to(disposable_git)
        assert (disposable_git / "objects" / "info" / "alternates").read_text(encoding="utf-8").strip() == str(
            (canonical_git / "objects").resolve()
        )
        config = (disposable_git / "config").read_text(encoding="utf-8")
        assert "hooksPath" not in config
        assert "[remote " not in config

        subprocess.run(
            ["git", "-C", str(disposable), "update-ref", "refs/heads/disposable-only", "HEAD"],
            check=True,
        )
        canonical_ref = subprocess.run(
            ["git", "-C", str(repo_root), "show-ref", "--verify", "refs/heads/disposable-only"],
            capture_output=True,
            text=True,
        )
        assert canonical_ref.returncode != 0
        assert source.read_bytes() == b"SOURCE\n"
        assert output.read_bytes() == b"OUTPUT\n"

    assert _regular_file_snapshot(canonical_git) == canonical_git_before
