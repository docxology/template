"""Real filesystem/loopback HTTP ordering and exact artifact tests; no mocks."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest
import requests
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from infrastructure.core.exceptions import PublishingError, UploadError
from infrastructure.publishing.config_doi import (
    read_publication_doi,
    read_publication_version_doi,
    update_publication_version_doi,
)
from infrastructure.publishing.github.release import create_github_release
from infrastructure.publishing.models import PublicationMetadata
from infrastructure.publishing.release.release_cli import build_release_parser
from infrastructure.publishing.release.release_workflow import ReleaseRequest, run_release_workflow
from infrastructure.publishing.zenodo.models import DepositionResult
from infrastructure.publishing.zenodo.publish import (
    publish_new_version_to_zenodo,
    publish_reserved_deposition_to_zenodo,
    reserve_zenodo_deposition,
)

CONCEPT = "10.5281/zenodo.11111"
VERSION = "10.5281/zenodo.22222"
COMMIT = "a" * 40


def _project(root: Path) -> tuple[Path, Path]:
    manuscript = root / "projects/test_release/manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "00_abstract.md").write_text("# Abstract\n\nA real filesystem publication fixture.\n")
    config = manuscript / "config.yaml"
    config.write_text(
        'paper:\n  title: "Series Paper"\n  version: "2.0"\n'
        'authors:\n  - name: "Test Author"\n'
        f'publication:\n  doi: "{CONCEPT}"\n  version_doi: "10.5281/zenodo.99999"\n'
        'metadata:\n  license: "CC-BY-4.0"\n'
    )
    pdf = root / "output/test_release/pdf/test_release_combined.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF old version DOI 10.5281/zenodo.99999")
    return config, pdf


@pytest.fixture
def series_http():
    server = HTTPServer()
    server.start()
    base = server.url_for("").rstrip("/")
    state = {
        "events": [],
        "metadata": {},
        "reserved": False,
        "files": {"old-file": "inherited.pdf"},
        "stage_after_creation": False,
        "ignore_delete": False,
        "fail_upload": None,
        "inventory_defect": None,
        "uploads": {},
        "missing_doi": False,
        "wrong_identity": False,
        "wrong_bucket": False,
        "mutate_pdf": None,
    }

    def respond(value):
        return Response(json.dumps(value), content_type="application/json")

    def records(_request):
        state["events"].append("records")
        return respond({"hits": {"hits": [{"id": 11111, "conceptdoi": CONCEPT}]}})

    def lookup(_request):
        state["events"].append("lookup")
        return respond({"hits": {"hits": [{"id": 7}]}})

    def first_release(request):
        state["events"].append("reserve-first")
        state["files"].clear()
        state["metadata"] = request.get_json()["metadata"]
        state["reserved"] = True
        return respond(
            {
                "id": 8,
                "links": {"bucket": base + "/files/new-draft"},
                "metadata": {"prereserve_doi": {"doi": VERSION}},
                "conceptdoi": CONCEPT,
            }
        )

    def new_version(_request):
        state["events"].append("newversion")
        return respond(
            {
                "id": 7,
                "state": "done",
                "submitted": True,
                "links": {
                    "bucket": base + "/files/original-record",
                    "latest_draft": base + "/deposit/depositions/8",
                },
            }
        )

    def get_draft(_request):
        state["events"].append("get-draft")
        files = [{"id": key, "filename": name} for key, name in state["files"].items()]
        if state["stage_after_creation"]:
            state["files"]["user"] = "supplement.csv"
            state["stage_after_creation"] = False
        metadata = dict(state["metadata"])
        if state["reserved"] and not state["missing_doi"]:
            metadata["prereserve_doi"] = {"doi": VERSION}
        return respond(
            {
                "id": 9 if state["wrong_identity"] and state["reserved"] else 8,
                "links": {
                    "bucket": base
                    + ("/files/wrong-draft" if state["wrong_bucket"] and state["reserved"] else "/files/new-draft")
                },
                "state": "unsubmitted",
                "submitted": False,
                "conceptdoi": CONCEPT,
                "metadata": metadata,
                "files": files,
            }
        )

    def delete_file(request):
        state["events"].append("delete-old-file")
        if not state["ignore_delete"]:
            del state["files"][request.path.rsplit("/", 1)[-1]]
        return respond({})

    def metadata(request):
        body = request.get_json()
        state["metadata"] = body["metadata"]
        if state["metadata"].get("prereserve_doi") is True:
            state["events"].append("reserve-metadata")
            state["reserved"] = True
        else:
            state["events"].append("metadata")
        return respond({"id": 8})

    def zenodo_upload(request):
        state["events"].append("zenodo-upload")
        name = request.path.rsplit("/", 1)[-1]
        if name == state["fail_upload"]:
            return Response(status=503)
        state["uploads"]["zenodo"] = request.get_data()
        if state["inventory_defect"] != "missing":
            state["files"][f"upload-{len(state['files'])}"] = name
        if state["inventory_defect"] == "extra":
            state["files"]["extra"] = "unexpected.pdf"
        if state["inventory_defect"] == "duplicate":
            state["files"]["duplicate"] = name
        return respond({"key": name})

    def publish(_request):
        state["events"].append("publish")
        if state["mutate_pdf"] is not None:
            state["mutate_pdf"].write_bytes(b"%PDF changed after the Zenodo publication")
        return respond({"doi": VERSION, "conceptdoi": CONCEPT, "state": "done"})

    def github(request):
        state["events"].append("github-release")
        state["github_payload"] = request.get_json()
        return respond(
            {
                "html_url": "https://github.com/testuser/testrepo/releases/tag/v2.0.0",
                "upload_url": base + "/github/assets{?name,label}",
            }
        )

    def github_upload(request):
        state["events"].append("github-upload")
        state["uploads"]["github"] = request.get_data()
        return respond({"state": "uploaded"})

    server.expect_request("/records", method="GET").respond_with_handler(records)
    server.expect_request("/deposit/depositions", method="GET").respond_with_handler(lookup)
    server.expect_request("/deposit/depositions", method="POST").respond_with_handler(first_release)
    server.expect_request("/deposit/depositions/7/actions/newversion", method="POST").respond_with_handler(new_version)
    server.expect_request("/deposit/depositions/8", method="GET").respond_with_handler(get_draft)
    server.expect_request(re.compile(r"/deposit/depositions/8/files/[\w-]+"), method="DELETE").respond_with_handler(
        delete_file
    )
    server.expect_request("/deposit/depositions/8", method="PUT").respond_with_handler(metadata)
    server.expect_request(re.compile(r"/files/new-draft/.+"), method="PUT").respond_with_handler(zenodo_upload)
    server.expect_request("/deposit/depositions/8/actions/publish", method="POST").respond_with_handler(publish)
    server.expect_request("/repos/testuser/testrepo/releases", method="POST").respond_with_handler(github)
    server.expect_request("/github/assets", method="POST").respond_with_handler(github_upload)
    for provider in ("zenodo", "github"):
        server.expect_request("/downloads/" + provider, method="GET").respond_with_handler(
            lambda _request, name=provider: Response(state["uploads"][name], content_type="application/pdf")
        )
    try:
        yield server, state
    finally:
        server.stop()


def _request(root: Path, server: HTTPServer, **kwargs) -> ReleaseRequest:
    return ReleaseRequest(
        repo_root=root,
        project_name="test_release",
        tag="v2.0.0",
        github_repo="testuser/testrepo",
        new_version=True,
        reserve_doi_first=True,
        zenodo_token="loopback-only",
        github_token="loopback-only",
        github_target_commit=COMMIT,
        zenodo_base_url=server.url_for(""),
        github_api_base_url=server.url_for(""),
        **kwargs,
    )


@pytest.mark.parametrize("split", [False, True], ids=["combined", "split"])
def test_existing_series_final_pdf_matches_both_uploaded_and_retrieved_bytes(tmp_path, series_http, split):
    server, state = series_http
    config, pdf = _project(tmp_path)
    request = _request(tmp_path, server, skip_github=split)
    destination = tmp_path / "standalone"
    final = b"%PDF final version DOI " + VERSION.encode()

    def commit_standalone(config_bytes: bytes) -> str:
        destination.mkdir()
        (destination / "config.yaml").write_bytes(config_bytes)
        (destination / "final.pdf").write_bytes(final)
        subprocess.run(["git", "init", "--quiet"], cwd=destination, check=True)
        subprocess.run(["git", "add", "--", "config.yaml", "final.pdf"], cwd=destination, check=True)
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Publication Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "--quiet",
                "-m",
                "Final DOI-bearing fixture",
            ],
            cwd=destination,
            check=True,
        )
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=destination, capture_output=True, text=True, check=True
        ).stdout.strip()

    if split:
        request.github_target_commit = None
    else:
        accepted_config = tmp_path / "accepted-config.yaml"
        accepted_config.write_bytes(config.read_bytes())
        update_publication_version_doi(accepted_config, VERSION)
        request.github_target_commit = commit_standalone(accepted_config.read_bytes())
    accepted_commit = request.github_target_commit

    def render(_root, _project):
        assert request.github_target_commit == accepted_commit
        assert read_publication_doi(config) == CONCEPT
        assert read_publication_version_doi(config) == VERSION
        state["events"].append("render")
        pdf.write_bytes(final)
        if split:
            request.github_target_commit = commit_standalone(config.read_bytes())
        assert (destination / "config.yaml").read_bytes() == config.read_bytes()
        assert (destination / "final.pdf").read_bytes() == pdf.read_bytes()
        return 0

    result = run_release_workflow(request, render_fn=render)
    receipt = json.loads(result.receipt_path.read_text())
    if split:
        assert result.github_release_url is None and state["uploads"] == {"zenodo": final}
        assert request.github_target_commit is not None and request.github_token is not None
        create_github_release(
            request.tag,
            "Final Series Paper",
            "Publish the already accepted standalone commit.",
            [Path(receipt["pdf_path"])],
            request.github_token,
            request.github_repo,
            base_url=request.github_api_base_url,
            target_commitish=request.github_target_commit,
        )

    assert result.doi == VERSION and result.concept_doi == CONCEPT and result.render_exit_code == 0
    assert (
        state["events"].index("reserve-metadata")
        < state["events"].index("render")
        < state["events"].index("delete-old-file")
        < state["events"].index("zenodo-upload")
        < state["events"].index("publish")
        < state["events"].index("github-upload")
    )
    assert state["events"].index("records") < state["events"].index("lookup")
    assert list(state["files"].values()) == [Path(receipt["pdf_path"]).name]
    assert state["github_payload"]["target_commitish"] == request.github_target_commit
    expected = hashlib.sha256(final).hexdigest()
    assert result.pdf_sha256 == expected
    assert receipt["final_rendered_pdf_sha256"] == receipt["pdf_sha256"] == expected
    assert receipt["github_target_commit"] == request.github_target_commit
    for provider in ("zenodo", "github"):
        response = requests.get(server.url_for("/downloads/" + provider), timeout=5)
        response.raise_for_status()
        assert final == state["uploads"][provider] == response.content
        assert hashlib.sha256(response.content).hexdigest() == expected
    server.check_assertions()


@pytest.mark.parametrize(
    "defect,reason",
    [("missing_doi", "prereserve"), ("wrong_identity", "identity differs"), ("wrong_bucket", "identity differs")],
)
def test_existing_series_invalid_reservation_never_renders_or_uploads(tmp_path, series_http, defect, reason):
    server, state = series_http
    config, pdf = _project(tmp_path)
    before = config.read_bytes(), pdf.read_bytes()
    state[defect] = True
    with pytest.raises(PublishingError, match=reason):
        run_release_workflow(_request(tmp_path, server))
    assert (config.read_bytes(), pdf.read_bytes()) == before
    assert not state["uploads"] and "publish" not in state["events"]


def test_existing_series_skip_rerender_refuses_before_reservation(tmp_path, series_http):
    server, state = series_http
    config, _pdf = _project(tmp_path)
    before = config.read_bytes()
    with pytest.raises(PublishingError, match="final DOI-bearing render"):
        run_release_workflow(_request(tmp_path, server, skip_rerender=True))
    assert config.read_bytes() == before and state["events"] == []


@pytest.mark.parametrize("commit", [None, "main", "a" * 39])
def test_explicit_series_route_requires_full_standalone_commit_before_reservation(tmp_path, series_http, commit):
    server, state = series_http
    config, pdf = _project(tmp_path)
    before = config.read_bytes(), pdf.read_bytes()
    request = _request(tmp_path, server)
    request.github_target_commit = commit
    with pytest.raises(PublishingError, match="standalone"):
        run_release_workflow(request)
    assert state["events"] == [] and (config.read_bytes(), pdf.read_bytes()) == before


@pytest.mark.parametrize(
    "attribute, value",
    [
        ("github_target_commit", None),
        ("github_target_commit", "main"),
        ("github_target_commit", "a" * 39),
        ("github_target_commit", "b" * 40),
        ("github_repo", "testuser/otherrepo"),
        ("tag", "v2.0.1"),
    ],
)
def test_changed_standalone_target_refuses_after_render_before_upload(tmp_path, series_http, attribute, value):
    server, state = series_http
    _config, pdf = _project(tmp_path)
    request = _request(tmp_path, server)

    def render(_root, _project):
        assert request.github_target_commit == COMMIT
        state["events"].append("render")
        pdf.write_bytes(b"%PDF final " + VERSION.encode())
        setattr(request, attribute, value)
        return 0

    with pytest.raises(PublishingError, match="after render"):
        run_release_workflow(request, render_fn=render)
    assert state["events"].index("reserve-metadata") < state["events"].index("render")
    assert not state["uploads"] and "publish" not in state["events"] and "github-release" not in state["events"]


def test_render_failure_keeps_the_new_draft_unpublished(tmp_path, series_http):
    server, state = series_http
    _project(tmp_path)
    with pytest.raises(PublishingError, match="Pre-upload render"):
        run_release_workflow(_request(tmp_path, server), render_fn=lambda _root, _project: 1)
    assert not state["uploads"] and "publish" not in state["events"]
    assert state["files"] == {"old-file": "inherited.pdf"}
    assert "delete-old-file" not in state["events"]


@pytest.mark.parametrize("route", ["reserve", "publish"])
def test_new_version_checks_the_creation_inventory_before_metadata(tmp_path, series_http, route):
    server, state = series_http
    base = server.url_for("").rstrip("/")
    metadata = PublicationMetadata("Paper", ["Author"], "Abstract.", [])
    paper = tmp_path / "paper.pdf"
    paper.write_bytes(b"paper")
    state["stage_after_creation"] = True
    with pytest.raises(PublishingError, match="inventory"):
        if route == "reserve":
            reserve_zenodo_deposition(metadata, "loopback-only", base_url=base, existing_doi=CONCEPT)
        else:
            publish_new_version_to_zenodo(metadata, [paper], "loopback-only", CONCEPT, base_url=base)
    assert state["events"] == ["records", "lookup", "newversion", "get-draft", "get-draft"]
    assert state["files"] == {"old-file": "inherited.pdf", "user": "supplement.csv"}
    assert not state["uploads"]


@pytest.mark.parametrize("staged_name", ["supplement.csv", "paper.pdf"])
def test_first_reservation_refuses_staged_files_before_any_mutation(tmp_path, series_http, staged_name):
    server, state = series_http
    base = server.url_for("").rstrip("/")
    metadata = PublicationMetadata("Paper", ["Author"], "Abstract.", [])
    draft = reserve_zenodo_deposition(metadata, "loopback-only", base_url=base)
    paper = tmp_path / "paper.pdf"
    paper.write_bytes(b"paper")
    state["files"]["staged"] = staged_name
    state["fail_upload"] = paper.name

    with pytest.raises(PublishingError, match="inventory"):
        publish_reserved_deposition_to_zenodo(metadata, [paper], "loopback-only", draft, base_url=base)

    assert state["events"] == ["reserve-first", "get-draft"]
    assert state["files"] == {"staged": staged_name}
    assert [request.method for request, _ in server.log] == ["POST", "GET"]
    assert all(request.headers["Authorization"] == "Bearer loopback-only" for request, _ in server.log)


def test_failed_first_upload_and_later_user_addition_leave_draft_unpublished(tmp_path, series_http):
    server, state = series_http
    base = server.url_for("").rstrip("/")
    metadata = PublicationMetadata("Paper", ["Author"], "Abstract.", [])
    draft = reserve_zenodo_deposition(metadata, "loopback-only", base_url=base)
    paper = tmp_path / "paper.pdf"
    paper.write_bytes(b"paper")
    state["fail_upload"] = paper.name
    with pytest.raises(UploadError):
        publish_reserved_deposition_to_zenodo(metadata, [paper], "loopback-only", draft, base_url=base)
    assert state["files"] == {}
    assert state["events"] == ["reserve-first", "get-draft", "metadata", "zenodo-upload"]

    state["files"]["user"] = "supplement.csv"
    state["fail_upload"] = None
    before = len(server.log)
    with pytest.raises(PublishingError, match="inventory"):
        publish_reserved_deposition_to_zenodo(metadata, [paper], "loopback-only", draft, base_url=base)
    assert [request.method for request, _ in server.log[before:]] == ["GET"]
    assert state["files"] == {"user": "supplement.csv"}
    assert "publish" not in state["events"]


@pytest.mark.parametrize(
    "current_files",
    [
        {"old-file": "inherited.pdf", "user": "supplement.csv"},
        {"different-id": "inherited.pdf"},
        {},
    ],
    ids=["supplement", "changed-id", "removed"],
)
def test_render_cannot_expand_or_change_authorized_replacement(tmp_path, series_http, current_files):
    server, state = series_http
    _config, pdf = _project(tmp_path)

    def render(_root, _project):
        state["events"].append("render")
        state["files"] = dict(current_files)
        pdf.write_bytes(b"%PDF final " + VERSION.encode())
        return 0

    with pytest.raises(PublishingError, match="inventory"):
        run_release_workflow(_request(tmp_path, server), render_fn=render)
    assert state["events"][-2:] == ["render", "get-draft"]
    assert state["files"] == current_files
    assert not state["uploads"]
    assert not {"metadata", "delete-old-file", "publish", "github-release"}.intersection(state["events"])
    assert not (tmp_path / "output/test_release/release_bundle/RELEASE_RECEIPT.json").exists()


def test_stale_same_name_cannot_stand_in_for_a_missing_upload(tmp_path, series_http):
    server, state = series_http
    base = server.url_for("").rstrip("/")
    draft = DepositionResult("8", base + "/files/new-draft")
    metadata = PublicationMetadata("Paper", ["Author"], "Abstract.", [])
    paper = tmp_path / "inherited.pdf"
    paper.write_bytes(b"replacement")
    state["ignore_delete"] = True
    state["inventory_defect"] = "missing"
    with pytest.raises(PublishingError, match="inventory"):
        publish_reserved_deposition_to_zenodo(
            metadata,
            [paper],
            "loopback-only",
            draft,
            base_url=base,
            replace_files={paper.name: "old-file"},
        )
    assert state["events"] == ["get-draft", "metadata", "delete-old-file", "get-draft"]
    assert state["files"] == {"old-file": paper.name}
    assert not state["uploads"]


def test_reserved_draft_retry_replaces_partial_upload_after_rename(tmp_path, series_http):
    server, state = series_http
    base = server.url_for("").rstrip("/")
    draft = DepositionResult("8", base + "/files/new-draft")
    metadata = PublicationMetadata("Paper", ["Author"], "Abstract.", [])
    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"
    first.write_bytes(b"initial")
    second.write_bytes(b"appendix")
    state["files"].clear()
    state["fail_upload"] = second.name
    with pytest.raises(UploadError):
        publish_reserved_deposition_to_zenodo(metadata, [first, second], "loopback-only", draft, base_url=base)
    assert state["files"] == {"upload-0": first.name}
    assert "publish" not in state["events"]

    renamed = first.rename(tmp_path / "renamed.pdf")
    state["fail_upload"] = None
    approved = {first.name: "upload-0"}
    state["files"]["user"] = "supplement.csv"
    before = len(server.log)
    with pytest.raises(PublishingError, match="inventory"):
        publish_reserved_deposition_to_zenodo(
            metadata, [renamed, second], "loopback-only", draft, base_url=base, replace_files=approved
        )
    assert [request.method for request, _ in server.log[before:]] == ["GET"]
    assert state["files"] == {"upload-0": first.name, "user": "supplement.csv"}

    # The operator moves the supplementary file out of this draft before retrying.
    del state["files"]["user"]
    result = publish_reserved_deposition_to_zenodo(
        metadata, [renamed, second], "loopback-only", draft, base_url=base, replace_files=approved
    )
    assert result.doi == VERSION
    assert sorted(state["files"].values()) == [renamed.name, second.name]
    assert state["events"][-2:] == ["get-draft", "publish"]
    assert state["events"].count("delete-old-file") == 1
    assert state["events"].count("publish") == 1


@pytest.mark.parametrize("defect", ["missing", "extra", "duplicate"])
def test_reserved_draft_requires_the_exact_file_inventory_before_publication(tmp_path, series_http, defect):
    server, state = series_http
    base = server.url_for("").rstrip("/")
    draft = DepositionResult("8", base + "/files/new-draft")
    paper = tmp_path / "paper.pdf"
    paper.write_bytes(b"paper")
    state["files"].clear()
    state["inventory_defect"] = defect
    metadata = PublicationMetadata("Paper", ["Author"], "Abstract.", [])
    with pytest.raises(PublishingError, match="inventory"):
        publish_reserved_deposition_to_zenodo(metadata, [paper], "loopback-only", draft, base_url=base)
    assert state["uploads"]["zenodo"] == b"paper"
    assert "publish" not in state["events"]


def test_changed_final_pdf_cannot_reach_github_or_a_success_receipt(tmp_path, series_http):
    server, state = series_http
    _config, pdf = _project(tmp_path)
    state["mutate_pdf"] = pdf

    def render(_root, _project):
        pdf.write_bytes(b"%PDF final " + VERSION.encode())
        return 0

    with pytest.raises(PublishingError, match="Final DOI-bearing rendered PDF differs"):
        run_release_workflow(_request(tmp_path, server), render_fn=render)
    assert "zenodo" in state["uploads"] and "github-release" not in state["events"]
    assert not (tmp_path / "output/test_release/release_bundle/RELEASE_RECEIPT.json").exists()


def test_existing_cli_accepts_explicit_standalone_commit():
    args = build_release_parser().parse_args(
        [
            "--project",
            "test_release",
            "--repo",
            "testuser/testrepo",
            "--tag",
            "v2.0.0",
            "--new-version",
            "--reserve-doi-first",
            "--github-target-commit",
            COMMIT,
        ]
    )
    assert args.github_target_commit == COMMIT and args.new_version and args.reserve_doi_first


def test_github_only_preserves_main_default_when_reserve_flag_is_dormant(tmp_path, series_http):
    server, state = series_http
    config, pdf = _project(tmp_path)
    before = config.read_bytes(), pdf.read_bytes()
    request = _request(tmp_path, server, skip_zenodo=True)
    request.github_target_commit = None
    result = run_release_workflow(request)
    assert result.github_release_url == "https://github.com/testuser/testrepo/releases/tag/v2.0.0"
    assert result.doi == CONCEPT and result.render_exit_code is None
    assert (config.read_bytes(), pdf.read_bytes()) == before
    assert state["events"] == ["github-release", "github-upload"]
    assert state["github_payload"]["target_commitish"] == "main"
    assert state["uploads"] == {"github": before[1]}
    receipt = json.loads(result.receipt_path.read_text())
    assert receipt["github_target_commit"] is None and receipt["final_rendered_pdf_sha256"] is None
    response = requests.get(server.url_for("/downloads/github"), timeout=5)
    response.raise_for_status()
    assert response.content == before[1]
    server.check_assertions()
