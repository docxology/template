"""Read one native cohort clock from authenticated original readiness artifacts."""

import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile


HOSTS = {
    "linux": ("Linux", "ubuntu-24.04", 200 * 60),
    "darwin": ("Darwin", "macos-latest", 180 * 60),
}
NATIVE_SECONDS = 7200
EXPORT_RESERVE_SECONDS = 5 * 60


def timestamp(value):
    return int(datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


def read_jobs(repository, run_id, attempt):
    route = f"repos/{repository}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"
    try:
        result = subprocess.run(["gh", "api", route], capture_output=True, timeout=12)
    except subprocess.TimeoutExpired:
        return None
    if result.returncode:
        if any(status in result.stderr for status in (b"HTTP 401", b"HTTP 403", b"HTTP 404")):
            raise RuntimeError("Cohort discovery requires authenticated Actions Jobs read access")
        return None
    try:
        listing = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        return None
    if not isinstance(listing, dict) or not isinstance(listing.get("jobs"), list):
        return None
    if type(listing.get("total_count")) is not int or len(listing["jobs"]) != listing["total_count"]:
        return None
    return listing["jobs"]


def job_name(host, minor, index):
    name = f"{host} Root assignment {index} ({minor})"
    if host == "Darwin":
        return f"Darwin {minor} Root cohort / {name}"
    return name


def bind():
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    source = os.environ["GITHUB_SHA"]
    minor = os.environ["EXPECTED_MINOR"]
    index = int(os.environ["ORIGINAL_ASSIGNMENT"])
    host, label, _ = HOSTS[os.environ["EXPECTED_HOST"]]
    if repository != "docxology/template" or attempt != 1 or minor not in {"3.14", "3.15"} or not 0 <= index < 5:
        raise ValueError("Unexpected original job request")
    expected = job_name(host, minor, index)
    deadline = time.monotonic() + 135
    while time.monotonic() < deadline:
        jobs = read_jobs(repository, run_id, attempt)
        matches = [job for job in (jobs or []) if job["name"] == expected]
        if len(matches) > 1:
            raise ValueError("Duplicate original hosted job")
        if matches:
            job = matches[0]
            if (job["run_id"], job["run_attempt"], job["head_sha"], job["labels"]) != (run_id, attempt, source, [label]):
                raise ValueError("Foreign original hosted job")
            if job["status"] == "in_progress" and job.get("runner_id") and job.get("started_at"):
                if type(job["id"]) is not int or job["id"] < 1:
                    raise ValueError("Original hosted job has no valid job ID")
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                    output.write(f"job-id={job['id']}\n")
                return
        time.sleep(5)
    raise TimeoutError("The exact original hosted job was not available within the bounded discovery window")


def api_bytes(route, limit=128 * 1024, *, retry_not_found=False):
    try:
        result = subprocess.run(["gh", "api", route], capture_output=True, timeout=12)
    except subprocess.TimeoutExpired:
        return None
    if result.returncode:
        terminal = (b"HTTP 401", b"HTTP 403") if retry_not_found else (b"HTTP 401", b"HTTP 403", b"HTTP 404")
        if any(status in result.stderr for status in terminal):
            raise RuntimeError("Prepared readiness requires authenticated Actions artifact read access")
        return None
    if len(result.stdout) > limit:
        raise ValueError("Prepared readiness response exceeded its byte limit")
    return result.stdout


def artifact_name(host, minor, run_id, attempt, index):
    return f"root-prepared-{host}-{minor}-{run_id}-{attempt}-{index}"


def payload(repository, run_id, attempt, source, host, minor, index, job):
    return {
        "schema": "template-root-native-prepared-v1",
        "repository": repository, "repository_id": 1040231275,
        "run_id": run_id, "attempt": attempt, "source_commit": source,
        "platform": host, "python_version": minor, "assignment": index,
        "job_id": job["id"], "runner_id": job["runner_id"],
    }


def publish():
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    source = os.environ["GITHUB_SHA"]
    host = os.environ["EXPECTED_HOST"]
    minor = os.environ["EXPECTED_MINOR"]
    index = int(os.environ["ORIGINAL_ASSIGNMENT"])
    job_id = int(os.environ["ORIGINAL_JOB"])
    os_name, label, _ = HOSTS[host]
    if repository != "docxology/template" or attempt != 1 or minor not in {"3.14", "3.15"} or not 0 <= index < 5:
        raise ValueError("Unexpected prepared readiness writer")
    deadline = time.monotonic() + 135
    while time.monotonic() < deadline:
        jobs = read_jobs(repository, run_id, attempt)
        matches = [job for job in (jobs or []) if job.get("id") == job_id]
        if len(matches) > 1:
            raise ValueError("Duplicate prepared readiness writer")
        if matches:
            job = matches[0]
            if (job["name"], job["run_id"], job["run_attempt"], job["head_sha"], job["labels"]) != (
                job_name(os_name, minor, index), run_id, attempt, source, [label]
            ):
                raise ValueError("Foreign prepared readiness writer")
            if type(job.get("runner_id")) is int and job["runner_id"] > 0 and job.get("status") == "in_progress":
                record = payload(repository, run_id, attempt, source, host, minor, index, job)
                with open(os.environ["READY_FILE"], "x", encoding="utf-8") as output:
                    json.dump(record, output, sort_keys=True, separators=(",", ":"))
                    output.write("\n")
                return
        time.sleep(5)
    raise TimeoutError("Original hosted readiness writer unavailable")


def archive_record(raw, artifact, expected):
    if len(raw) != artifact["size_in_bytes"] or "sha256:" + hashlib.sha256(raw).hexdigest() != artifact["digest"]:
        raise ValueError("Original prepared artifact length or digest differed from official listing")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].filename != "ready.json" or not 0 < members[0].file_size <= 4096:
                raise ValueError("Original prepared artifact inventory is invalid")
            actual = archive.read(members[0])
            canonical = (json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n").encode()
            if actual != canonical:
                raise ValueError("Original prepared artifact body is not this exact job and runner")
    except zipfile.BadZipFile as error:
        raise ValueError("Malformed prepared readiness archive") from error


def observe():
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    attempt = int(os.environ["GITHUB_RUN_ATTEMPT"])
    source = os.environ["GITHUB_SHA"]
    minor = os.environ["EXPECTED_MINOR"]
    platform = os.environ["EXPECTED_HOST"]
    host, label, outer_seconds = HOSTS[platform]
    own_job = int(os.environ["ORIGINAL_JOB"])
    if repository != "docxology/template" or attempt != 1 or minor not in {"3.14", "3.15"}:
        raise ValueError("Unexpected original cohort request")
    names = {job_name(host, minor, index): index for index in range(5)}
    artifacts = {artifact_name(platform, minor, run_id, attempt, index): index for index in range(5)}
    cached = {}
    deadline = time.monotonic() + outer_seconds - NATIVE_SECONDS - EXPORT_RESERVE_SECONDS
    while time.monotonic() < deadline:
        listing = read_jobs(repository, run_id, attempt)
        jobs = {}
        seen_jobs = set()
        for job in listing or []:
            name = job.get("name")
            if name not in names:
                continue
            index = names[name]
            if index in seen_jobs:
                raise ValueError("Duplicate cohort assignments")
            seen_jobs.add(index)
            if (job["run_id"], job["run_attempt"], job["head_sha"], job["labels"]) != (run_id, attempt, source, [label]):
                raise ValueError("Foreign cohort assignment")
            if (type(job.get("runner_id")) is int and job["runner_id"] > 0 and
                    type(job.get("id")) is int and job["id"] > 0 and job.get("started_at")):
                jobs[index] = job
        if len(jobs) != 5:
            time.sleep(5)
            continue
        if (own_job not in {job["id"] for job in jobs.values()} or
                len({job["id"] for job in jobs.values()}) != 5 or
                len({job["runner_id"] for job in jobs.values()}) != 5):
            raise ValueError("Require every original assignment on its distinct physical runner")
        response = api_bytes(f"repos/{repository}/actions/runs/{run_id}/artifacts?per_page=100")
        try:
            body = json.loads(response) if response is not None else None
        except (UnicodeError, ValueError):
            body = None
        if (not isinstance(body, dict) or not isinstance(body.get("artifacts"), list)
                or body.get("total_count") != len(body["artifacts"])):
            time.sleep(5)
            continue
        ready = {}
        seen_artifacts = set()
        for artifact in body["artifacts"]:
            if artifact.get("name") not in artifacts:
                continue
            index = artifacts[artifact["name"]]
            if index in seen_artifacts:
                raise ValueError("Duplicate prepared readiness artifacts")
            seen_artifacts.add(index)
            run = artifact.get("workflow_run")
            if not isinstance(run, dict):
                continue
            route_identity = tuple(run.get(key) for key in ("id", "repository_id", "head_repository_id", "head_sha"))
            expected_identity = (run_id, 1040231275, 1040231275, source)
            if any(actual is not None and actual != expected
                   for actual, expected in zip(route_identity, expected_identity, strict=True)):
                raise ValueError("Foreign prepared readiness artifact")
            if None in route_identity or any(artifact.get(key) is None
                   for key in ("id", "expired", "size_in_bytes", "digest", "created_at")):
                continue
            if (type(artifact.get("id")) is not int or artifact["id"] < 1 or artifact.get("expired") is not False
                    or type(artifact.get("size_in_bytes")) is not int or not 0 < artifact["size_in_bytes"] <= 65536
                    or not isinstance(artifact.get("digest"), str) or re.fullmatch(r"sha256:[0-9a-f]{64}", artifact["digest"]) is None
                    or not artifact.get("created_at")):
                raise ValueError("Invalid official prepared readiness artifact identity")
            job = jobs[index]
            ident = (artifact["id"], artifact["digest"], artifact["size_in_bytes"], artifact["created_at"], job["id"], job["runner_id"])
            if index in cached and cached[index] != ident:
                raise ValueError("Original immutable prepared artifact changed")
            if index not in cached:
                raw = api_bytes(
                    f"repos/{repository}/actions/artifacts/{artifact['id']}/zip", limit=65536, retry_not_found=True,
                )
                if raw is None:
                    continue
                archive_record(raw, artifact, payload(repository, run_id, attempt, source, platform, minor, index, job))
                cached[index] = ident
            created = timestamp(artifact["created_at"])
            if created < timestamp(job["started_at"]):
                raise ValueError("Prepared readiness artifact predates its original job")
            if job.get("status") == "completed" and job.get("completed_at") and created > timestamp(job["completed_at"]):
                raise ValueError("Prepared readiness artifact follows its original job")
            ready[index] = {
                "name": job["name"], "job_id": job["id"], "runner_id": job["runner_id"],
                "job_started_at": job["started_at"], "ready_artifact_created_at": artifact["created_at"],
                "ready_artifact_id": artifact["id"], "ready_artifact_digest": artifact["digest"],
                "ready_artifact_bytes": artifact["size_in_bytes"],
            }
        if len(ready) == 5:
            if time.monotonic() >= deadline:
                break
            if len({item["ready_artifact_id"] for item in ready.values()}) != 5:
                raise ValueError("Prepared readiness artifacts reused original IDs")
            started = max(timestamp(item["ready_artifact_created_at"]) for item in ready.values())
            if started > time.time() + 5:
                raise ValueError("Cohort ready epoch is in the future")
            if any(timestamp(item["job_started_at"]) + outer_seconds < started + NATIVE_SECONDS + EXPORT_RESERVE_SECONDS
                   for item in ready.values()):
                raise ValueError("Full native cohort window and transport reserve cannot fit every original runner")
            proof = {
                "repository": repository, "run_id": run_id, "attempt": attempt, "source_commit": source,
                "platform": platform, "python_version": minor, "started_ns": started * 10**9,
                "ready_evidence": "official-immutable-artifact-creation",
                "jobs": [ready[index] for index in sorted(ready)],
            }
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                output.write(f"proof={json.dumps(proof, separators=(',', ':'))}\n")
            return
        time.sleep(5)
    raise TimeoutError("Five immutable prepared readiness artifacts were not authenticated in time")


if __name__ == "__main__":
    if sys.argv[1:] == ["--bind"]:
        bind()
    elif sys.argv[1:] == ["--publish"]:
        publish()
    elif len(sys.argv) == 1:
        observe()
    else:
        raise SystemExit("Use --bind, --publish, or no arguments for cohort readiness")
