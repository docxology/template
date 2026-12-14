"""Source provider selection and real bounded preparation refusal boundaries."""

from __future__ import annotations

import gzip
import hashlib
import json
import runpy
import sqlite3
import stat
import struct
import subprocess
import sys
import time
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from infrastructure.reporting.native_document_elf import glibc_interpreter, require_glibc_executable
from infrastructure.reporting.native_document_preparation import (
    _canonical_archive,
    _require_derivation_graph,
    document_archive_member,
    prepare_document_providers,
)
from infrastructure.reporting.native_document_provider_contracts import (
    PIN_SOURCE,
    select_document_provider,
    select_document_tool,
)

_REPO = Path(__file__).resolve().parents[3]
_LINUX = {"system": "Linux", "machine": "x86_64"}


def _manifest() -> dict:
    return json.loads((_REPO / PIN_SOURCE).read_bytes())


def _content(document: dict) -> bytes:
    return json.dumps(document).encode()


def _fixture_pin(body: bytes, *, name: str = "crossref") -> dict:
    pin = select_document_tool(_content(_manifest()), _LINUX, name)
    # This is parser fixture DATA only, never an actual native source admission.
    return {**pin, "binary_sha256": hashlib.sha256(body).hexdigest(), "binary_bytes": len(body)}


@pytest.mark.parametrize(
    "host",
    [
        {"system": "Linux", "machine": "aarch64"},
        {"system": "Linux", "machine": "ARM64"},
        {"system": "Darwin", "machine": "amd64"},
        {"system": "Windows", "machine": "x86_64"},
        {"system": "Linux", "machine": "x86_64", "provider": "official-archives"},
        {"system": "Linux", "machine": True},
        {},
    ],
)
def test_unknown_host_cannot_choose_a_provider(host: dict) -> None:
    with pytest.raises(ValueError):
        select_document_provider(_content(_manifest()), host)


@pytest.mark.parametrize(
    "path,value",
    [
        (("extra",), True),
        (("schema_version",), "unknown"),
        (("schema_version",), "template-native-document-providers-v3"),
        (("providers", "FreeBSD-x86_64"), {}),
        (("providers", "Linux-x86_64", "kind"), "official-archives"),
        (("providers", "Linux-x86_64", "build", "compiler"), "ghc-latest"),
        (("providers", "Linux-x86_64", "build", "compiler"), "ghc-9.8.4"),
        (("providers", "Linux-x86_64", "build", "upstream_compiler"), "ghc-9.12.2"),
        (("providers", "Linux-x86_64", "build", "ghc_options"), []),
        (("providers", "Linux-x86_64", "build", "recipe_path"), "../unreviewed.nix"),
        (("providers", "Linux-x86_64", "build", "freeze_path"), "/tmp/unreviewed.freeze"),
        (("providers", "Linux-x86_64", "build", "resolved_freeze_sha256"), "A" * 64),
        (("providers", "Linux-x86_64", "build", "compiler_output"), "/nix/store/../ghc-9.12.2"),
        (("providers", "Linux-x86_64", "build", "plan_derivation"), "/tmp/unreviewed.drv"),
        (("providers", "Linux-x86_64", "build", "revision"), "0" * 40),
        (("providers", "Linux-x86_64", "build", "nar_hash"), "sha256-not-a-hash"),
        (("providers", "Linux-x86_64", "build", "flake_url"), "github:lierdakil/pandoc-crossref#pandoc-with-crossref"),
        (("providers", "Linux-x86_64", "build", "flake_url"), []),
        (("providers", "Linux-x86_64", "build", "derivation"), "/nix/store/../bad.drv"),
        (("providers", "Linux-x86_64", "tools", "pandoc", "binary_bytes"), True),
        (("providers", "Linux-x86_64", "tools", "crossref", "binary_sha256"), "A" * 64),
        (("providers", "Linux-x86_64", "tools", "crossref", "archive_sha256"), "0" * 64),
        (("providers", "Darwin-arm64", "build"), {}),
        (("providers", "Darwin-arm64", "tools", "crossref", "member"), "../pandoc-crossref"),
        (("providers", "Darwin-x86_64", "tools", "pandoc", "member"), "/bin/pandoc"),
        (("providers", "Darwin-x86_64", "tools", "pandoc", "url"), "https://example.org/pandoc.zip"),
        (("providers", "Darwin-x86_64", "tools", "crossref", "format"), "zip"),
        (("providers", "Darwin-x86_64", "tools", "crossref", "archive_bytes"), 0),
    ],
)
def test_malformed_pin_in_any_union_branch_is_rejected(path: tuple[str, ...], value: object) -> None:
    document = _manifest()
    row = document
    for field in path[:-1]:
        row = row[field]
    row[path[-1]] = value
    with pytest.raises(ValueError):
        select_document_provider(_content(document), _LINUX)


@pytest.mark.parametrize("host", [_LINUX, {"system": "Darwin", "machine": "arm64"}])
@pytest.mark.parametrize(
    "change",
    [
        "not-a-list",
        "one-missing",
        "extra",
        "reversed",
        "duplicate-path",
        "foreign-path",
        "missing-digest",
        "extra-row-field",
        "malformed-digest",
    ],
)
def test_compiler_patch_pair_is_closed_and_ordered_in_every_host_branch(host: dict, change: str) -> None:
    document = _manifest()
    build = document["providers"]["Linux-x86_64"]["build"]
    patches = build["compiler_patches"]
    if change == "not-a-list":
        build["compiler_patches"] = {str(index): patch for index, patch in enumerate(patches)}
    elif change == "one-missing":
        patches.pop()
    elif change == "extra":
        patches.append(dict(patches[0]))
    elif change == "reversed":
        patches.reverse()
    elif change == "duplicate-path":
        patches[1]["path"] = patches[0]["path"]
    elif change == "foreign-path":
        patches[1]["path"] = "/tmp/unreviewed.patch"
    elif change == "missing-digest":
        del patches[1]["sha256"]
    elif change == "extra-row-field":
        patches[1]["extra"] = True
    else:
        patches[1]["sha256"] = "A" * 64
    with pytest.raises(ValueError):
        select_document_provider(_content(document), host)


@pytest.mark.parametrize("content", [b"", b"[]", b"null", b"{", b"\xff", b'{"n":NaN}', b" " * 131073])
def test_manifest_is_bounded_unambiguous_utf8_json(content: bytes) -> None:
    with pytest.raises(ValueError):
        select_document_provider(content, _LINUX)


@pytest.mark.parametrize("field", ["schema_version", "binary_bytes"])
def test_duplicate_manifest_fields_are_rejected_at_every_depth(field: str) -> None:
    content = _content(_manifest())
    token = json.dumps(field).encode() + b":"
    ambiguous = content.replace(token, token + b"1," + token, 1)
    assert ambiguous != content
    with pytest.raises(ValueError, match="duplicate"):
        select_document_provider(ambiguous, _LINUX)


@pytest.mark.parametrize("name", ["", "pandoc-crossref", "compiler", None])
def test_tool_selector_has_no_caller_selected_fallback(name: str | None) -> None:
    with pytest.raises(ValueError):
        select_document_tool(_content(_manifest()), _LINUX, name)  # type: ignore[arg-type]


@pytest.mark.parametrize("fault", ["digest", "length", "member", "trailing", "truncated"])
def test_source_archive_rejects_tampered_complete_transport_or_body(fault: str) -> None:
    body = b"complete source-owned parser fixture body\n"
    pin = _fixture_pin(body)
    content = _canonical_archive(body, pin["member"])
    if fault == "digest":
        pin["binary_sha256"] = "0" * 64
    elif fault == "length":
        pin["binary_bytes"] += 1
    elif fault == "member":
        content = _canonical_archive(body, "other-member")
    elif fault == "trailing":
        content += b"trailing bytes"
    else:
        content = content[:-1]
    with pytest.raises((ValueError, EOFError)):
        document_archive_member(content, pin, deadline=time.monotonic() + 10)


def _official_zip(body: bytes, member: str) -> bytes:
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        row = zipfile.ZipInfo(member)
        row.external_attr = (stat.S_IFREG | 0o755) << 16
        archive.writestr(row, body)
    return stream.getvalue()


@pytest.mark.parametrize("fault", ["none", "digest", "length", "unsafe-member"])
def test_official_archive_keeps_complete_archive_authenticity(fault: str) -> None:
    pin = select_document_tool(_content(_manifest()), {"system": "Darwin", "machine": "arm64"}, "pandoc")
    body = b"official archive parser fixture body"
    content = _official_zip(body, "../unsafe" if fault == "unsafe-member" else pin["member"])
    pin = {**pin, "archive_bytes": len(content), "archive_sha256": hashlib.sha256(content).hexdigest()}
    if fault == "digest":
        pin["archive_sha256"] = "0" * 64
    elif fault == "length":
        pin["archive_bytes"] += 1
    if fault == "none":
        assert document_archive_member(content, pin, deadline=time.monotonic() + 10) == body
    else:
        with pytest.raises(ValueError):
            document_archive_member(content, pin, deadline=time.monotonic() + 10)


@pytest.mark.parametrize("selected_alias", [False, True])
def test_official_zip_aliases_cannot_replace_the_selected_regular_body(selected_alias: bool) -> None:
    pin = select_document_tool(_content(_manifest()), {"system": "Darwin", "machine": "arm64"}, "pandoc")
    body = b"regular executable parser fixture, not native evidence"
    regular = pin["member"] + "-body" if selected_alias else pin["member"]
    stream = BytesIO(_official_zip(body, regular))
    with zipfile.ZipFile(stream, "a") as archive:
        alias = zipfile.ZipInfo(pin["member"] if selected_alias else pin["member"] + "-alias")
        alias.external_attr = (stat.S_IFLNK | 0o755) << 16
        archive.writestr(alias, regular.rsplit("/", 1)[-1])
    content = stream.getvalue()
    pin = {**pin, "archive_bytes": len(content), "archive_sha256": hashlib.sha256(content).hexdigest()}
    if selected_alias:
        with pytest.raises(ValueError):
            document_archive_member(content, pin, deadline=time.monotonic() + 10)
    else:
        assert document_archive_member(content, pin, deadline=time.monotonic() + 10) == body


def test_tampered_cache_cannot_trigger_build_or_publish_a_path(tmp_path: Path) -> None:
    pin = select_document_tool(_content(_manifest()), _LINUX, "pandoc")
    archives = tmp_path / "archives"
    archives.mkdir()
    (archives / pin["asset"]).write_bytes(_canonical_archive(b"not the exact Source binary", pin["member"]))
    destination = tmp_path / "not-created"
    with pytest.raises(ValueError):
        prepare_document_providers(_REPO, archives, destination, host=_LINUX, deadline=time.monotonic() + 10)
    assert not destination.exists()
    assert {path.name for path in tmp_path.iterdir()} == {"archives"}


@pytest.mark.parametrize("input_index", range(4))
@pytest.mark.parametrize("missing", [False, True])
def test_changed_root_build_input_cannot_trigger_acquisition(tmp_path: Path, input_index: int, missing: bool) -> None:
    source = tmp_path / "source"
    manifest = source / PIN_SOURCE
    manifest.parent.mkdir(parents=True)
    document = _manifest()
    manifest.write_bytes(_content(document))
    build = document["providers"]["Linux-x86_64"]["build"]
    inputs = [build["recipe_path"], build["freeze_path"], *(patch["path"] for patch in build["compiler_patches"])]
    for index, relative in enumerate(inputs):
        if index == input_index and missing:
            continue
        body = (_REPO / relative).read_bytes()
        (source / relative).write_bytes(body + b"\n# changed after pinning\n" if index == input_index else body)
    archives, destination = tmp_path / "archives", tmp_path / "destination"
    with pytest.raises((ValueError, FileNotFoundError)):
        prepare_document_providers(
            source,
            archives,
            destination,
            host=_LINUX,
            nix=tmp_path / "must-not-launch",
            deadline=time.monotonic() + 10,
        )
    assert not archives.exists() and not destination.exists()


def test_cli_rejects_malformed_source_before_acquisition(tmp_path: Path) -> None:
    source = tmp_path / "source"
    manifest = source / PIN_SOURCE
    manifest.parent.mkdir(parents=True)
    document = _manifest()
    document["providers"]["Linux-x86_64"]["build"]["compiler"] = "unconstrained"
    manifest.write_bytes(_content(document))
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module("infrastructure.reporting.native_document_preparation",run_name="__main__")',
            str(_REPO),
            "--source-root",
            str(source),
            "--archives",
            str(tmp_path / "archives"),
            "--destination",
            str(tmp_path / "destination"),
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert result.returncode != 0
    assert not (tmp_path / "archives").exists() and not (tmp_path / "destination").exists()


def _elf(interpreter: bytes | None, machine: int = 62) -> bytes:
    count = 1 if interpreter is None else 2
    size = 64 + 56 * count + (0 if interpreter is None else len(interpreter))
    header = struct.pack(
        "<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01" + b"\0" * 9, 3, machine, 1, 0, 64, 0, 0, 64, 56, count, 0, 0, 0
    )
    load = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, size, size, 4096)
    if interpreter is None:
        return header + load
    return (
        header
        + load
        + struct.pack("<IIQQQQQQ", 3, 4, 64 + 56 * count, 0, 0, len(interpreter), len(interpreter), 1)
        + interpreter
    )


@pytest.mark.parametrize(
    "machine,abi,loader",
    [
        (62, "x86_64", "/lib64/ld-linux-x86-64.so.2"),
        (62, "amd64", "/lib64/ld-linux-x86-64.so.2"),
        (183, "aarch64", "/lib/ld-linux-aarch64.so.1"),
        (183, "arm64", "/lib/ld-linux-aarch64.so.1"),
    ],
)
def test_real_elf_interpreter_structure_preserves_both_reviewed_abis(machine: int, abi: str, loader: str) -> None:
    assert glibc_interpreter(_elf(loader.encode() + b"\0", machine), machine=abi) == loader


@pytest.mark.parametrize(
    "body",
    [
        b"#!/bin/sh\nexit 0\n",
        _elf(None),
        _elf(b"/lib/ld-musl-x86_64.so.1\0"),
        _elf(b"/lib64/ld-linux-x86-64.so.2"),
        _elf(b"/lib64/ld-linux-x86-64.so.2\0extra\0"),
    ],
)
def test_static_musl_wrappers_and_malformed_interp_are_not_dynamic_glibc(body: bytes) -> None:
    with pytest.raises(ValueError):
        glibc_interpreter(body, machine="x86_64")


def test_physical_glibc_check_refuses_a_wrapper(tmp_path: Path) -> None:
    wrapper = tmp_path / "pandoc"
    wrapper.write_bytes(b"#!/bin/sh\nprintf 'pandoc 3.11\\n'\n")
    wrapper.chmod(0o755)
    with pytest.raises(ValueError):
        require_glibc_executable(wrapper, machine="x86_64")


@pytest.mark.parametrize("fault", ["root", "duplicate", "machine", "output", "version", "unversioned-basename"])
def test_actual_nix_derivation_cannot_override_source_build_pins(fault: str) -> None:
    build = select_document_provider(_content(_manifest()), _LINUX)["build"]
    path = build["derivation"]
    row = {"system": "x86_64-linux", "outputs": {"out": {"path": build["output"]}}}
    graph = {path: row}
    if fault == "root":
        graph = {path + "-other": row}
    elif fault == "duplicate":
        graph[Path(path).name] = row
    elif fault == "machine":
        row["system"] = "aarch64-linux"
    elif fault == "output":
        row["outputs"]["out"]["path"] += "-other"
    elif fault == "version":
        row["version"] = 99
    else:
        graph = {Path(path).name: row}
    with pytest.raises(ValueError):
        _require_derivation_graph(graph, build)


@pytest.fixture(scope="module")
def store_snapshot():
    before = sys.path[:]
    try:
        return runpy.run_path(str(_REPO / ".github/actions/setup-acceptance-documents/nix_store_snapshot.py"))
    finally:
        sys.path[:] = before


def _snapshot_transport_fixture(tmp_path: Path, store_snapshot):
    # Parser DATA only: never a real database, NAR, client or native admission.
    directory = tmp_path / "transport"
    directory.mkdir()
    body = b"parser-only NAR transport fixture"
    contents = {
        "database.sqlite": b"parser-only database fixture",
        "schema": b"10\n",
        "path-00000.nar.gz": gzip.compress(body, mtime=0),
    }
    for name, content in contents.items():
        (directory / name).write_bytes(content)

    def entry(name):
        return {"file": name, "size": len(contents[name]), "sha256": hashlib.sha256(contents[name]).hexdigest()}

    binding = {"GITHUB_SHA": "a" * 40, "fixture_only": True}
    manifest = {
        "schema": store_snapshot["SCHEMA"],
        "binding": binding,
        "database": entry("database.sqlite"),
        "schema_file": entry("schema"),
        "database_logical_sha256": "b" * 64,
        "paths": [
            {
                **entry("path-00000.nar.gz"),
                "path": "/nix/store/" + "0" * 32 + "-fixture",
                "nar_sha256": hashlib.sha256(body).hexdigest(),
                "nar_size": len(body),
            }
        ],
    }
    content = json.dumps(manifest).encode()
    (directory / "manifest.json").write_bytes(content)
    return directory, content, hashlib.sha256(content).hexdigest(), binding


def test_store_snapshot_refuses_foreign_source(store_snapshot, tmp_path):
    _directory, content, digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    with pytest.raises(ValueError):
        store_snapshot["validate_manifest"](content, digest, {**binding, "GITHUB_SHA": "c" * 40})


def test_store_snapshot_refuses_manifest_not_bound_by_producer(store_snapshot, tmp_path):
    directory, content, digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    altered = content.replace(b'"fixture_only": true', b'"fixture_only": false')
    (directory / "manifest.json").write_bytes(altered)
    sealed = tmp_path / "sealed"
    with pytest.raises(ValueError):
        store_snapshot["seal_snapshot"](directory, sealed, digest, binding)
    assert not sealed.exists()


def test_store_snapshot_refuses_ambiguous_manifest(store_snapshot, tmp_path):
    _directory, content, _digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    altered = content.replace(b'"fixture_only": true', b'"fixture_only": true, "fixture_only": true')
    with pytest.raises(ValueError):
        store_snapshot["validate_manifest"](altered, hashlib.sha256(altered).hexdigest(), binding)


def test_store_snapshot_refuses_escaping_registered_path(store_snapshot, tmp_path):
    _directory, content, _digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    manifest = json.loads(content)
    manifest["paths"][0]["path"] = "/nix/store/../../outside"
    altered = json.dumps(manifest).encode()
    with pytest.raises(ValueError):
        store_snapshot["validate_manifest"](altered, hashlib.sha256(altered).hexdigest(), binding)


def test_store_snapshot_refuses_corrupt_payload_before_store_write(store_snapshot, tmp_path):
    directory, _content, digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    payload = directory / "path-00000.nar.gz"
    original = payload.read_bytes()
    payload.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    sealed = tmp_path / "sealed"
    with pytest.raises(ValueError):
        store_snapshot["seal_snapshot"](directory, sealed, digest, binding)
    assert not sealed.exists()


def test_store_snapshot_refuses_linked_payload(store_snapshot, tmp_path):
    directory, _content, digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    payload = directory / "path-00000.nar.gz"
    outside = tmp_path / "outside"
    payload.rename(outside)
    payload.symlink_to(outside)
    sealed = tmp_path / "sealed"
    with pytest.raises(OSError):
        store_snapshot["seal_snapshot"](directory, sealed, digest, binding)
    assert not sealed.exists()


def test_store_snapshot_refuses_unlisted_payload(store_snapshot, tmp_path):
    directory, _content, digest, binding = _snapshot_transport_fixture(tmp_path, store_snapshot)
    (directory / "unlisted").write_bytes(b"not in the producer roster")
    sealed = tmp_path / "sealed"
    with pytest.raises(ValueError):
        store_snapshot["seal_snapshot"](directory, sealed, digest, binding)
    assert not sealed.exists()


def test_store_metadata_is_immutable_without_following_external_link(store_snapshot, tmp_path):
    tree = tmp_path / "restored"
    tree.mkdir()
    regular, executable = tree / "regular", tree / "executable"
    regular.write_bytes(b"ordinary")
    executable.write_bytes(b"executable")
    executable.chmod(0o755)
    outside = tmp_path / "outside"
    outside.write_bytes(b"must remain untouched")
    outside_before = outside.stat()
    link = tree / "link"
    link.symlink_to(outside)
    try:
        store_snapshot["_canonical_metadata"](tree)
        assert stat.S_IMODE(regular.stat().st_mode) == 0o444
        assert stat.S_IMODE(executable.stat().st_mode) == 0o555
        assert stat.S_IMODE(tree.stat().st_mode) == 0o555
        assert all(path.lstat().st_mtime_ns == 1_000_000_000 for path in (tree, regular, executable, link))
        assert (outside.stat().st_mode, outside.stat().st_mtime_ns) == (
            outside_before.st_mode,
            outside_before.st_mtime_ns,
        )
        assert regular.read_bytes() == b"ordinary" and executable.read_bytes() == b"executable"
        assert outside.read_bytes() == b"must remain untouched"
    finally:
        tree.chmod(0o700)
        for path in (regular, executable):
            path.chmod(0o600)


def test_store_registration_digest_is_order_independent_and_binds_trust(store_snapshot, tmp_path):
    # Real SQLite boundary DATA, not native Nix registrations or science proof.
    schema = """
        CREATE TABLE ValidPaths (
            id INTEGER PRIMARY KEY, path TEXT, hash TEXT, narSize INTEGER,
            ultimate INTEGER, sigs TEXT, ca TEXT);
        CREATE TABLE DerivationOutputs (
            drv INTEGER, id TEXT, path TEXT, PRIMARY KEY(drv,id),
            FOREIGN KEY(drv) REFERENCES ValidPaths(id));
    """
    summaries = []
    for number, order in enumerate(((1, 2), (2, 1))):
        database = tmp_path / f"database-{number}.sqlite"
        with sqlite3.connect(database) as connection:
            connection.executescript(schema)
            for index in order:
                path = "/nix/store/" + str(index) * 32 + "-fixture"
                connection.execute(
                    "INSERT INTO ValidPaths VALUES (?,?,?,?,?,?,?)",
                    (index, path, "sha256:" + "0" * 64, 42, 1, "fixture-signature", None),
                )
                connection.execute("INSERT INTO DerivationOutputs VALUES (?,?,?)", (index, "out", path))
        summaries.append(store_snapshot["_db_info"](database))
    assert summaries[0]["logical_sha256"] == summaries[1]["logical_sha256"]
    with sqlite3.connect(tmp_path / "database-1.sqlite") as connection:
        connection.execute("UPDATE ValidPaths SET sigs=? WHERE id=1", ("different-fixture-signature",))
    changed = store_snapshot["_db_info"](tmp_path / "database-1.sqlite")
    assert changed["logical_sha256"] != summaries[1]["logical_sha256"]


_SNAPSHOT_DATABASE_SCHEMA = """
    CREATE TABLE ValidPaths (
        id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
        path TEXT UNIQUE NOT NULL,
        hash TEXT NOT NULL,
        registrationTime INTEGER NOT NULL,
        deriver TEXT,
        narSize INTEGER,
        ultimate INTEGER,
        sigs TEXT,
        ca TEXT);
    CREATE TABLE Refs (
        referrer INTEGER NOT NULL,
        reference INTEGER NOT NULL,
        PRIMARY KEY (referrer, reference),
        FOREIGN KEY (referrer) REFERENCES ValidPaths(id) ON DELETE CASCADE,
        FOREIGN KEY (reference) REFERENCES ValidPaths(id) ON DELETE RESTRICT);
    CREATE TABLE DerivationOutputs (
        drv INTEGER NOT NULL,
        id TEXT NOT NULL,
        path TEXT,
        PRIMARY KEY (drv, id),
        FOREIGN KEY (drv) REFERENCES ValidPaths(id) ON DELETE CASCADE);
    CREATE TABLE SchemaVersion (version INTEGER NOT NULL);
"""

_SNAPSHOT_LABELS = {
    "output": "pandoc-with-crossref",
    "plan": "plan-to-nix-pkgs",
    "compiler": "ghc-9.12.2",
    "runtime": "runtime-lib",
    "libc": "glibc-2.40",
    "source": "source-a",
    "other_source": "source-b",
    "frozen": "haskell-project-plan-to-nix-pkgs-freeze",
    "generated": "ghc-9.12.2-generated",
    "output_drv": "pandoc-with-crossref.drv",
    "plan_drv": "plan-to-nix-pkgs.drv",
    "compiler_drv": "ghc-9.12.2.drv",
    "bootstrap": "bootstrap-ghc",
    "bootstrap_drv": "bootstrap-ghc.drv",
    "index": "hackage-index",
    "index_drv": "hackage-index.drv",
}

_SNAPSHOT_DERIVERS = {
    "output": "output_drv",
    "plan": "plan_drv",
    "compiler": "compiler_drv",
    "runtime": "output_drv",
    "libc": "compiler_drv",
    "frozen": "plan_drv",
    "generated": "compiler_drv",
    "bootstrap": "bootstrap_drv",
    "index": "index_drv",
}

_SNAPSHOT_OUTPUTS = {
    "output_drv": {"out": "output"},
    "plan_drv": {"freeze": "frozen", "out": "plan"},
    "compiler_drv": {"generated": "generated", "out": "compiler"},
    "bootstrap_drv": {"out": "bootstrap"},
    "index_drv": {"out": "index"},
}

_SNAPSHOT_REFERENCES = {
    "output": ("runtime", "compiler"),
    "runtime": ("libc",),
    "plan": ("runtime",),
    "output_drv": ("source", "compiler_drv"),
    "plan_drv": ("runtime", "compiler_drv"),
    "compiler_drv": ("libc",),
    "bootstrap_drv": ("bootstrap",),
    "index_drv": ("index",),
}


def _snapshot_path(label: str) -> str:
    # Deterministic valid store path for a synthetic registration graph.
    alphabet = "0123456789abcdfghijklmnpqrsvwxyz"
    digest = hashlib.sha256(label.encode()).digest()
    return "/nix/store/" + "".join(alphabet[byte % 32] for byte in digest[:32]) + "-" + label


def _snapshot_database(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    # Registration DATA only: pinned roots, every declared derivation output,
    # their Refs closure and fetched sources; the build-only bootstrap/Hackage
    # rows stay unreachable.
    paths = {key: _snapshot_path(label) for key, label in _SNAPSHOT_LABELS.items()}
    assert len(set(paths.values())) == len(paths)
    database = tmp_path / "complete.sqlite"
    with sqlite3.connect(database) as connection:
        connection.executescript(_SNAPSHOT_DATABASE_SCHEMA)
        connection.execute("INSERT INTO SchemaVersion VALUES (10)")
        for number, (key, path) in enumerate(paths.items(), start=1):
            deriver = paths[_SNAPSHOT_DERIVERS[key]] if key in _SNAPSHOT_DERIVERS else None
            connection.execute(
                "INSERT INTO ValidPaths VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    number,
                    path,
                    "sha256:" + hashlib.sha256(key.encode()).hexdigest(),
                    number,
                    deriver,
                    1000 + number,
                    1,
                    "fixture-signature",
                    None,
                ),
            )
        identifiers = {key: number for number, key in enumerate(paths, start=1)}
        for referrer, references in _SNAPSHOT_REFERENCES.items():
            for reference in references:
                connection.execute("INSERT INTO Refs VALUES (?,?)", (identifiers[referrer], identifiers[reference]))
        for drv, outputs in _SNAPSHOT_OUTPUTS.items():
            for name, key in outputs.items():
                connection.execute("INSERT INTO DerivationOutputs VALUES (?,?,?)", (identifiers[drv], name, paths[key]))
    return database, paths


def _snapshot_entries(rows: list[tuple], selection: list[str]) -> list[dict]:
    registered = {path: (nar_hash, nar_size) for path, nar_hash, nar_size in rows}
    return [
        {
            "file": f"path-{ordinal:05d}.nar.gz",
            "size": 1,
            "sha256": "0" * 64,
            "path": path,
            "nar_sha256": registered[path][0].removeprefix("sha256:"),
            "nar_size": registered[path][1],
        }
        for ordinal, path in enumerate(selection)
    ]


def _snapshot_manifest(store_snapshot, stage: Path, binding: dict, info: dict, entries: list[dict], roots=None):
    def control(name: str, source: Path) -> dict:
        content = source.read_bytes()
        return {"file": name, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}

    manifest = {
        "schema": store_snapshot["SCHEMA"] if roots is None else store_snapshot["SCHEMA_REPLAY"],
        "binding": binding,
        "database": control("database.sqlite", stage / "database.sqlite"),
        "schema_file": control("schema", stage / "schema"),
        "database_logical_sha256": info["logical_sha256"],
        "paths": entries,
    }
    if roots is not None:
        manifest["roots"] = roots
    return manifest


def _snapshot_stage(tmp_path: Path, database: Path) -> Path:
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / "database.sqlite").write_bytes(database.read_bytes())
    (stage / "schema").write_bytes(b"10\n")
    return stage


def _snapshot_pins(paths: dict[str, str]) -> dict[str, str]:
    return {
        "output": paths["output"],
        "plan_output": paths["plan"],
        "compiler_output": paths["compiler"],
        "derivation": paths["output_drv"],
        "compiler_derivation": paths["compiler_drv"],
        "plan_derivation": paths["plan_drv"],
    }


def test_store_snapshot_full_scope_keeps_the_closed_v1_transport(store_snapshot, tmp_path):
    stage = tmp_path / "capture"
    stage.mkdir()
    database_bytes = b"parser-only database fixture"
    schema_bytes = b"10\n"
    (stage / "database.sqlite").write_bytes(database_bytes)
    (stage / "schema").write_bytes(schema_bytes)
    entry = {
        "file": "path-00000.nar.gz",
        "size": 1,
        "sha256": "0" * 64,
        "path": _snapshot_path("pandoc-with-crossref"),
        "nar_sha256": "1" * 64,
        "nar_size": 42,
    }
    binding = {"GITHUB_SHA": "a" * 40, "fixture_only": True}
    database = {"logical_sha256": "b" * 64, "paths": [(entry["path"], "sha256:" + entry["nar_sha256"], 42)]}
    manifest = store_snapshot["_manifest"](stage, binding, database, [entry], None)
    assert manifest == {
        "schema": store_snapshot["SCHEMA"],
        "binding": binding,
        "database": {
            "file": "database.sqlite",
            "size": len(database_bytes),
            "sha256": hashlib.sha256(database_bytes).hexdigest(),
        },
        "schema_file": {
            "file": "schema",
            "size": len(schema_bytes),
            "sha256": hashlib.sha256(schema_bytes).hexdigest(),
        },
        "database_logical_sha256": "b" * 64,
        "paths": [entry],
    }
    content = json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n"
    admitted = store_snapshot["validate_manifest"](content, hashlib.sha256(content).hexdigest(), binding)
    assert admitted["schema"] == store_snapshot["SCHEMA"] and "roots" not in admitted


def test_store_snapshot_provider_pins_are_the_reviewed_configuration(store_snapshot):
    content = (_REPO / PIN_SOURCE).read_bytes()
    build = select_document_provider(content, _LINUX)["build"]
    binding = {"source_inputs": {PIN_SOURCE: hashlib.sha256(content).hexdigest()}}
    assert store_snapshot["_provider_pins"](binding) == {field: build[field] for field in store_snapshot["ROOT_FIELDS"]}
    with pytest.raises(ValueError):
        store_snapshot["_provider_pins"]({"source_inputs": {PIN_SOURCE: "0" * 64}})


def test_store_snapshot_replay_scope_is_the_exact_pinned_closure(store_snapshot, tmp_path):
    database, paths = _snapshot_database(tmp_path)
    pins = _snapshot_pins(paths)
    roots = store_snapshot["_replay_roots"](database, pins)
    assert roots == sorted([*pins.values(), paths["frozen"], paths["generated"], paths["other_source"]])
    assert paths["bootstrap"] not in roots and paths["index"] not in roots
    reached = store_snapshot["_closure"](database, roots)
    assert reached == sorted(
        paths[key]
        for key in (
            "output",
            "plan",
            "compiler",
            "runtime",
            "libc",
            "source",
            "other_source",
            "output_drv",
            "plan_drv",
            "compiler_drv",
            "frozen",
            "generated",
        )
    )
    assert paths["bootstrap"] not in reached and paths["bootstrap_drv"] not in reached
    assert paths["index"] not in reached and paths["index_drv"] not in reached
    with pytest.raises(ValueError):
        store_snapshot["_closure"](database, [_snapshot_path("unregistered")])


def test_store_snapshot_replay_transports_derivation_outputs_dereferenced_at_runtime(store_snapshot, tmp_path):
    # The plan's freeze output is a sibling of `out` with no Refs edge, yet
    # preparation resolves and reads it; the scoped artifact must carry it.
    database, paths = _snapshot_database(tmp_path)
    roots = store_snapshot["_replay_roots"](database, _snapshot_pins(paths))
    reached = store_snapshot["_closure"](database, roots)
    assert paths["frozen"] in roots and paths["generated"] in roots
    assert paths["frozen"] in reached and paths["generated"] in reached
    assert set(paths.values()) - set(reached) == {
        paths["bootstrap"],
        paths["bootstrap_drv"],
        paths["index"],
        paths["index_drv"],
    }


def test_store_snapshot_replay_restore_applies_only_the_genuine_closure(store_snapshot, tmp_path):
    database, paths = _snapshot_database(tmp_path)
    stage = _snapshot_stage(tmp_path, database)
    info = store_snapshot["_db_info"](stage / "database.sqlite")
    roots = store_snapshot["_replay_roots"](stage / "database.sqlite", _snapshot_pins(paths))
    reached = store_snapshot["_closure"](stage / "database.sqlite", roots)
    binding = {"fixture_only": True}
    manifest = _snapshot_manifest(
        store_snapshot, stage, binding, info, _snapshot_entries(info["paths"], reached), roots
    )
    content = json.dumps(manifest).encode()
    admitted = store_snapshot["validate_manifest"](content, hashlib.sha256(content).hexdigest(), binding)
    applied = store_snapshot["_verify_registration"](admitted, info, stage)
    assert applied == stage / "replay.sqlite"
    applied_info = store_snapshot["_db_info"](applied)
    assert [path for path, _nar_hash, _nar_size in applied_info["paths"]] == reached
    # The complete producer registrations stay unchanged as the custody anchor.
    assert store_snapshot["_db_info"](stage / "database.sqlite") == info
    columns = "path,hash,registrationTime,deriver,narSize,ultimate,sigs,ca"
    with sqlite3.connect(applied) as filtered, sqlite3.connect(stage / "database.sqlite") as complete:
        assert filtered.execute("SELECT COUNT(*) FROM Refs").fetchone() == (9,)
        assert filtered.execute("SELECT COUNT(*) FROM DerivationOutputs").fetchone() == (5,)
        assert filtered.execute("PRAGMA foreign_key_check").fetchall() == []
        retained = filtered.execute(f"SELECT {columns} FROM ValidPaths ORDER BY path").fetchall()
        assert retained == [
            row for row in complete.execute(f"SELECT {columns} FROM ValidPaths ORDER BY path") if row[0] in reached
        ]
    destination = tmp_path / "destination.sqlite"
    store_snapshot["_backup"](applied, destination, standalone=False)
    assert store_snapshot["_db_info"](destination)["logical_sha256"] == applied_info["logical_sha256"]


def test_store_snapshot_v1_artifact_still_restores_complete_registrations(store_snapshot, tmp_path):
    database, _paths = _snapshot_database(tmp_path)
    stage = _snapshot_stage(tmp_path, database)
    info = store_snapshot["_db_info"](stage / "database.sqlite")
    rows = [path for path, _nar_hash, _nar_size in info["paths"]]
    binding = {"fixture_only": True}
    manifest = _snapshot_manifest(store_snapshot, stage, binding, info, _snapshot_entries(info["paths"], rows))
    content = json.dumps(manifest).encode()
    admitted = store_snapshot["validate_manifest"](content, hashlib.sha256(content).hexdigest(), binding)
    applied = store_snapshot["_verify_registration"](admitted, info, stage)
    assert applied == stage / "database.sqlite"
    assert store_snapshot["_db_info"](applied)["paths"] == info["paths"]


def test_store_snapshot_refuses_replay_payload_that_is_not_the_exact_closure(store_snapshot, tmp_path):
    database, paths = _snapshot_database(tmp_path)
    stage = _snapshot_stage(tmp_path, database)
    info = store_snapshot["_db_info"](stage / "database.sqlite")
    roots = store_snapshot["_replay_roots"](stage / "database.sqlite", _snapshot_pins(paths))
    reached = store_snapshot["_closure"](stage / "database.sqlite", roots)
    binding = {"fixture_only": True}
    manifest = _snapshot_manifest(
        store_snapshot, stage, binding, info, _snapshot_entries(info["paths"], reached), roots
    )
    content = json.dumps(manifest).encode()
    admitted = store_snapshot["validate_manifest"](content, hashlib.sha256(content).hexdigest(), binding)
    omitted = [path for path in reached if path != paths["libc"]]
    with pytest.raises(ValueError):
        store_snapshot["_verify_registration"](
            {**admitted, "paths": _snapshot_entries(info["paths"], omitted)}, info, stage
        )
    extra = sorted([*reached, paths["bootstrap"]])
    with pytest.raises(ValueError):
        store_snapshot["_verify_registration"](
            {**admitted, "paths": _snapshot_entries(info["paths"], extra)}, info, stage
        )
    for altered in (
        {**admitted, "roots": [paths["bootstrap"]]},
        {key: value for key, value in admitted.items() if key != "roots"},
        {**admitted, "schema": "template-same-run-nix-store/v3"},
    ):
        altered_content = json.dumps(altered).encode()
        with pytest.raises(ValueError):
            store_snapshot["validate_manifest"](altered_content, hashlib.sha256(altered_content).hexdigest(), binding)
