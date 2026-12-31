"""Subprocess contract tests for scripts/audit/check_standalone_conformance.py."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from textwrap import indent

import pytest

from infrastructure.project.standalone_conformance import audit_repo
from tests._support.standalone_repo import make_conforming_repo

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "audit" / "check_standalone_conformance.py"


def _run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd or REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_cli_json_passes_conforming_repo(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    result = _run("--repo", str(repo), "--json", "--as-of", "2026-12-25")
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["schema"] == "docxology-standalone-conformance/v1"
    assert payload["ok"] and payload["strict_ok"]
    assert payload["repo"] == "demo"


def test_cli_strict_fails_on_warnings_and_default_passes(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/api/AGENTS.md").unlink()
    default = _run("--root", str(repo), "--as-of", "2026-12-25")
    assert default.returncode == 0, default.stdout
    assert "Warnings (recommended)" in default.stdout
    strict = _run("--root", str(repo), "--strict", "--as-of", "2026-12-25")
    assert strict.returncode == 1
    strict_json = _run("--root", str(repo), "--strict", "--json", "--as-of", "2026-12-25")
    assert strict_json.returncode == 1
    assert json.loads(strict_json.stdout)["strict_ok"] is False


def test_cli_missing_license_fails_and_output_file(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "LICENSE").unlink()
    output = tmp_path / "reports" / "conformance.json"
    result = _run("--repo", str(repo), "--json", "--output", str(output), "--as-of", "2026-12-25")
    assert result.returncode == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["ok"] is False
    assert any(item["id"] == "files.required.LICENSE" and item["status"] == "fail" for item in payload["checks"])
    text = _run("--repo", str(repo), "--as-of", "2026-12-25")
    assert text.returncode == 1
    assert "Failures (required)" in text.stdout
    assert not (tmp_path / "not_there").exists()


def test_cli_write_stubs_non_destructive(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/verification.md").unlink()
    (repo / "docs/api/README.md").write_text("# API\n\nTODO\n", encoding="utf-8")
    result = _run("--repo", str(repo), "--write-stubs", "--json", "--as-of", "2026-12-25")
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert "docs/verification.md" in payload["stubs"]["created"]
    assert "docs/api/README.md" in payload["stubs"]["skipped_existing"]
    assert payload["report"]["ok"] is False
    assert (repo / "docs/verification.md").is_file()


def test_cli_fleet_aggregate_and_print_default_profile(tmp_path: Path) -> None:
    base = tmp_path / "fleet"
    base.mkdir()
    make_conforming_repo(base, "alpha")
    broken = make_conforming_repo(base, "beta")
    (broken / "CHANGELOG.md").unlink()
    result = _run("--fleet", str(base), "--json", "--as-of", "2026-12-25")
    assert result.returncode == 1
    fleet = json.loads(result.stdout)
    assert fleet["repo_count"] == 2
    assert fleet["passed"] == 1 and fleet["failed"] == 1
    profile_result = _run("--print-default-profile")
    assert profile_result.returncode == 0
    profile = json.loads(profile_result.stdout)
    assert "docs/api/README.md" in profile["required_files"]
    assert "CITATION.cff" in profile["required_files"]
    private_profile = json.loads(_run("--print-default-profile", "--visibility", "private").stdout)
    assert "CITATION.cff" not in private_profile["required_files"]


def test_cli_invalid_as_of_and_fleet_with_stubs_errors(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    bad_date = _run("--repo", str(repo), "--as-of", "25-12-2026")
    assert bad_date.returncode == 2
    assert "invalid --as-of" in bad_date.stderr
    fleet_result = _run("--fleet", str(tmp_path), "--write-stubs")
    assert fleet_result.returncode == 2
    assert "--write-stubs is only supported" in fleet_result.stderr


def _check(report: dict, check_id: str) -> dict:
    return next(item for item in report["checks"] if item["id"] == check_id)


def _write_workflow(repo: Path, name: str, text: str) -> Path:
    path = repo / ".github" / "workflows" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("script", "status"),
    [
        ("# TODO: add pytest", "fail"),
        ("pip install pytest", "fail"),
        ("pip install pytest && pytest --version", "fail"),
        ("python -m pytest --help", "fail"),
        ("python3 -m unittest discover -h", "fail"),
        ("uv run --offline pytest -q --collect-only tests/", "fail"),
        (".venv/bin/python -B -m pytest --co", "fail"),
        ("pytest --collectonly && pytest --fixtures", "fail"),
        ("pytest --markers", "fail"),
        ("pytest -V && python -m pytest --collect-only && pytest -q", "pass"),
        ("python -m pip install \\\n  pytest", "fail"),
        ("uv pip install pytest pytest-cov  # python -m pytest", "fail"),
        ("echo 'run pytest && npm test'", "fail"),
        ("echo '&&' pytest", "fail"),
        ('echo ";" python -m unittest', "fail"),
        (r"echo \; pytest", "fail"),
        ("echo 'example\npytest -q\nend'", "fail"),
        ("cat <<EOF\npytest -q\nEOF", "fail"),
        ("cat <<-'END'\n\tpython -m unittest\n\tEND", "fail"),
        ("cat <<'END'\npytest -q\nEND\npip install pytest", "fail"),
        ("uv run --with pytest python -m pip install pytest", "fail"),
        ("uv run --with pytest", "fail"),
        ("python -c 'print(42)' -m pytest", "fail"),
        ("'python -m pytest'", "fail"),
        ("pytest -q", "pass"),
        (".venv/bin/python -B -m pytest -q", "pass"),
        ("python3.14 -I -W error -m unittest discover", "pass"),
        ("uv run --with pytest pytest", "pass"),
        ("uv run --with=pytest --offline python -B -m pytest", "pass"),
        ("cat <<'END'\npytest -q\nEND\npython -m unittest", "pass"),
        ("echo '&&' pytest; uv run pytest", "pass"),
        ("FOO='two words' pytest -q", "pass"),
        ("uv sync --locked\nuv run --offline --no-sync python -m pytest", "pass"),
        ("cd package && python3 -m unittest discover", "pass"),
        ("npm ci && npm run test", "pass"),
        ("python tests/test_example.py", "pass"),
    ],
)
def test_ci_requires_a_test_command_in_a_run_step(tmp_path: Path, script: str, status: str) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_workflow(
        repo,
        "ci.yml",
        "name: pytest\non: [push]\njobs:\n  tests:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - name: run pytest\n        env:\n          RUNNER: unittest\n        run: |\n"
        + indent(script, "          ")
        + "\n",
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert _check(report, "ci.runs-tests")["status"] == status
