"""Actual metadata, Git revisions, and archives for root acceptance handoffs."""

from __future__ import annotations

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from infrastructure.publishing.release_acceptance import (
    ARTIFACT_NAME,
    RECEIPT_PATH,
    MissingAcceptanceHandoff,
    admit_acceptance_archive,
    main,
    positive_id,
    validate_candidate_handoff,
    validate_handoff_inputs,
    validate_hosted_handoff,
)
from infrastructure.publishing.root_release_contract import RUNTIME_VERSION_PROVIDER_SOURCE
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.readiness_receipts import SCHEMA_VERSION, source_fingerprint


def _root(root: Path, version: str = "4.0.1") -> str:
    (root / "pyproject.toml").write_text(f'[project]\nname="research-project-template"\nversion="{version}"\n')
    (root / "CHANGELOG.md").write_text(f"## [{version}] - Unreleased\n")
    (root / ".python-version").write_text("3.14\n")
    (root / "infrastructure").mkdir()
    (root / "infrastructure/_version.py").write_text(RUNTIME_VERSION_PROVIDER_SOURCE)
    from tests.infra_tests.reporting.test_required_readiness import _root_policy_declaration

    _root_policy_declaration(root)
    for argv in (
        ["git", "init", "--quiet", str(root)],
        [
            "git",
            "-C",
            str(root),
            "add",
            "pyproject.toml",
            "CHANGELOG.md",
            ".python-version",
            "infrastructure/_version.py",
            "infrastructure/config",
            "tests",
        ],
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=Public Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "--quiet",
            "-m",
            "public candidate fixture",
        ],
    ):
        subprocess.run(argv, check=True, capture_output=True, timeout=10)
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=5
    ).stdout.strip()


def _hosted(revision: str = "a" * 40) -> tuple[dict, dict]:
    run = {
        "id": 123,
        "status": "completed",
        "conclusion": "success",
        "head_sha": revision,
        "path": ".github/workflows/platform-required-acceptance.yml",
        "repository": {"id": 456, "full_name": "docxology/template"},
        "head_repository": {"id": 456, "full_name": "docxology/template"},
    }
    artifact = {
        "id": 789,
        "name": ARTIFACT_NAME,
        "expired": False,
        "size_in_bytes": 1024,
        "digest": "sha256:" + "b" * 64,
        "workflow_run": {"id": 123, "head_sha": revision, "repository_id": 456, "head_repository_id": 456},
    }
    return run, artifact


@pytest.mark.parametrize("value", ["", "0", "-1", "+1", "01", "1/zip", "1\n", "true", str(2**63)])
def test_noncanonical_ids_refuse_endpoint_construction(value: str) -> None:
    with pytest.raises(ValueError, match="positive integers"):
        positive_id(value)


def test_current_root_requires_explicit_handoff(tmp_path: Path) -> None:
    _root(tmp_path)
    with pytest.raises(MissingAcceptanceHandoff):
        validate_handoff_inputs(tmp_path, "", "", "")
    assert main(["inputs", "--repo-root", str(tmp_path)]) == 75
    assert validate_handoff_inputs(tmp_path, "123", "789", "a" * 64)


@pytest.mark.parametrize("version", ["0.1.0", "3.8.0", "6.0.0"])
def test_unsupported_root_contract_cannot_waive_handoff(tmp_path: Path, version: str) -> None:
    _root(tmp_path, version=version)
    for values in (("", "", ""), ("123", "789", "a" * 64)):
        with pytest.raises(ValueError, match="current platform 4"):
            validate_handoff_inputs(tmp_path, *values)


def test_platform_five_root_accepts_the_explicit_handoff(tmp_path: Path) -> None:
    """5.x is the current platform contract; 4.x remains admitted for its prior receipts."""
    _root(tmp_path, version="5.0.0")
    with pytest.raises(MissingAcceptanceHandoff):
        validate_handoff_inputs(tmp_path, "", "", "")
    for run_id, artifact_id, receipt_sha256, composed_receipt in (
        ("", "", "", "   "),
        ("1234", "", "", ""),
        ("1234", "5678", "", ""),
    ):
        with pytest.raises((MissingAcceptanceHandoff, ValueError)):
            validate_handoff_inputs(tmp_path, run_id, artifact_id, receipt_sha256, composed_receipt=composed_receipt)
    assert validate_handoff_inputs(tmp_path, "123", "789", "a" * 64)


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "in_progress"),
        ("conclusion", "failure"),
        ("head_sha", "b" * 40),
        ("id", True),
        ("repository", {"id": 456, "full_name": "foreign/repository"}),
        ("head_repository", {"id": 987, "full_name": "fork/template"}),
    ],
)
def test_wrong_or_unsuccessful_run_refuses(field: str, value: object) -> None:
    run, artifact = _hosted()
    run[field] = value
    with pytest.raises(ValueError, match="successful tagged-revision"):
        validate_hosted_handoff(
            run, artifact, repository="docxology/template", revision="a" * 40, run_id="123", artifact_id="789"
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", 788),
        ("expired", True),
        ("expired", 0),
        ("name", "coverage-only"),
        ("size_in_bytes", True),
        ("size_in_bytes", 0),
        ("size_in_bytes", 64 * 1024 * 1024 + 1),
        ("workflow_run", {"id": 123, "head_sha": "b" * 40, "repository_id": 456, "head_repository_id": 456}),
        ("workflow_run", {"id": 124, "head_sha": "a" * 40, "repository_id": 456, "head_repository_id": 456}),
    ],
)
def test_wrong_or_expired_artifact_refuses(field: str, value: object) -> None:
    run, artifact = _hosted()
    artifact[field] = value
    with pytest.raises(ValueError, match="successful tagged-revision"):
        validate_hosted_handoff(
            run, artifact, repository="docxology/template", revision="a" * 40, run_id="123", artifact_id="789"
        )


def test_exact_hosted_run_and_artifact_admit() -> None:
    run, artifact = _hosted()
    validate_hosted_handoff(
        run, artifact, repository="docxology/template", revision="a" * 40, run_id="123", artifact_id="789"
    )


@pytest.mark.parametrize(
    "name",
    [
        "../outside",
        "pyproject.toml",
        "/tmp/outside",
        "output/readiness/../private",
        "output/readiness/.env",
        "output/readiness/run/../receipt.json",
    ],
)
def test_unsafe_archive_members_refuse_before_any_write(tmp_path: Path, name: str) -> None:
    root = tmp_path / "candidate"
    root.mkdir()
    sentinel = root / "pyproject.toml"
    sentinel.write_bytes(b"preserved public source")
    archive = tmp_path / "acceptance.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(RECEIPT_PATH, b"{}")
        bundle.writestr(name, b"wrong")
    with pytest.raises(ValueError):
        admit_acceptance_archive(root, archive, artifact_metadata=_archive_metadata(archive))
    assert sentinel.read_bytes() == b"preserved public source"
    assert not (root / "output").exists()


def test_linked_archive_members_and_existing_evidence_refuse(tmp_path: Path) -> None:
    root = tmp_path / "candidate"
    root.mkdir()
    archive = tmp_path / "acceptance.zip"
    member = zipfile.ZipInfo("output/readiness/run/link")
    member.create_system = 3
    member.external_attr = 0o120777 << 16
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(RECEIPT_PATH, b"{}")
        bundle.writestr(member, b"/outside")
    with pytest.raises(ValueError, match="unsafe"):
        admit_acceptance_archive(root, archive, artifact_metadata=_archive_metadata(archive))
    assert not (root / "output").exists()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(RECEIPT_PATH, b"new")
    receipt = root / RECEIPT_PATH
    receipt.parent.mkdir(parents=True)
    receipt.write_bytes(b"original observation")
    with pytest.raises(ValueError, match="cannot replace"):
        admit_acceptance_archive(root, archive, artifact_metadata=_archive_metadata(archive))
    assert receipt.read_bytes() == b"original observation"


def test_admitted_archive_preserves_exact_public_evidence_bytes(tmp_path: Path) -> None:
    root = tmp_path / "candidate"
    root.mkdir()
    archive = tmp_path / "acceptance.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(RECEIPT_PATH, b'{"source_commit":"public"}')
        bundle.writestr("output/readiness/run/raw.bin", b"\x00\xff\x80")
    admit_acceptance_archive(root, archive, artifact_metadata=_archive_metadata(archive))
    assert (root / "output/readiness/run/raw.bin").read_bytes() == b"\x00\xff\x80"


def _archive_metadata(path: Path) -> dict[str, object]:
    content = path.read_bytes()
    return {"digest": "sha256:" + hashlib.sha256(content).hexdigest(), "size_in_bytes": len(content)}


def test_foreign_workflow_and_missing_archive_digest_refuse() -> None:
    run, artifact = _hosted()
    for field, value in (("path", ".github/workflows/foreign.yml"), ("path", None)):
        with pytest.raises(ValueError, match="successful tagged-revision"):
            validate_hosted_handoff(
                {**run, field: value},
                artifact,
                repository="docxology/template",
                revision="a" * 40,
                run_id="123",
                artifact_id="789",
            )
    with pytest.raises(ValueError, match="successful tagged-revision"):
        validate_hosted_handoff(
            run,
            {**artifact, "digest": None},
            repository="docxology/template",
            revision="a" * 40,
            run_id="123",
            artifact_id="789",
        )


@pytest.mark.parametrize("field,value", [("digest", "sha256:" + "0" * 64), ("size_in_bytes", True)])
def test_api_archive_digest_and_size_refuse_before_extraction(tmp_path: Path, field: str, value: object) -> None:
    root = tmp_path / "candidate"
    root.mkdir()
    archive = tmp_path / "acceptance.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(RECEIPT_PATH, b"{}")
    metadata = _archive_metadata(archive)
    metadata[field] = value
    with pytest.raises(ValueError, match="digest/size differs"):
        admit_acceptance_archive(root, archive, artifact_metadata=metadata)
    assert not (root / "output").exists()


def test_duplicate_hosted_json_fields_refuse(tmp_path: Path) -> None:
    from infrastructure.publishing.release_acceptance import _metadata

    metadata = tmp_path / "metadata.json"
    metadata.write_bytes(b'{"repository":{"id":1,"id":2}}')
    with pytest.raises(ValueError, match="repeats JSON field"):
        _metadata(metadata)


def _receipt(root: Path, revision: str) -> str:
    path = root / RECEIPT_PATH
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "platform_version": "4.0.1",
                "source_commit": revision,
                "source_fingerprint": source_fingerprint(root),
                "roster": list(PUBLIC_PROJECT_NAMES),
                "gates": {},
            }
        )
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_wrong_receipt_hash_revision_and_actual_checkout_refuse(tmp_path: Path) -> None:
    revision = _root(tmp_path)
    digest = _receipt(tmp_path, revision)
    with pytest.raises(ValueError, match="hash or exact source revision"):
        validate_candidate_handoff(tmp_path, revision=revision, receipt_sha256="0" * 64)
    path = tmp_path / RECEIPT_PATH
    payload = json.loads(path.read_text())
    payload["source_commit"] = "b" * 40
    path.write_text(json.dumps(payload))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="hash or exact source revision"):
        validate_candidate_handoff(tmp_path, revision=revision, receipt_sha256=digest)
    with pytest.raises(ValueError, match="checkout does not match"):
        validate_candidate_handoff(tmp_path, revision="b" * 40, receipt_sha256=digest)


def test_hash_bound_incomplete_candidate_cannot_authorize_release(tmp_path: Path) -> None:
    revision = _root(tmp_path)
    digest = _receipt(tmp_path, revision)
    assert validate_candidate_handoff(tmp_path, revision=revision, receipt_sha256=digest) == "unknown"
    assert main(["candidate", "--repo-root", str(tmp_path), "--revision", revision, "--receipt-sha256", digest]) == 2


def test_candidate_requires_all_external_hosted_context_fields(tmp_path: Path) -> None:
    revision = _root(tmp_path)
    digest = _receipt(tmp_path, revision)
    with pytest.raises(ValueError, match="every external handoff"):
        validate_candidate_handoff(tmp_path, revision=revision, receipt_sha256=digest, repository="docxology/template")


def test_candidate_revalidates_hosted_api_before_admitting_portable_origin(tmp_path: Path) -> None:
    revision = _root(tmp_path)
    digest = _receipt(tmp_path, revision)
    run, artifact = _hosted(revision)
    run["head_sha"] = "b" * 40
    run_path = tmp_path / "actual-run.json"
    artifact_path = tmp_path / "actual-artifact.json"
    run_path.write_text(json.dumps(run))
    artifact_path.write_text(json.dumps(artifact))
    with pytest.raises(ValueError, match="successful tagged-revision"):
        validate_candidate_handoff(
            tmp_path,
            revision=revision,
            receipt_sha256=digest,
            repository="docxology/template",
            run_id="123",
            artifact_id="789",
            run_metadata=run_path,
            artifact_metadata=artifact_path,
        )
    run["head_sha"] = revision
    run_path.write_text(json.dumps(run))
    with pytest.raises(ValueError, match="hash-bound origin manifest"):
        validate_candidate_handoff(
            tmp_path,
            revision=revision,
            receipt_sha256=digest,
            repository="docxology/template",
            run_id="123",
            artifact_id="789",
            run_metadata=run_path,
            artifact_metadata=artifact_path,
        )


def test_sdk_acceptance_requires_current_main_attempt() -> None:
    run, artifact = _hosted()
    run.update(event="workflow_dispatch", head_branch="main", run_attempt=2)
    artifact.update(name="sdk-release-acceptance-123-2", size_in_bytes=412000000)
    selection = dict(repository="docxology/template", revision="a" * 40, run_id="123", artifact_id="789")
    validate_hosted_handoff(run, artifact, **selection, sdk=True)
    with pytest.raises(ValueError):
        validate_hosted_handoff(run, artifact, **selection)
    for change in (
        dict(event="push"),
        dict(head_branch="topic"),
        dict(run_attempt=1),
        dict(run_attempt=True),
        dict(head_repository={"id": 654, "full_name": "fork/template"}),
        dict(conclusion="failure"),
    ):
        with pytest.raises(ValueError):
            validate_hosted_handoff({**run, **change}, artifact, **selection, sdk=True)
    for change in (dict(name=ARTIFACT_NAME), dict(expired=True), dict(size_in_bytes=1024**3 + 1), dict(id=456)):
        with pytest.raises(ValueError):
            validate_hosted_handoff(run, {**artifact, **change}, **selection, sdk=True)


def test_sdk_ci_gate_requires_exact_main_push() -> None:
    from infrastructure.publishing.sdk_release import verify_ci

    run, _ = _hosted()
    run.update(event="push", head_branch="main", path=".github/workflows/ci.yml", run_attempt=2)
    job = dict(
        name="CI Gate", id=789, run_id=123, run_attempt=2, head_sha="a" * 40, status="completed", conclusion="success"
    )

    def check(selected, *jobs):
        return verify_ci(
            selected,
            dict(jobs=list(jobs), total_count=len(jobs)),
            repository="docxology/template",
            revision="a" * 40,
            run_id=123,
        )

    assert check(run, job) == {"run": 123, "attempt": 2, "job": 789}
    for field, value in (
        ("event", "workflow_dispatch"),
        ("head_branch", "topic"),
        ("path", "other.yml"),
        ("head_sha", "b" * 40),
        ("id", 111),
    ):
        with pytest.raises(ValueError):
            check({**run, field: value}, job)
    for jobs in (
        [],
        [job, job],
        [{**job, "run_attempt": 1}],
        [{**job, "conclusion": "skipped"}],
        [{**job, "head_sha": "b" * 40}],
    ):
        with pytest.raises(ValueError):
            check(run, *jobs)


def test_sdk_archive_requires_exact_confined_inventory(tmp_path: Path) -> None:
    from infrastructure.publishing.sdk_release import RECEIPT, restore_sdk

    path = tmp_path / "archive.zip"
    root = tmp_path / "source"
    root.mkdir()

    def pack(member, size=3):
        raw = json.dumps({"files": {member: size}}).encode()
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(member, b"sdk")
            archive.writestr(RECEIPT, raw)
        meta = {
            "digest": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
            "size_in_bytes": path.stat().st_size,
        }
        return meta, hashlib.sha256(raw).hexdigest()

    member = "installed/receipt.json"
    for name in ("../../escape", "/absolute", "hidden//name", "x/../y", ".env", "installed/./receipt.json"):
        with pytest.raises(ValueError):
            restore_sdk(root, path, *pack(name))
    with pytest.raises(ValueError):
        restore_sdk(root, path, *pack(member, 4))
    meta, digest = pack(member)
    with pytest.raises(ValueError, match="receipt digest"):
        restore_sdk(root, path, meta, "b" * 64)
    with pytest.raises(ValueError, match="differs from GitHub"):
        restore_sdk(root, path, {**meta, "digest": "sha256:" + "b" * 64}, digest)
    assert not list(root.iterdir())
    restore_sdk(root, path, meta, digest)
    assert (root / "output/readiness" / member).read_bytes() == b"sdk"
    with pytest.raises(ValueError, match="overwrite"):
        restore_sdk(root, path, meta, digest)


def test_sdk_qualification_keeps_full_and_scoped_evidence_separate() -> None:
    import yaml

    workflows = Path(__file__).resolve().parents[3] / ".github/workflows"
    config = yaml.safe_load((workflows / "platform-required-acceptance.yml").read_text())
    profile = config.get("on", config.get(True))["workflow_dispatch"]["inputs"]["profile"]
    assert profile["default"] == "full" and profile["options"] == ["full", "sdk-v1"]
    jobs = config["jobs"]
    for name in (
        "root-original",
        "auxiliary-plan",
        "auxiliary-original",
        "native-plan",
        "native-original",
        "native-original-cell",
        "complete",
    ):
        assert "inputs.profile == 'full'" in jobs[name]["if"]
    common = jobs["common-original"]
    assert common["needs"] == "native-linux-documents" and common["if"] == "inputs.diagnostic == ''"
    for name in ("auxiliary-plan", "auxiliary-original", "complete"):
        assert "inputs.diagnostic == ''" in jobs[name]["if"]
    assert jobs["root-readback"]["needs"] == "root-original"
    assert "inputs.diagnostic == 'root'" in jobs["root-readback"]["if"]
    assert "inputs.diagnostic == 'root-regressions'" in jobs["root-original"]["if"]
    assert "inputs.profile == 'sdk-v1'" in jobs["native-linux-documents"]["if"]
    commands = "\n".join(
        s.get("run", "")
        for s in common["steps"]
        if s.get("if") == "inputs.profile == 'sdk-v1'" and not s.get("continue-on-error")
    )
    steps = yaml.safe_load((workflows / "release.yml").read_text())["jobs"]["release"]["steps"]
    tagged = "\n".join(s.get("run", "") for s in steps if not s.get("if") and not s.get("continue-on-error"))
    assert "sdk_release seal" in commands
    for required in (
        "check_exemplar_configs.py",
        "check_publication_outputs.py --all-public --strict",
        "publication-audit --all-public --strict --rendered",
    ):
        assert required in commands and required in tagged
    ids = [s.get("id") for s in steps]
    verify = steps[ids.index("candidate_reader")]
    assert "sdk_release verify" in verify["run"] and not (verify.get("if") or verify.get("continue-on-error"))
    assert ids.index("candidate_reader") < ids.index("distributions") < ids.index("create_release")


def test_sdk_reader_requires_original_exit_and_complete_runtime_product(tmp_path: Path) -> None:
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
    from infrastructure.reporting.sdk_release_reader import MINORS, PROJECTS, _matrix

    root = tmp_path / "output/readiness"
    directory = root / "common-cli-originals"
    directory.mkdir(parents=True)
    (root / "projects").mkdir()
    rows = [{"project": p, "python_version": m, "status": "pass"} for p in PROJECTS for m in MINORS]
    size = len(rows)
    matrix = dict(
        source_current=True,
        matrix_complete=True,
        run_id="a" * 32,
        counts=dict(unknown=0, fail=0, blocked=0, **{"pass": size}),
        expected_cells=size,
        observed_cells=size,
        selected_cells=size,
        results=rows,
    )

    def read(exit_code):
        reader = SnapshotReader(tmp_path)
        report = {"matrix": matrix}
        path = root / "projects/receipt.json"
        path.write_text(json.dumps(report))
        source = reader.read("output/readiness/projects/receipt.json")
        output = dict(matrix=matrix, exit_code=0, receipt=dict(path=source.relative, sha256=source.sha256))
        (directory / "runtime.stdout").write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
        (directory / "runtime.stderr").write_bytes(b"")
        (directory / "runtime.exit-code").write_text(f"{exit_code}\n")
        return _matrix(reader, source, report, installed=False)

    assert len(read(0)) == size
    with pytest.raises(ValueError, match="original exit"):
        read(1)
    rows[-1] = rows[0]
    with pytest.raises(ValueError, match="duplicate"):
        read(0)
