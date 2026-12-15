"""Real-file reception controls; transport/Source admission remains separately required."""

import hashlib
import json
import os
import time
from pathlib import Path

import pytest

from infrastructure.reporting.native_hosted_original_custody import (
    NativeHostedArtifactCustodian,
    NativeHostedCellUnion,
    _close_member_data,
    _receive_native_original_file,
    _verify_member_data,
)
from infrastructure.reporting.native_hosted_transport_archive import _file_identity


DELIVERY = "projects/templates/template_code_project/output/pdf/manuscript.pdf"


def test_native_original_replaces_independently_pristine_delivery(tmp_path: Path) -> None:
    reference = tmp_path / "published"
    mirror = tmp_path / "mirror"
    published = reference / DELIVERY
    target = mirror / DELIVERY
    for path in (published, target):
        path.parent.mkdir(parents=True)
        path.write_bytes(b"published toolchain output\n")
    held = published.read_bytes()
    native = b"actual different native toolchain output\n"

    _receive_native_original_file(mirror, DELIVERY, native, published_snapshot=held)

    assert target.read_bytes() == native
    assert published.read_bytes() == held


@pytest.mark.parametrize("case", ["fresh", "identical", "conflict", "authored", "leaf-symlink", "parent-symlink"])
def test_native_original_reception_preserves_owned_files_and_confinement(tmp_path: Path, case: str) -> None:
    root = tmp_path / "mirror"
    root.mkdir()
    body = b"authenticated original bytes\n"
    label = DELIVERY
    if case == "authored":
        label = "projects/templates/template_code_project/src/producer.py"
    target = root / label
    target.parent.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / target.name
    sentinel.write_bytes(b"unique outside bytes\n")
    if case == "leaf-symlink":
        target.symlink_to(sentinel)
    elif case == "parent-symlink":
        target.parent.rmdir()
        target.parent.symlink_to(outside, target_is_directory=True)
    elif case != "fresh":
        target.write_bytes(body if case == "identical" else b"earlier owned bytes\n")
    before = target.read_bytes() if target.exists() else None
    identity = target.lstat().st_ino if target.exists() else None

    if case in {"fresh", "identical"}:
        _receive_native_original_file(root, label, body, published_snapshot=None)
        assert target.read_bytes() == body
        if case == "identical":
            assert target.lstat().st_ino == identity
    else:
        with pytest.raises((OSError, ValueError)):
            _receive_native_original_file(root, label, body, published_snapshot=b"published snapshot\n")
        assert target.read_bytes() == before
        assert target.lstat().st_ino == identity
    assert sentinel.read_bytes() == b"unique outside bytes\n"


_SCOPE = "templates/template_code_project"


def _member_files(root: Path):
    members = {}
    bindings = []
    for label in (DELIVERY, "output/readiness/native/receipt.json"):
        path = root / label
        path.parent.mkdir(parents=True, exist_ok=True)
        body = label.encode()
        path.write_bytes(body)
        digest = hashlib.sha256(body).hexdigest()
        members[label] = {"sha256": digest, "bytes": len(body), "identity": _file_identity(path)}
        bindings.append((label, digest, len(body)))
    return members, tuple(bindings)


@pytest.mark.parametrize("fault", ["digest", "length", "boolean", "duplicate", "missing", "scope", "empty"])
def test_native_original_visit_refuses_wrong_membership(tmp_path: Path, fault: str) -> None:
    members, bindings = _member_files(tmp_path)
    first, (label, digest, size) = bindings
    scope = _SCOPE
    if fault == "digest":
        bindings = (first, (label, "a" * 64, size))
    elif fault == "length":
        bindings = (first, (label, digest, size + 1))
    elif fault == "boolean":
        bindings = (first, (label, digest, True))
    elif fault == "duplicate":
        bindings = (first, first)
    elif fault == "missing":
        del members[label]
    elif fault == "scope":
        scope = "templates/template_formal"
    else:
        bindings = ()
    with pytest.raises(ValueError):
        _verify_member_data(tmp_path, scope, (_SCOPE,), members, bindings, time.monotonic() + 30)


@pytest.mark.parametrize("phase", ["during-read", "after-read"])
@pytest.mark.parametrize("change", ["overwrite", "replace-identical", "symlink", "parent-symlink"])
def test_native_original_visit_rechecks_earlier_ignored_file(tmp_path: Path, phase: str, change: str) -> None:
    members, bindings = _member_files(tmp_path)
    deadline = time.monotonic() + 30
    _verify_member_data(tmp_path, _SCOPE, (_SCOPE,), members, bindings, deadline)
    _close_member_data(tmp_path, members, bindings, deadline)
    target = tmp_path / DELIVERY
    replacement = tmp_path / "replacement"
    replacement.write_bytes(target.read_bytes())
    if change == "overwrite":
        before = target.stat()
        target.write_bytes(b"X" * before.st_size)
        os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
    elif change == "replace-identical":
        replacement.replace(target)
    elif change == "symlink":
        target.unlink()
        target.symlink_to(replacement)
    else:
        previous = target.parent.rename(tmp_path / "original-directory")
        target.parent.symlink_to(previous, target_is_directory=True)
    with pytest.raises(ValueError):
        if phase == "during-read":
            _verify_member_data(tmp_path, _SCOPE, (_SCOPE,), members, bindings, deadline)
        else:
            _close_member_data(tmp_path, members, bindings, deadline)


def test_native_original_member_visit_keeps_one_outer_deadline(tmp_path: Path) -> None:
    members, bindings = _member_files(tmp_path)
    expired = time.monotonic() - 1
    with pytest.raises(TimeoutError):
        _verify_member_data(tmp_path, _SCOPE, (_SCOPE,), members, bindings, expired)
    with pytest.raises(TimeoutError):
        _close_member_data(tmp_path, members, bindings, expired)


@pytest.mark.parametrize("collector", [NativeHostedArtifactCustodian, NativeHostedCellUnion])
def test_native_member_visit_cannot_use_serialized_owner(tmp_path: Path, collector) -> None:
    members, bindings = _member_files(tmp_path)
    retained = json.loads(json.dumps({"scopes": [_SCOPE], "members": members}))
    with pytest.raises(ValueError, match="actual collector and Source"):
        collector._verify_original_files(retained, retained, _SCOPE, bindings)
