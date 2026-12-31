"""Test configuration for publishing infrastructure tests."""

import json

import pytest
from pytest_httpserver import HTTPServer


@pytest.fixture
def zenodo_test_server():
    """Local HTTP test server mimicking Zenodo API endpoints."""
    server = HTTPServer()
    server.start()

    # Mock deposition creation endpoint (client uses api_base_url + /deposit/depositions)
    server.expect_request("/deposit/depositions", method="POST").respond_with_json(
        {
            "id": 12345,
            "links": {
                "bucket": f"{server.url_for('')}/files/bucket123",
                "publish": f"{server.url_for('')}/api/deposit/depositions/12345/actions/publish",
            },
            "metadata": {
                "title": "Test Deposition",
                "upload_type": "publication",
                "publication_type": "article",
            },
            "state": "unsubmitted",
            "submitted": False,
        }
    )

    # Mock file upload endpoint for test.pdf
    server.expect_request("/files/bucket123/test.pdf", method="PUT").respond_with_json(
        {
            "key": "test.pdf",
            "mimetype": "application/pdf",
            "checksum": "md5:abc123",
            "size": 1234,
            "links": {"self": f"{server.url_for('')}/api/files/bucket123/test.pdf"},
        }
    )

    # Mock file upload endpoint for paper.pdf (used in full workflow test)
    server.expect_request("/files/bucket123/paper.pdf", method="PUT").respond_with_json(
        {
            "key": "paper.pdf",
            "mimetype": "application/pdf",
            "checksum": "md5:paper123",
            "size": 5678,
            "links": {"self": f"{server.url_for('')}/api/files/bucket123/paper.pdf"},
        }
    )

    server.expect_request(
        "/files/bucket123/test_release_combined.pdf",
        method="PUT",
    ).respond_with_json(
        {
            "key": "test_release_combined.pdf",
            "mimetype": "application/pdf",
            "checksum": "md5:release123",
            "size": 4321,
            "links": {"self": f"{server.url_for('')}/api/files/bucket123/test_release_combined.pdf"},
        }
    )

    server.expect_request(
        "/files/bucket123/Author_2026_Release_6b134896.pdf",
        method="PUT",
    ).respond_with_json(
        {
            "key": "Author_2026_Release_6b134896.pdf",
            "mimetype": "application/pdf",
            "checksum": "md5:release123",
            "size": 4321,
            "links": {"self": f"{server.url_for('')}/api/files/bucket123/Author_2026_Release_6b134896.pdf"},
        }
    )

    # Mock publish endpoint
    server.expect_request("/deposit/depositions/12345/actions/publish", method="POST").respond_with_json(
        {
            "doi": "10.5281/zenodo.12345",
            "doi_url": "https://doi.org/10.5281/zenodo.12345",
            "links": {
                "record": "https://zenodo.org/record/12345",
                "record_html": "https://zenodo.org/record/12345",
            },
            "metadata": {"doi": "10.5281/zenodo.12345", "title": "Test Publication"},
            "state": "done",
            "submitted": True,
        }
    )

    try:
        yield server
    finally:
        server.stop()


@pytest.fixture
def zenodo_release_test_server(zenodo_test_server):
    """Zenodo server with post-publish description patch support."""
    zenodo_test_server.expect_request(
        "/deposit/depositions/12345",
        method="PUT",
    ).respond_with_json({"id": 12345, "metadata": {"description": "patched"}})
    yield zenodo_test_server


@pytest.fixture
def zenodo_version_test_server():
    """Zenodo server with deposition lookup and new-version endpoints."""
    server = HTTPServer()
    server.start()
    # ``url_for("")`` ends in "/". Zenodo returns canonical absolute links, and
    # the client accepts ``latest_draft`` only as an exact configured-API path,
    # so the stand-in must not emit a doubled "//deposit/..." separator.
    base = server.url_for("").rstrip("/")

    server.expect_request("/deposit/depositions", method="GET").respond_with_json(
        {
            "hits": {
                "hits": [{"id": 999, "metadata": {"doi": "10.5281/zenodo.11111"}}],
            }
        }
    )

    server.expect_request(
        "/deposit/depositions/999/actions/newversion",
        method="POST",
    ).respond_with_json(
        {
            "id": 999,
            "links": {
                "bucket": f"{base}/files/original-record-bucket",
                "latest_draft": f"{base}/deposit/depositions/54321",
            },
            "metadata": {"title": "Original publication"},
            "state": "done",
            "submitted": True,
        }
    )

    server.expect_request("/deposit/depositions/54321", method="PUT").respond_with_json(
        {"id": 54321, "metadata": {"title": "Updated"}},
    )
    server.expect_request("/deposit/depositions/54321", method="PUT").respond_with_json(
        {"id": 54321, "metadata": {"description": "patched after publish"}},
    )

    from werkzeug.wrappers import Response

    draft_files = [{"id": "legacy-file-id", "filename": "test_release_combined.pdf"}]

    def inventory(_request):
        body = {
            "id": 54321,
            "links": {"bucket": f"{base}/files/bucket999"},
            "metadata": {"title": "New version"},
            "state": "unsubmitted",
            "submitted": False,
            "files": draft_files,
        }
        return Response(json.dumps(body), content_type="application/json")

    def remove_legacy(_request):
        draft_files.clear()
        return Response("{}", content_type="application/json")

    def upload(request):
        name = request.path.rsplit("/", 1)[-1]
        draft_files.append({"id": "uploaded", "filename": name})
        return Response(json.dumps({"key": name}), content_type="application/json")

    server.expect_request("/deposit/depositions/54321", method="GET").respond_with_handler(inventory)
    server.expect_request("/deposit/depositions/54321/files/legacy-file-id", method="DELETE").respond_with_handler(
        remove_legacy
    )
    for name in ("test_release_combined.pdf", "Author_2026_Release_6b134896.pdf"):
        server.expect_request(f"/files/bucket999/{name}", method="PUT").respond_with_handler(upload)

    server.expect_request(
        "/deposit/depositions/54321/actions/publish",
        method="POST",
    ).respond_with_json(
        {
            "doi": "10.5281/zenodo.54321",
            "state": "done",
        }
    )

    try:
        yield server
    finally:
        server.stop()


@pytest.fixture
def github_test_server():
    """Local HTTP test server mimicking GitHub API endpoints.

    Provides both the basic ``/repos/testuser/testrepo/releases`` POST endpoint
    and a generic asset-upload endpoint so callers can exercise
    ``create_github_release`` end-to-end against ``server.url_for("")``.
    """
    server = HTTPServer()
    server.start()

    upload_url = f"{server.url_for('')}/repos/testuser/testrepo/releases/12345/assets"

    # Mock GitHub release creation
    server.expect_request("/repos/testuser/testrepo/releases", method="POST").respond_with_json(
        {
            "id": 12345,
            "tag_name": "v1.0.0",
            "name": "Test Release",
            "body": "Test release description",
            "html_url": "https://github.com/testuser/testrepo/releases/tag/v1.0.0",
            # GitHub returns a templated upload_url with {?name,label} suffix
            "upload_url": upload_url + "{?name,label}",
        }
    )

    # Mock GitHub asset upload (generic — accepts any POST under the assets path)
    server.expect_request("/repos/testuser/testrepo/releases/12345/assets", method="POST").respond_with_json(
        {"id": 99, "name": "asset.pdf", "state": "uploaded"},
        status=201,
    )

    try:
        yield server
    finally:
        server.stop()
