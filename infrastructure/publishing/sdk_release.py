"""Authenticate one SDK release without issuing a scientific qualification."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

from infrastructure.core.files.archive_members import bounded_members
from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.publishing.release_acceptance import (
    positive_id,
    validate_handoff_inputs,
    validate_hosted_handoff,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes
from infrastructure.reporting.sdk_release_reader import validate_sdk_evidence

BASE = "output/readiness"
RECEIPT = "sdk-release/receipt.json"
_MAX_RECEIPT = 2 * 1024 * 1024


def _api(endpoint: str) -> dict[str, Any]:
    repo = os.environ["GITHUB_REPOSITORY"]
    raw = subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", f"repos/{repo}/actions/{endpoint}"], timeout=60
    )
    return json_object_from_bytes(raw)


def verify_ci(
    run: dict[str, Any], jobs: dict[str, Any], *, repository: str, revision: str, run_id: int
) -> dict[str, int]:
    """Bind one successful gate to the selected main push and latest attempt."""
    attempt = run["run_attempt"]
    identity = run["repository"]
    head = run["head_repository"]
    gates = [job for job in jobs["jobs"] if job["name"] == "CI Gate"]
    if (
        run["id"] != run_id
        or type(run["id"]) is not int
        or type(attempt) is not int
        or attempt < 1
        or run["path"] != ".github/workflows/ci.yml"
        or run["event"] != "push"
        or run["head_branch"] != "main"
        or run["head_sha"] != revision
        or identity["full_name"] != repository
        or head["full_name"] != repository
        or type(identity["id"]) is not int
        or identity["id"] <= 0
        or head["id"] != identity["id"]
        or run["status"] != "completed"
        or run["conclusion"] != "success"
        or jobs["total_count"] != len(jobs["jobs"])
        or len(gates) != 1
        or gates[0]["status"] != "completed"
        or gates[0]["conclusion"] != "success"
        or gates[0]["run_id"] != run_id
        or gates[0]["run_attempt"] != attempt
        or gates[0]["head_sha"] != revision
        or type(gates[0]["id"]) is not int
        or gates[0]["id"] < 1
    ):
        raise ValueError("SDK publication needs the successful CI Gate for this exact main push")
    return {"run": run_id, "attempt": attempt, "job": gates[0]["id"]}


def _ci(repository: str, revision: str, run_id: int) -> dict[str, int]:
    run = _api(f"runs/{run_id}")
    endpoint = f"runs/{run_id}/jobs?filter=latest&per_page=100"
    jobs = _api(endpoint)
    count = jobs["total_count"]
    if type(count) is not int or not 1 <= count <= 2000:
        raise ValueError("unexpected CI roster size")
    for page in range(2, (count + 99) // 100 + 1):
        extra = _api(f"{endpoint}&page={page}")
        if extra["total_count"] != count:
            raise ValueError("CI roster changed during retrieval")
        jobs["jobs"].extend(extra["jobs"])
    return verify_ci(run, jobs, repository=repository, revision=revision, run_id=run_id)


def _publication(root: Path) -> dict[str, str]:
    """Only the complete, strict roster may accompany the SDK evidence."""
    reader = SnapshotReader(root)
    prefix = f"{BASE}/sdk-release/publication"
    hashes = {}
    for project in PUBLIC_PROJECT_NAMES:
        snapshot = reader.read(f"{prefix}/{Path(project).name}.json")
        receipt = snapshot.json_object()
        if (
            receipt["schema_version"] != "template-publication-gate/v2"
            or receipt["project"] != project
            or receipt["mode"] != "strict"
            or receipt["status"] != "pass"
            or receipt["audit_status"] != "pass"
            or type(receipt["original_exit"]) is not int
            or receipt["original_exit"] != 0
            or receipt["blocking_codes"]
            or receipt["review_required_codes"]
            or receipt["selection"]["roster_size"] != len(PUBLIC_PROJECT_NAMES)
        ):
            raise ValueError(f"SDK publication audit failed for {project}")
        hashes[project] = snapshot.sha256
    rendered = reader.read(f"{prefix}/rendered.json")
    if not rendered.content.strip() or not reader.unchanged():
        raise ValueError("missing or changed rendered audit")
    hashes["rendered"] = rendered.sha256
    return hashes


def _receipt(root: Path, repository: str, revision: str, run_id: int, attempt: int, ci: dict[str, int]) -> bytes:
    evidence = validate_sdk_evidence(root, revision=revision, repository=repository, run_id=run_id)
    # Match upload-artifact's non-hidden, regular file inventory. Bind expansion
    # limits to the producer's authenticated receipt before any archive writes.
    base = root / BASE
    sizes = {}
    for path in base.rglob("*"):
        relative = path.relative_to(base)
        if relative.as_posix() == RECEIPT or any(part.startswith(".") for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError("unexpected symbolic link in SDK evidence")
        if path.is_file():
            sizes[relative.as_posix()] = path.stat().st_size
    value = {
        "schema": "template-sdk-release-v1",
        "attempt": attempt,
        "ci": ci,
        "evidence": evidence,
        "publication": _publication(root),
        "files": sizes,
    }
    raw = (json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    _limits(raw, sizes)
    return raw


def _limits(raw: bytes, sizes: dict[str, int]) -> None:
    if (
        len(raw) > _MAX_RECEIPT
        or RECEIPT in sizes
        or not 0 < len(sizes) <= 20000
        or any(type(n) is not int or not 0 <= n <= 64 * 1024**2 for n in sizes.values())
        or sum(sizes.values()) > 4 * 1024**3
    ):
        raise ValueError("invalid SDK receipt or evidence bounds")


def restore_sdk(root: Path, path: Path, artifact: dict[str, Any], receipt_sha256: str) -> bytes:
    """Verify transport digest, caller-selected receipt and exact safe member set."""
    reader = SnapshotReader(root)
    with path.open("rb") as stream:
        if (
            os.fstat(stream.fileno()).st_size != artifact["size_in_bytes"]
            or "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() != artifact["digest"]
        ):
            raise ValueError("SDK archive differs from GitHub")
        with zipfile.ZipFile(stream) as archive:
            if archive.getinfo(RECEIPT).file_size > _MAX_RECEIPT:
                raise ValueError("oversized SDK receipt")
            raw = archive.read(RECEIPT)
            if hashlib.sha256(raw).hexdigest() != receipt_sha256:
                raise ValueError("SDK receipt digest mismatch")
            sizes = json_object_from_bytes(raw)["files"]
            _limits(raw, sizes)
            names = bounded_members(archive, exact_sizes={**sizes, RECEIPT: len(raw)})
            targets = {}
            for name in names:
                if name != Path(name).as_posix() or any(part.startswith(".") for part in Path(name).parts):
                    raise ValueError("noncanonical SDK archive path")
                dest = reader.public_path(f"{BASE}/{name}")
                if dest.exists():
                    raise ValueError("refusing to overwrite SDK evidence")
                targets[name] = dest
            for name, dest in targets.items():
                atomic_write_bytes_confined(root, dest, archive.read(name))
    return raw


def main() -> int:
    """Use trusted Actions identities and only fixed same-repository read endpoints."""
    env = os.environ
    root = Path.cwd()
    repo, revision = env["GITHUB_REPOSITORY"], env["GITHUB_SHA"]
    if env["GITHUB_REF"] == "refs/heads/main" and sys.argv[1:] in (["preflight"], ["seal"]):
        run_id, attempt = positive_id(env["GITHUB_RUN_ID"]), positive_id(env["GITHUB_RUN_ATTEMPT"])
        ci = _ci(repo, revision, positive_id(env["CI_RUN_ID"]))
        os.environ.pop("GH_TOKEN", None)
        if sys.argv[1:] == ["preflight"]:
            print("Verified main CI", ci)
            return 0
        raw = _receipt(root, repo, revision, run_id, attempt, ci)
        target = root / BASE / RECEIPT
        if target.exists():
            raise ValueError("SDK receipt already exists")
        atomic_write_bytes_confined(root, target, raw)
        print("SDK receipt SHA256", hashlib.sha256(raw).hexdigest(), flush=True)
    elif env["GITHUB_REF"] == "refs/tags/" + env.get("TAG", "") and sys.argv[1:] == ["verify"]:
        run, artifact, digest = (
            env["ACCEPTANCE_RUN_ID"],
            env["ACCEPTANCE_ARTIFACT_ID"],
            env["ACCEPTANCE_RECEIPT_SHA256"],
        )
        validate_handoff_inputs(root, run, artifact, digest)
        observed = _api(f"runs/{run}")
        metadata = _api(f"artifacts/{artifact}")
        validate_hosted_handoff(
            observed, metadata, repository=repo, revision=revision, run_id=run, artifact_id=artifact, sdk=True
        )
        path = Path(env["RUNNER_TEMP"]) / "sdk-acceptance.zip"
        with path.open("xb") as output:
            subprocess.run(
                ["gh", "api", "--hostname", "github.com", f"repos/{repo}/actions/artifacts/{artifact}/zip"],
                timeout=900,
                stdout=output,
                check=True,
            )
        raw = restore_sdk(root, path, metadata, digest)
        ci = _ci(repo, revision, positive_id(str(json_object_from_bytes(raw)["ci"]["run"])))
        os.environ.pop("GH_TOKEN", None)
        if raw != _receipt(root, repo, revision, int(run), observed["run_attempt"], ci):
            raise ValueError("independent SDK evidence differs from the producer receipt")
        print("Verified SDK acceptance", digest)
    else:
        raise ValueError("select main to seal SDK acceptance or the exact release tag to verify it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
