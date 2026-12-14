"""Exercise actual action-owned mirror policy with real bytes, without host APT writes."""

import hashlib
from pathlib import Path
import runpy
from typing import Any

import pytest


@pytest.fixture(scope="module")
def mirror_policy() -> dict[str, Any]:
    root = Path(__file__).resolve().parents[3]
    return runpy.run_path(str(root / ".github/actions/setup-acceptance-documents/ubuntu_apt_mirrors.py"))


def _fixture_bytes(host: str, primary: int = 1, archive: int = 2) -> bytes:
    return (
        f"http://{host}/ubuntu/\tpriority:{primary}\n"
        f"https://archive.ubuntu.com/ubuntu/\tpriority:{archive}\n"
        "https://security.ubuntu.com/ubuntu/\tpriority:3\n"
    ).encode("ascii")


def _fallback_bytes(host: str) -> bytes:
    fallbacks = (
        ("us-east-1.ec2.archive.ubuntu.com", 4),
        ("us-west-2.ec2.archive.ubuntu.com", 5),
        ("eu-west-1.ec2.archive.ubuntu.com", 6),
    )
    return b"".join(
        f"http://{fallback}/ubuntu/\tpriority:{priority}\n".encode("ascii")
        for fallback, priority in fallbacks
        if fallback != host
    )


_DEB822_MIRROR_LINE = b"URIs: mirror+file:/etc/apt/apt-mirrors.txt"
_DEB822_SECURITY_URI = b"http://security.ubuntu.com/ubuntu/"


def _deb822_direct_bytes(mirror_policy: dict[str, Any], primary: bytes) -> bytes:
    preferred = mirror_policy["_DEB822_PREFERRED"]
    direct_primary = preferred.replace(_DEB822_MIRROR_LINE, b"URIs: " + primary, 1)
    return direct_primary.replace(_DEB822_MIRROR_LINE, b"URIs: " + _DEB822_SECURITY_URI, 1)


@pytest.mark.parametrize(
    "host",
    [
        "azure.archive.ubuntu.com",
        "us-east-2.ec2.archive.ubuntu.com",
        "ap-northeast-1.ec2.archive.ubuntu.com",
        "us-east-1.ec2.archive.ubuntu.com",
        "us-west-2.ec2.archive.ubuntu.com",
        "eu-west-1.ec2.archive.ubuntu.com",
    ],
)
@pytest.mark.parametrize("priorities", [(1, 2), (2, 1)], ids=["original", "already-preferred"])
def test_known_mirror_priorities_change_without_rewriting_urls(mirror_policy, host, priorities):
    before = _fixture_bytes(host, *priorities)
    after = mirror_policy["prefer_primary_archive"](before)
    preferred = _fixture_bytes(host, 2, 1)
    assert after == preferred + _fallback_bytes(host)
    assert after.startswith(preferred)
    assert after.count(f"http://{host}/ubuntu/".encode("ascii")) == 1
    assert mirror_policy["prefer_primary_archive"](after) == after


@pytest.mark.parametrize(
    "alteration",
    [
        (b"us-east-2.ec2.archive.ubuntu.com", b"us-east-99.ec2.archive.ubuntu.com"),
        (b"us-east-2.ec2.archive.ubuntu.com", b"unknown.example.com"),
        (b"us-east-2.ec2.archive.ubuntu.com", b"us-east-2.ec2.archive.ubuntu.com.evil.test"),
        (b"us-east-2.ec2.archive.ubuntu.com", b"user@us-east-2.ec2.archive.ubuntu.com"),
        (b"us-east-2.ec2.archive.ubuntu.com", b"us-east-2.ec2.archive.ubuntu.com:80"),
        (b"/ubuntu/\t", b"/ubuntu/?query=1\t"),
        (b"/ubuntu/\t", b"/ubuntu/#fragment\t"),
        (b"/ubuntu/\t", b"/ubuntu/../other/\t"),
        (b"/ubuntu/\t", b"/ubuntu/%2e%2e/\t"),
        (b"http://us-east-2", b"https://us-east-2"),
        (b"https://archive.ubuntu.com", b"http://archive.ubuntu.com"),
        (b"https://security.ubuntu.com", b"https://unknown.example.com"),
        (b"priority:2", b"priority:1"),
        (b"priority:3", b"priority:2"),
        (b"\t", b" "),
        (b"\n", b"\r\n"),
    ],
    ids=[
        "unknown-region",
        "unknown-host",
        "domain-suffix",
        "userinfo",
        "port",
        "query",
        "fragment",
        "traversal",
        "escaped-path",
        "primary-protocol",
        "archive-protocol",
        "security-host",
        "duplicate-priority",
        "security-priority",
        "space",
        "crlf",
    ],
)
def test_unknown_or_malformed_mirror_rows_are_refused(mirror_policy, alteration):
    before = _fixture_bytes("us-east-2.ec2.archive.ubuntu.com").replace(*alteration)
    with pytest.raises(ValueError, match="unknown Ubuntu APT mirror list"):
        mirror_policy["prefer_primary_archive"](before)


@pytest.mark.parametrize("suffix", [b"\n", b"extra\n", b"x" * 1024], ids=["blank-row", "extra-row", "oversized"])
def test_extra_mirror_bytes_are_refused(mirror_policy, suffix):
    with pytest.raises(ValueError, match="unknown Ubuntu APT mirror list"):
        mirror_policy["prefer_primary_archive"](_fixture_bytes("us-east-2.ec2.archive.ubuntu.com") + suffix)


@pytest.mark.parametrize(
    ("primary", "sha256"),
    [
        (
            b"http://azure.archive.ubuntu.com/ubuntu/",
            "957bc806ca144245ce062bd9b67250b42aa56ca3438ad4dd74510955102abefd",
        ),
        (
            b"http://archive.ubuntu.com/ubuntu/",
            "a20880303d2959fa8677d15008599e8b80ecc66613077de0b8675e34d6443d75",
        ),
        (
            b"http://us-east-2.ec2.archive.ubuntu.com/ubuntu/",
            "78aabb2de70599ac1b41215545badbaf8267ac9ea10cf95c85236c6c29378e8b",
        ),
    ],
    ids=["azure", "archive", "us-east-2"],
)
def test_reviewed_deb822_sources_delegate_to_the_priority_mirror_list(mirror_policy, primary, sha256):
    before = _deb822_direct_bytes(mirror_policy, primary)
    assert hashlib.sha256(before).hexdigest() == sha256
    preferred = mirror_policy["_DEB822_PREFERRED"]
    assert mirror_policy["prefer_primary_archive"](before) == preferred
    assert mirror_policy["prefer_primary_archive"](preferred) == preferred


def test_reviewed_deb822_bytes_are_the_observed_runner_image_source(mirror_policy):
    preferred = mirror_policy["_DEB822_PREFERRED"]
    assert len(preferred) == 2995
    assert hashlib.sha256(preferred).hexdigest() == "4508181e0dd5578c33d1247db48ab4847910b25da85e0789c8e7b3140d1fb289"


@pytest.mark.parametrize(
    "alteration",
    [
        (b"Suites: noble-security", b"Suites: jammy-security"),
        (b"Suites: noble noble-updates noble-backports", b"Suites: noble noble-updates"),
        (_DEB822_MIRROR_LINE, b"URIs: http://us-west-1.ec2.archive.ubuntu.com/ubuntu/"),
        (b"Components: main universe restricted multiverse", b"Components: main universe"),
        (b"Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg", b"Signed-By: /usr/share/keyrings/other.gpg"),
        (b"Types: deb\n", b"Types: deb deb-src\n"),
        (b"\n", b"\r\n"),
    ],
    ids=[
        "unknown-suite",
        "missing-backports",
        "unreviewed-host",
        "missing-components",
        "unknown-keyring",
        "source-type",
        "crlf",
    ],
)
def test_unknown_deb822_bytes_are_refused(mirror_policy, alteration):
    before = mirror_policy["_DEB822_PREFERRED"].replace(*alteration)
    assert before != mirror_policy["_DEB822_PREFERRED"]
    with pytest.raises(ValueError, match="unknown Ubuntu APT mirror list"):
        mirror_policy["prefer_primary_archive"](before)


@pytest.mark.parametrize("suffix", [b"\n", b"extra\n"], ids=["blank-row", "extra-row"])
def test_extra_deb822_bytes_are_refused(mirror_policy, suffix):
    with pytest.raises(ValueError, match="unknown Ubuntu APT mirror list"):
        mirror_policy["prefer_primary_archive"](mirror_policy["_DEB822_PREFERRED"] + suffix)


def test_read_bound_covers_only_the_finite_reviewed_inputs(mirror_policy):
    host = "ap-northeast-1.ec2.archive.ubuntu.com"
    longest_legacy_input = _fixture_bytes(host)
    longest_legacy = _fixture_bytes(host, 2, 1) + _fallback_bytes(host)
    reviewed_deb822 = (
        mirror_policy["_DEB822_PREFERRED"],
        *(_deb822_direct_bytes(mirror_policy, primary) for primary in mirror_policy["_DEB822_PRIMARY_URIS"]),
    )
    longest_deb822 = max(reviewed_deb822, key=len)
    assert len(longest_legacy) == 334
    assert len(longest_deb822) == 3004
    assert mirror_policy["MAX_MIRROR_BYTES"] == len(longest_deb822) == 3004
    assert mirror_policy["prefer_primary_archive"](longest_legacy_input) == longest_legacy
    assert mirror_policy["prefer_primary_archive"](longest_legacy) == longest_legacy
    assert mirror_policy["prefer_primary_archive"](longest_deb822) == mirror_policy["_DEB822_PREFERRED"]
    # These are constructed policy inputs, not claimed to be captured hosted bytes.
    assert len(_fixture_bytes("us-east-2.ec2.archive.ubuntu.com")) == 152
