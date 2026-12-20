"""Direct tests for ``roadmap_tracks.fixed_point``.

The semantic fixed point rewrites the full generated-artifact surface, so
every writing test runs against an isolated project-tree copy (see
``direct_recompute_support``). This keeps the module's coverage independent of
whether the tracked snapshot happens to read as stale on a given CI leg.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from roadmap_tracks.fixed_point import (
    FINGERPRINT_CACHE,
    _cached_fingerprint_matches,
    _confined_path_state,
    _existing_fixed_point_paths,
    _fingerprint,
    _observed_output_rels,
    _refresh_animation_outputs,
    _source_input_sha256,
    _validate_fixed_point,
    _write_fingerprint_cache,
    run_semantic_fixed_point,
)
from roadmap_tracks.sheaf_track_validation import validate_sheaf_track_artifacts

from direct_recompute_support import copy_project_tree


@pytest.fixture(scope="module")
def copied_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return copy_project_tree(tmp_path_factory.mktemp("fixed_point_tree"))


def _observed_output_snapshot(root: Path) -> dict[str, bytes | None]:
    return {
        relative: (root / relative).read_bytes() if (root / relative).is_file() else None
        for relative in _observed_output_rels(root)
    }


@pytest.fixture(scope="module")
def settled_convergence_root(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[Path, dict[str, bytes | None]]:
    """Return one forced, byte-snapshotted fixed-point tree."""
    root = copy_project_tree(tmp_path_factory.mktemp("fixed_point_convergence") / "convergence-project")
    (root / FINGERPRINT_CACHE).unlink(missing_ok=True)
    run_semantic_fixed_point(root, require_analysis_outputs=False)
    return root, _observed_output_snapshot(root)


def test_generation_inputs_are_local_and_rechecked_by_content(tmp_path: Path) -> None:
    from contextvars import copy_context

    from template_active_inference.yaml_io import hold_yaml_inputs, load_yaml

    path = tmp_path / "tracks.yaml"
    other = tmp_path / "other" / "tracks.yaml"
    other.parent.mkdir()
    other.write_bytes(b"tracks: [other]\n")
    path.write_bytes(b"tracks: [first]\n")
    before = path.stat()
    with pytest.raises(RuntimeError, match="authored YAML changed"):
        with hold_yaml_inputs(tmp_path):
            copied = copy_context()
            load_yaml(path)["tracks"].append("extra")
            path.write_bytes(b"tracks: [later]\n")
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
            assert load_yaml(path) == {"tracks": ["first"]}
            assert load_yaml(other) == {"tracks": ["other"]}
    assert load_yaml(path) == {"tracks": ["later"]}
    assert copied.run(load_yaml, path) == {"tracks": ["later"]}
    with hold_yaml_inputs(tmp_path):
        copied = copy_context()
        assert load_yaml(path) == {"tracks": ["later"]}
        path.unlink()
        path.write_bytes(b"tracks: [later]\n")
    path.write_bytes(b"tracks: [final]\n")
    assert copied.run(load_yaml, path) == {"tracks": ["final"]}


def test_contract_refresh_binds_the_final_attestation(tmp_path: Path) -> None:
    from roadmap_tracks.fixed_point import _write_contract_artifacts
    from roadmap_tracks.sheaf_tracks import build_artifact_provenance

    root = copy_project_tree(tmp_path / "contract")
    attestation = root / "output" / "reports" / "release_attestation.json"
    attestation.write_text("{}\n", encoding="utf-8")
    paths = _write_contract_artifacts(root)
    assert json.loads(attestation.read_bytes())["schema"] == "template_active_inference.release_attestation.v1"
    provenance = json.loads(paths["provenance"].read_bytes())
    assert provenance == build_artifact_provenance(root)
    rows = [row for row in provenance["rows"] if row["path"] == attestation.relative_to(root).as_posix()]
    assert [row["sha256"] for row in rows] == [hashlib.sha256(attestation.read_bytes()).hexdigest()]


def test_fingerprint_is_deterministic_and_content_sensitive(copied_root: Path) -> None:
    first = _fingerprint(copied_root)
    assert first == _fingerprint(copied_root)
    probe = copied_root / "output" / "data" / "manuscript_variables.json"
    original = probe.read_bytes()
    try:
        probe.write_bytes(original + b"\n")
        assert _fingerprint(copied_root) != first
    finally:
        probe.write_bytes(original)
    assert _fingerprint(copied_root) == first


def test_fingerprint_tracks_rendered_figure_paths_and_raw_bytes(copied_root: Path) -> None:
    first = _fingerprint(copied_root)
    png = copied_root / "output" / "figures" / "ising_mi_curve.png"
    original = png.read_bytes()
    added_gif = copied_root / "output" / "figures" / "fingerprint_probe.gif"
    try:
        with Image.open(io.BytesIO(original)) as image:
            image.load()
            original_mode = image.mode
            original_size = image.size
            original_pixels = image.tobytes()
            recompressed_buffer = io.BytesIO()
            image.save(recompressed_buffer, format="PNG", compress_level=1, optimize=False)
        recompressed = recompressed_buffer.getvalue()
        assert recompressed != original, "recompression fixture must change the deposited bytes"
        png.write_bytes(recompressed)
        with Image.open(png) as image:
            image.load()
            assert (image.mode, image.size, image.tobytes()) == (original_mode, original_size, original_pixels)
        assert _fingerprint(copied_root) != first

        png.write_bytes(original)
        assert _fingerprint(copied_root) == first

        with Image.open(io.BytesIO(original)) as image:
            edited = image.convert("RGBA")
        pixel = edited.getpixel((0, 0))
        edited.putpixel((0, 0), (255 - pixel[0], pixel[1], pixel[2], pixel[3]))
        pixel_buffer = io.BytesIO()
        edited.save(pixel_buffer, format="PNG")
        png.write_bytes(pixel_buffer.getvalue())
        assert _fingerprint(copied_root) != first

        png.write_bytes(original)
        png.unlink()
        assert _fingerprint(copied_root) != first
        png.write_bytes(original)
        assert _fingerprint(copied_root) == first

        Image.new("RGB", (2, 2), (10, 20, 30)).save(added_gif, format="GIF")
        with_gif = _fingerprint(copied_root)
        assert with_gif != first
        added_gif.unlink()
        assert _fingerprint(copied_root) == first
    finally:
        png.write_bytes(original)
        added_gif.unlink(missing_ok=True)
    assert _fingerprint(copied_root) == first


def test_fingerprint_tracks_generation_source_bytes(copied_root: Path) -> None:
    first = _fingerprint(copied_root)
    sources = (
        copied_root / "src" / "manuscript" / "sheaf" / "layers_report.py",
        copied_root / "tests" / "test_layers_report.py",
    )
    for source in sources:
        original = source.read_bytes()
        try:
            source.write_bytes(original + b"\n")
            assert _fingerprint(copied_root) != first, source
        finally:
            source.write_bytes(original)
    assert _fingerprint(copied_root) == first


def test_generation_source_hash_ignores_only_direct_src_installation_metadata(tmp_path: Path) -> None:
    """Local setuptools metadata cannot change the authored-source binding."""
    authored_paths = (
        tmp_path / "src" / "authored.py",
        tmp_path / "lean" / "lean-toolchain",
        tmp_path / "data" / "authored.egg-info" / "witness.txt",
        tmp_path / "src" / "package" / "nested.egg-info" / "witness.txt",
    )
    for path in authored_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("authored input\n")
    initial = _source_input_sha256(tmp_path)
    metadata = tmp_path / "src" / "template_active_inference.egg-info"
    metadata.mkdir()
    record = metadata / "SOURCES.txt"
    record.write_text("local installed members\n")
    assert _source_input_sha256(tmp_path) == initial
    record.write_text("changed local installed members\n")
    assert _source_input_sha256(tmp_path) == initial
    record.unlink()
    metadata.rmdir()
    assert _source_input_sha256(tmp_path) == initial
    for path in authored_paths:
        original = path.read_bytes()
        path.write_bytes(original + b"changed\n")
        assert _source_input_sha256(tmp_path) != initial, path
        path.write_bytes(original)
        assert _source_input_sha256(tmp_path) == initial


def test_generation_source_hash_refuses_linked_direct_src_metadata(tmp_path: Path) -> None:
    """Installation metadata names cannot waive the existing symlink refusal."""
    source = tmp_path / "src"
    source.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "SOURCES.txt"
    sentinel.write_text("outside source remains unchanged\n")
    (source / "redirect.egg-info").symlink_to(outside, target_is_directory=True)
    with pytest.raises(RuntimeError, match="must not contain symlinks"):
        _source_input_sha256(tmp_path)
    assert sentinel.read_text() == "outside source remains unchanged\n"


def test_generation_source_hash_excludes_only_declared_lean_runtime(tmp_path: Path) -> None:
    lean = tmp_path / "lean"
    lean.mkdir()
    declaration = lean / "lakefile.lean"
    declaration.write_text("import Lake\nopen Lake DSL\npackage witness\n")
    pin = lean / "lean-toolchain"
    pin.write_text("leanprover/lean4:v4.35.0\n")
    authored = lean / "Witness.lean"
    authored.write_text("theorem witness : True := True.intro\n")
    initial = _source_input_sha256(tmp_path)
    runtime = lean / ".lake"
    runtime.mkdir()
    setup = runtime / "Witness.setup.json"
    setup.write_text(json.dumps({"importArts": {"Witness": [["/old/checkout/Witness.olean"]]}}))
    assert _source_input_sha256(tmp_path) == initial
    setup.write_text(json.dumps({"importArts": {"Witness": [["/new/checkout/Witness.olean"]]}}))
    assert _source_input_sha256(tmp_path) == initial
    for source in (declaration, pin, authored):
        original = source.read_bytes()
        source.write_bytes(original + b"\n")
        assert _source_input_sha256(tmp_path) != initial
        source.write_bytes(original)
        assert _source_input_sha256(tmp_path) == initial
    declaration.unlink()
    undeclared = _source_input_sha256(tmp_path)
    setup.write_text("changed undeclared input\n")
    assert _source_input_sha256(tmp_path) != undeclared


@pytest.mark.parametrize("relative", ("data/.lake", "lean/nested/.lake"))
def test_generation_source_hash_retains_other_lake_trees(tmp_path: Path, relative: str) -> None:
    (tmp_path / "lean").mkdir()
    (tmp_path / "lean/lakefile.lean").write_text("import Lake\n")
    nested = tmp_path / relative
    nested.mkdir(parents=True)
    witness = nested / "witness.json"
    witness.write_text("first\n")
    initial = _source_input_sha256(tmp_path)
    witness.write_text("second\n")
    assert _source_input_sha256(tmp_path) != initial


@pytest.mark.parametrize("linked", ("declaration", "runtime", "parent"))
def test_generation_source_hash_refuses_linked_lean_runtime_paths(tmp_path: Path, linked: str) -> None:
    root = tmp_path / "project"
    lean = root / "lean"
    lean.mkdir(parents=True)
    declaration = lean / "lakefile.lean"
    declaration.write_text("import Lake\n")
    runtime = lean / ".lake"
    runtime.mkdir()
    (runtime / "witness.json").write_text("local\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "witness.json"
    sentinel.write_text("outside remains unchanged\n")
    if linked == "declaration":
        declaration.unlink()
        declaration.symlink_to(sentinel)
    elif linked == "runtime":
        (runtime / "witness.json").unlink()
        runtime.rmdir()
        runtime.symlink_to(outside, target_is_directory=True)
    else:
        physical = root / "physical-lean"
        lean.rename(physical)
        lean.symlink_to(physical, target_is_directory=True)
    with pytest.raises(RuntimeError, match="must not contain symlinks"):
        _source_input_sha256(root)
    assert sentinel.read_text() == "outside remains unchanged\n"


def test_generation_source_hash_never_traverses_declared_lean_runtime(tmp_path: Path) -> None:
    lean = tmp_path / "lean"
    runtime = lean / ".lake"
    runtime.mkdir(parents=True)
    (lean / "lakefile.lean").write_text("import Lake\n")
    (runtime / "witness.json").write_text("must not read\n")
    probe = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from roadmap_tracks.fixed_point import _source_input_sha256
root = Path(sys.argv[1])
runtime = root / 'lean' / '.lake'
def audit(event, args):
    if event in {'open', 'os.scandir'} and args and isinstance(args[0], (str, bytes)):
        path = Path(args[0])
        if path == runtime or runtime in path.parents:
            raise AssertionError('declared runtime was traversed')
sys.addaudithook(audit)
print(_source_input_sha256(root))
"""
    source = Path(__file__).resolve().parents[1] / "src"
    result = subprocess.run(
        [sys.executable, "-I", "-c", probe, str(tmp_path), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == _source_input_sha256(tmp_path)


def test_fingerprint_tracks_complete_registry_derived_output_inventory(copied_root: Path) -> None:
    first = _fingerprint(copied_root)
    state_only = {"output/pdf/template_active_inference_combined.pdf", "output/web/index.html"}
    for relative in _observed_output_rels(copied_root):
        report = copied_root / relative
        if report.is_file():
            original = report.read_bytes()
            try:
                report.unlink()
                assert _fingerprint(copied_root) != first, relative
                report.write_bytes(original + b"\n")
                if relative in state_only:
                    assert _fingerprint(copied_root) == first, relative
                else:
                    assert _fingerprint(copied_root) != first, relative
            finally:
                report.write_bytes(original)
        else:
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text("introduced negative-evidence sentinel\n", encoding="utf-8")
            try:
                assert _fingerprint(copied_root) != first, relative
            finally:
                report.unlink()
    assert _fingerprint(copied_root) == first


def test_fingerprint_tracks_hydrated_auxiliary_membership(copied_root: Path) -> None:
    first = _fingerprint(copied_root)
    for relative in ("output/manuscript/config.yaml", "output/manuscript/references.bib"):
        path = copied_root / relative
        original = path.read_bytes()
        try:
            path.unlink()
            assert _fingerprint(copied_root) != first
            path.write_bytes(original + b"\n")
            assert _fingerprint(copied_root) != first
        finally:
            path.write_bytes(original)
    extra = copied_root / "output" / "manuscript" / "stale-extra.bib"
    extra.write_text("@misc{stale}\n", encoding="utf-8")
    try:
        assert _fingerprint(copied_root) != first
    finally:
        extra.unlink()
    assert _fingerprint(copied_root) == first


def test_fingerprint_is_stable_across_real_git_commits_without_input_change(tmp_path: Path) -> None:
    root = copy_project_tree(tmp_path / "git-project")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "Fixed Point Test"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "fixed-point@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "initial"], check=True)
    before = _fingerprint(root)
    subprocess.run(["git", "-C", str(root), "commit", "--allow-empty", "-qm", "identity-only"], check=True)
    assert _fingerprint(root) == before


@pytest.mark.parametrize(
    "relative",
    [
        "src/manuscript/sheaf/layers_report.py",
        "output/data/artifact_provenance.json",
        "output/manuscript/config.yaml",
        "output/manuscript/references.bib",
        "output/figures/ising_mi_curve.png",
    ],
)
def test_fingerprint_rejects_symlinked_observed_leaf(copied_root: Path, tmp_path: Path, relative: str) -> None:
    path = copied_root / relative
    original = path.read_bytes()
    outside = tmp_path / relative.replace("/", "-")
    outside.write_bytes(original)
    path.unlink()
    path.symlink_to(outside)
    try:
        with pytest.raises(RuntimeError, match="must not contain symlinks"):
            _fingerprint(copied_root)
        assert outside.read_bytes() == original
    finally:
        path.unlink()
        path.write_bytes(original)


def test_fingerprint_rejects_symlinked_parent_and_wrong_file_type(copied_root: Path, tmp_path: Path) -> None:
    parent = copied_root / "src" / "manuscript" / "sheaf"
    real_parent = copied_root / "src" / "manuscript" / "sheaf-real"
    parent.rename(real_parent)
    parent.symlink_to(real_parent, target_is_directory=True)
    try:
        with pytest.raises(RuntimeError, match="must not contain symlinks"):
            _fingerprint(copied_root)
    finally:
        parent.unlink()
        real_parent.rename(parent)

    report = copied_root / "output" / "data" / "artifact_provenance.json"
    original = report.read_bytes()
    report.unlink()
    report.mkdir()
    try:
        with pytest.raises(RuntimeError, match="observed file is a directory"):
            _fingerprint(copied_root)
    finally:
        report.rmdir()
        report.write_bytes(original)

    outside = tmp_path / "outside"
    outside.write_text("unchanged", encoding="utf-8")
    for relative in ("../outside", str(outside)):
        with pytest.raises(RuntimeError, match="normalized project-relative"):
            _confined_path_state(copied_root, relative)
    assert outside.read_text(encoding="utf-8") == "unchanged"


def test_only_exact_cache_match_allows_fast_path(copied_root: Path) -> None:
    cache_path = copied_root / FINGERPRINT_CACHE
    cache_path.unlink(missing_ok=True)
    current = _fingerprint(copied_root)
    assert not _cached_fingerprint_matches(copied_root, current)

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    _write_fingerprint_cache(copied_root, "stale")
    assert not _cached_fingerprint_matches(copied_root, current)

    cache_path.write_bytes(b"\xff")
    assert not _cached_fingerprint_matches(copied_root, current)

    _write_fingerprint_cache(copied_root, current)
    assert _cached_fingerprint_matches(copied_root, current)


def test_fingerprint_cache_rejects_symlink(copied_root: Path, tmp_path: Path) -> None:
    cache_path = copied_root / FINGERPRINT_CACHE
    cache_path.unlink(missing_ok=True)
    outside = tmp_path / "outside-cache"
    outside.write_text("outside", encoding="utf-8")
    cache_path.symlink_to(outside)
    try:
        with pytest.raises(RuntimeError, match="cache path must not contain symlinks"):
            _cached_fingerprint_matches(copied_root, _fingerprint(copied_root))
        with pytest.raises(RuntimeError, match="cache path must not contain symlinks"):
            _write_fingerprint_cache(copied_root, "replacement")
        assert outside.read_text(encoding="utf-8") == "outside"
    finally:
        cache_path.unlink(missing_ok=True)


def test_refresh_animation_outputs_tolerates_missing_inputs(tmp_path: Path) -> None:
    paths = _refresh_animation_outputs(tmp_path)
    assert paths == {}


def test_fixed_point_rejects_nonpositive_pass_budget(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="max_passes must be at least 2"):
        run_semantic_fixed_point(tmp_path, max_passes=1)


@pytest.mark.slow
@pytest.mark.timeout(2400)
def test_forced_settlement_is_byte_idempotent(
    settled_convergence_root: tuple[Path, dict[str, bytes | None]],
    tmp_path: Path,
) -> None:
    root, first = settled_convergence_root
    source_before = {path: (path.read_bytes(), path.stat()) for path in (root / "manuscript").glob("*.md")}
    (root / FINGERPRINT_CACHE).unlink(missing_ok=True)
    run_semantic_fixed_point(root, require_analysis_outputs=False)
    assert _observed_output_snapshot(root) == first
    assert _validate_fixed_point(root) == []
    for path, (body, before) in source_before.items():
        assert path.read_bytes() == body
        after = path.stat()
        for field in ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns"):
            assert getattr(after, field) == getattr(before, field), path

    def assert_forgery_rejected(relative: str, mutate, expected_issue: str) -> None:
        path = root / relative
        original = path.read_bytes()
        try:
            payload = json.loads(original)
            mutate(payload)
            path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            assert any(expected_issue in issue for issue in _validate_fixed_point(root))
        finally:
            path.write_bytes(original)
        assert _validate_fixed_point(root) == []

    def assert_external_path_forgery_rejected(
        relative: str,
        mutate,
        expected_issue: str,
        external: Path,
    ) -> None:
        path = root / relative
        original = path.read_bytes()
        external_original = external.read_bytes()
        external_mode = stat.S_IMODE(external.stat().st_mode)
        try:
            payload = json.loads(original)
            mutate(payload)
            path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            # A validator that follows the forged absolute/traversal/symlink path
            # raises here for an unreadable target. The safe validator rejects the
            # saved row from canonical live membership before any target access.
            external.chmod(0)
            issues = validate_sheaf_track_artifacts(root)
            assert any(expected_issue in issue for issue in issues)
        finally:
            external.chmod(external_mode)
            path.write_bytes(original)
        assert external.read_bytes() == external_original
        assert validate_sheaf_track_artifacts(root) == []

    def forge_provenance_exclusion(payload: dict) -> None:
        row = next(row for row in payload["rows"] if row["artifact"] == "output/data/parameter_sweep.csv")
        row.update(
            cycle_excluded=True,
            hash_checked=False,
            hash_authority="output/reports/artifact_manifest.json",
            sha256="",
            content_sha256="",
            size_bytes=0,
        )

    def forge_contract_exclusion(payload: dict) -> None:
        row = next(row for row in payload["rows"] if row["artifact"] == "output/data/parameter_sweep.csv")
        row.update(freshness_cycle_excluded=True, source_sha256="", copied_sha256="")

    def forge_provenance_membership(payload: dict) -> None:
        rel = "output/data/analysis_statistics.json"
        payload["rows"] = [row for row in payload["rows"] if row["artifact"] != rel]
        payload["artifacts"].pop(rel)
        payload["artifact_count"] = len(payload["rows"])

    def forge_replay_truncation(payload: dict) -> None:
        row = next(row for row in payload["rows"] if row["hash_checked_artifacts"])
        rel = row["hash_checked_artifacts"].pop()
        row["artifacts"].remove(rel)
        row["output_hashes"].pop(rel)
        row["artifact_count"] = len(row["artifacts"])

    def forge_contract_copy_binding(payload: dict) -> None:
        row = payload["rows"][0]
        row.update(copied_path="../../forged", copied_status="matched", copied_exists=True, copied_parity_ok=True)

    def forge_release_structure(payload: dict) -> None:
        payload["rows"][0]["required_deliverable"] = False
        payload["copied_output_parity"]["rows"][0]["copied_path"] = "../../forged"
        payload["bundle_hash"] = "0" * 64

    def forge_release_note(payload: dict) -> None:
        row = next(row for row in payload["rows"] if row["note_id"] == "validation_report_all_passed")
        row["claim"] = "forged"
        row["authority"] = "forged"

    def forge_semantic_json_type(payload: dict) -> None:
        assert payload["manuscript_variables"]["semantic_ok"] is True
        payload["manuscript_variables"]["semantic_ok"] = 1

    def forge_release_json_type(payload: dict) -> None:
        row = payload["rows"][0]
        assert row["required_deliverable"] is True
        row["required_deliverable"] = 1

    absolute_external = tmp_path / "absolute-validator-target.bin"
    traversal_external = tmp_path / "traversal-validator-target.bin"
    symlink_external = tmp_path / "symlink-validator-target.bin"
    absolute_external.write_bytes(b"absolute target must remain unread and unchanged\n")
    traversal_external.write_bytes(b"traversal target must remain unread and unchanged\n")
    symlink_external.write_bytes(b"symlink target must remain unread and unchanged\n")
    symlink_rel = "output/data/validator-external-link.bin"
    symlink_path = root / symlink_rel
    symlink_path.symlink_to(symlink_external)

    def forge_provenance_absolute_path(payload: dict) -> None:
        row = next(row for row in payload["rows"] if row["hash_checked"])
        row["artifact"] = absolute_external.as_posix()

    def forge_replay_traversal_path(payload: dict) -> None:
        row = next(row for row in payload["rows"] if row["hash_checked_artifacts"])
        old_rel = row["hash_checked_artifacts"][0]
        traversal_rel = "../traversal-validator-target.bin"
        artifact_index = row["artifacts"].index(old_rel)
        row["artifacts"][artifact_index] = traversal_rel
        row["hash_checked_artifacts"] = sorted(set(row["artifacts"]) - set(row["cycle_excluded_artifacts"]))
        old_hash = row["output_hashes"].pop(old_rel)
        row["output_hashes"][traversal_rel] = old_hash

    def forge_release_symlink_path(payload: dict) -> None:
        row = next(row for row in payload["rows"] if not row["hash_cycle_excluded"])
        row["artifact"] = symlink_rel

    assert_forgery_rejected(
        "output/data/artifact_provenance.json",
        forge_provenance_exclusion,
        "artifact_provenance.json has incomplete provenance rows or bundles",
    )
    assert_forgery_rejected(
        "output/data/artifact_contract_index.json",
        forge_contract_exclusion,
        "artifact_contract_index.json has incomplete or stale artifact contract rows",
    )
    assert_forgery_rejected(
        "output/data/artifact_provenance.json",
        forge_provenance_membership,
        "artifact_provenance.json has incomplete provenance rows or bundles",
    )
    assert_forgery_rejected(
        "output/reports/replay_matrix.json",
        forge_replay_truncation,
        "replay_matrix.json hash eligibility partition is stale or forged",
    )
    assert_forgery_rejected(
        "output/data/artifact_contract_index.json",
        forge_contract_copy_binding,
        "artifact_contract_index.json has incomplete or stale artifact contract rows",
    )
    assert_forgery_rejected(
        "output/reports/release_bundle_manifest.json",
        forge_release_structure,
        "release_bundle_manifest.json is missing required deliverables",
    )
    assert_forgery_rejected(
        "output/reports/release_notes_evidence.json",
        forge_release_note,
        "release_notes_evidence.json has unsupported notes",
    )
    assert_forgery_rejected(
        "output/data/sheaf_gluing_certificate.json",
        forge_semantic_json_type,
        "stale relative to live semantic fields",
    )
    assert_forgery_rejected(
        "output/reports/release_bundle_manifest.json",
        forge_release_json_type,
        "release_bundle_manifest.json is missing required deliverables",
    )
    assert_external_path_forgery_rejected(
        "output/data/artifact_provenance.json",
        forge_provenance_absolute_path,
        "artifact_provenance.json has incomplete provenance rows or bundles",
        absolute_external,
    )
    assert_external_path_forgery_rejected(
        "output/reports/replay_matrix.json",
        forge_replay_traversal_path,
        "replay_matrix.json hash eligibility partition is stale or forged",
        traversal_external,
    )
    try:
        assert_external_path_forgery_rejected(
            "output/reports/release_bundle_manifest.json",
            forge_release_symlink_path,
            "release_bundle_manifest.json is missing required deliverables",
            symlink_external,
        )
    finally:
        symlink_path.unlink(missing_ok=True)


@pytest.mark.slow
@pytest.mark.timeout(1200)
def test_fast_path_returns_existing_paths_when_valid(
    settled_convergence_root: tuple[Path, dict[str, bytes | None]],
) -> None:
    # The shared fixture is settled from this platform's live builders. This
    # call must therefore take the validated fast path without rewriting.
    root, _ = settled_convergence_root
    assert _validate_fixed_point(root) == []
    fingerprint_before = _fingerprint(root)
    paths = run_semantic_fixed_point(root, require_analysis_outputs=False)
    expected = {key: path.resolve() for key, path in _existing_fixed_point_paths(root).items()}
    assert {key: path.resolve() for key, path in paths.items()} == expected
    assert paths, "fast path must report the existing artifact paths"
    for key, path in paths.items():
        assert path.exists(), key
    assert _fingerprint(root) == fingerprint_before, "fast path must not rewrite artifacts"


@pytest.mark.slow
@pytest.mark.timeout(1200)
def test_missing_figure_registry_triggers_full_settlement(tmp_path: Path) -> None:
    root = copy_project_tree(tmp_path / "missing-registry-project")
    run_semantic_fixed_point(root, require_analysis_outputs=False)
    outputs_before = _observed_output_snapshot(root)
    source_before = {path: (path.read_bytes(), path.stat()) for path in (root / "manuscript").glob("*.md")}
    registry_path = root / "output" / "figures" / "figure_registry.json"
    registry_path.unlink()
    assert "missing output/figures/figure_registry.json" in _validate_fixed_point(root)

    paths = run_semantic_fixed_point(root, require_analysis_outputs=False)

    assert paths["figure_registry"] == registry_path
    assert registry_path.is_file()
    assert "{{" not in registry_path.read_text(encoding="utf-8")
    assert _validate_fixed_point(root) == []
    assert _observed_output_snapshot(root) == outputs_before
    for path, (body, before) in source_before.items():
        assert path.read_bytes() == body
        after = path.stat()
        for field in ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns"):
            assert getattr(after, field) == getattr(before, field), path


@pytest.mark.slow
@pytest.mark.timeout(1200)
def test_stale_artifact_triggers_full_settlement(copied_root: Path) -> None:
    target = copied_root / "output" / "data" / "interop_roundtrip_report.json"
    target.unlink()
    assert _validate_fixed_point(copied_root) != []
    # Production default budget: a leg whose floats drift (py3.10) may need a
    # third settlement pass, and an exhausted budget raises instead of degrading.
    paths = run_semantic_fixed_point(copied_root, require_analysis_outputs=False, max_passes=4)
    assert paths, "settlement must report written artifact paths"
    assert target.is_file(), "the deleted artifact must be regenerated"
    assert _validate_fixed_point(copied_root) == []
    model_checking = copied_root / "output" / "reports" / "model_checking_witnesses.json"
    assert json.loads(model_checking.read_text(encoding="utf-8"))["witness_count"] == 12
    expected = {key: path.resolve() for key, path in _existing_fixed_point_paths(copied_root).items()}
    assert {key: path.resolve() for key, path in paths.items()} == expected


def test_sheaf_track_writer_writes_canonical_artifacts(copied_root: Path) -> None:
    """The non-finalize multi-phase writer must emit canonical sheaf artifacts.

    Exercises ``sheaf_tracks_write.write_sheaf_track_artifacts(finalize=False)``
    directly against an isolated copy so the tracked snapshot is never
    rewritten. This is the convergence-loop writer body; it previously ran
    only when a gate rebuilt state, which is why ``sheaf_tracks_write`` was
    nearly uncovered.
    """
    from roadmap_tracks.sheaf_tracks_write import write_sheaf_track_artifacts

    paths = write_sheaf_track_artifacts(copied_root, finalize=False)
    assert paths, "the writer must report emitted artifact paths"
    for key in ("sensitivity", "uncertainty", "counterexample", "release_bundle"):
        assert key in paths, f"expected canonical artifact '{key}' in writer output"
        assert paths[key].is_file(), f"{key} artifact must exist on disk"


def test_semantic_core_writer_returns_certificate_paths(copied_root: Path) -> None:
    """``_write_semantic_core`` must return certificate/crosswalk paths.

    Regression control for the latent ImportError: the module used to import
    a non-existent ``write_semantic_outputs`` name and could never have run.
    """
    from roadmap_tracks.fixed_point import _write_semantic_core

    paths = _write_semantic_core(copied_root)
    assert "certificate" in paths
    assert "crosswalk" in paths
    assert paths["certificate"].is_file()
    assert paths["crosswalk"].is_file()


def test_sheaf_owned_writer_returns_coverage_matrix(copied_root: Path) -> None:
    """``_write_sheaf_owned_artifacts`` must return a dict keyed by path.

    Regression control for the latent TypeError: the function used to return
    a bare ``Path`` where the caller expects ``dict[str, Path]`` (the full
    convergence loop crashed with ``'PosixPath' object is not iterable``).
    """
    from roadmap_tracks.fixed_point import _write_sheaf_owned_artifacts

    paths = _write_sheaf_owned_artifacts(copied_root)
    assert isinstance(paths, dict)
    assert "coverage_matrix" in paths
    assert paths["coverage_matrix"].is_file()


def test_unfixable_source_defect_raises_instead_of_converging(
    copied_root: Path,
) -> None:
    """Negative control: the fixed point must FAIL, not launder, an unfixable defect.

    Corrupting a SOURCE contract (an ontology annotation with no variable
    declaration in a tracked GNN model) means every settlement pass rebuilds
    artifacts that still fail validation — writers regenerate outputs from the
    corrupted source, so no number of passes can converge. A fixed point that
    returned successfully here would be green-by-construction. (First version
    of this control exposed exactly that: validation bound only to SAVED
    artifacts, so the corrupted source fast-pathed straight through — closed
    by the saved-vs-live gnn_lint staleness check in
    validate_formal_interop_artifacts.)
    """
    gnn_model = copied_root / "gnn" / "si_tmaze.gnn.md"
    original = gnn_model.read_bytes()
    try:
        gnn_model.write_bytes(original + b"\nghost_variable=FabricatedOntologyTerm\n")
        with pytest.raises(RuntimeError, match="semantic fixed point cannot repair source contract defects"):
            run_semantic_fixed_point(copied_root, require_analysis_outputs=False, max_passes=2)
    finally:
        gnn_model.write_bytes(original)


def test_compiled_source_staging_publishes_only_final_bytes(tmp_path: Path) -> None:
    from manuscript.compilation_io import stage_compiled_text, write_compiled_text

    root = tmp_path / "manuscript"
    source = root / "08_methods_sheaf.md"
    write_compiled_text(source, "final A\n")
    before = source.stat()
    with stage_compiled_text(root) as unchanged:
        write_compiled_text(source, "intermediate B\n")
        with pytest.raises(RuntimeError, match="completed staging scope"):
            unchanged.publish()
        assert source.read_text() == "final A\n"
        write_compiled_text(source, "final A\n")
    assert unchanged.matches_current() and unchanged.publish() is False
    after = source.stat()
    for field in ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns"):
        assert getattr(after, field) == getattr(before, field)

    missing = root / "new.md"
    with stage_compiled_text(root) as changed:
        write_compiled_text(source, "new Source\n")
        write_compiled_text(missing, "new section\n")
        assert source.read_text() == "final A\n" and not missing.exists()
    assert changed.matches_current() is False
    assert changed.publish() is True
    assert source.read_text() == "new Source\n"
    assert missing.read_text() == "new section\n"
    assert changed.matches_current() and changed.publish() is False

    # Direct composition keeps its ordinary changed and missing writes.
    write_compiled_text(source, "direct changed\n")
    missing.unlink()
    write_compiled_text(missing, "direct missing\n")
    assert source.read_text() == "direct changed\n"
    assert missing.read_text() == "direct missing\n"

    with pytest.raises(RuntimeError, match="abort derived candidates"):
        with stage_compiled_text(root) as aborted:
            write_compiled_text(source, "discarded candidate\n")
            raise RuntimeError("abort derived candidates")
    assert source.read_text() == "direct changed\n"
    with pytest.raises(RuntimeError, match="completed staging scope"):
        aborted.publish()
    with stage_compiled_text(root):
        for outside in (tmp_path / "outside.md", root / ".." / "outside.md"):
            with pytest.raises(ValueError, match="escapes the fixed manuscript root"):
                write_compiled_text(outside, "not a manuscript candidate\n")
        with pytest.raises(RuntimeError, match="one fixed-point owner"):
            with stage_compiled_text(root):
                pass
    assert not (tmp_path / "outside.md").exists()
    with pytest.raises(ValueError, match="fixed non-symlink manuscript root"):
        with stage_compiled_text(root / ".." / "manuscript"):
            pass
    outside = tmp_path / "outside-directory"
    outside.mkdir()
    sentinel = outside / "sentinel.md"
    sentinel.write_text("outside Source stays unchanged\n")
    alias = root / "alias"
    alias.symlink_to(outside, target_is_directory=True)
    with stage_compiled_text(root):
        with pytest.raises(ValueError, match="contains a symlink"):
            write_compiled_text(alias / "sentinel.md", "escaped candidate\n")
    assert sentinel.read_text() == "outside Source stays unchanged\n"


@pytest.mark.slow
@pytest.mark.timeout(1200)
def test_fixed_point_refreshes_evidence_after_changed_or_missing_compiled_source(
    settled_convergence_root: tuple[Path, dict[str, bytes | None]],
) -> None:
    """Real publication must refresh every report against the final Source."""
    from manuscript.sheaf.compose import compose_all_sections

    # Generated report bytes bind the fixture's original project-root name.
    root, expected_outputs = settled_convergence_root
    assert _observed_output_snapshot(root) == expected_outputs
    source = root / "manuscript" / "08_methods_sheaf.md"
    final_source = source.read_bytes()
    for state in ("changed", "missing"):
        if state == "changed":
            source.write_bytes(final_source + b"\nTemporary owned stale compiled Source.\n")
        else:
            source.unlink()
        assert not source.exists() or source.read_bytes() != final_source

        paths = run_semantic_fixed_point(root, require_analysis_outputs=False)

        assert paths
        assert source.read_bytes() == final_source
        assert _validate_fixed_point(root) == []
        # Complete byte equality includes report counts, semantic decisions,
        # provenance, variables, and final figure-registry bindings.
        assert _observed_output_snapshot(root) == expected_outputs
        physical = {path: path.stat() for path in (root / "manuscript").glob("*.md")}
        compose_all_sections(root)
        for path, before in physical.items():
            after = path.stat()
            for field in ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns"):
                assert getattr(after, field) == getattr(before, field), path
        assert _validate_fixed_point(root) == []
        assert _observed_output_snapshot(root) == expected_outputs
