"""Actual original Root observations remain verifiable after physical relocation."""

from __future__ import annotations

import copy
import hashlib
import shutil
import json
import uuid
import sys
from pathlib import Path

import pytest

from infrastructure.project.public_root_case_contract import _artifact, _json
from infrastructure.project.public_root_portable import OriginContext, read_portable_runtime, evidence_bindings
from infrastructure.project.public_root_runtime_readback import read_runtime_cohort
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from tests.infra_tests.project import test_root_runtime_v2 as controls

pytestmark = [pytest.mark.slow, pytest.mark.timeout(1200)]


def test_repeated_providers_must_agree_and_are_observed_again_after_mutation(tmp_path: Path) -> None:
    from infrastructure.project.public_root_portable import _providers

    provider = tmp_path / "owned.py"
    provider.write_bytes(b"def fixture(): return 1\n")
    expected = hashlib.sha256(provider.read_bytes()).hexdigest()
    locations = {"purelib": str(tmp_path), "platlib": str(tmp_path)}
    item = {"scope": "runtime-site", "path": provider.name, "sha256": expected}
    cases = [{"fixtures": [item, dict(item)]}, {"markers": [dict(item)]}]
    assert _providers(cases, locations) == {"runtime-site:owned.py": expected}
    with pytest.raises(ValueError, match="contradictory"):
        _providers([item, {**item, "sha256": "0" * 64}], locations)
    provider.write_bytes(b"def fixture(): return 2\n")
    with pytest.raises(ValueError, match="provider changed"):
        _providers(cases, locations)


@pytest.fixture(scope="module")
def genuine_portable(tmp_path_factory):
    root, produced, _ = controls.genuine_runtime.__wrapped__(tmp_path_factory)
    proof_binding = produced["portable_artifact"]
    proof = _json(_artifact(SnapshotReader(root), proof_binding))
    assert proof["before"] == proof["after"]
    raw = proof["before"]
    context = OriginContext(
        Path(raw["root"]),
        raw["root_identity"],
        raw["platform"],
        raw["runtime"],
        raw["runtime_locations"],
        raw["implementation"],
        Path(raw["implementation_root"]),
        raw["provider_files"],
    )
    destination = tmp_path_factory.mktemp("relocated-root-evidence") / "root"
    shutil.copytree(root, destination)
    saved = root.with_name(root.name + "-original-unavailable")
    root.rename(saved)
    try:
        assert not root.exists()
        with pytest.raises(ValueError, match="specification"):
            read_runtime_cohort(SnapshotReader(destination), produced["bundle"])
        actual = read_runtime_cohort(SnapshotReader(destination), produced["bundle"], origin=context)
        assert actual["passed_counts"] == {"core": 2}
        assert actual["runtime"] == raw["runtime"]
        assert actual["platform"] == raw["platform"]
        # Retain real original bytes for a storage audit; this is a controlled
        # core cohort, never a complete production Root candidate.
        from infrastructure.core.files.secure_write import atomic_write_bytes_confined

        owner = Path(__file__).parents[3]
        retained = (
            owner
            / "output/readiness/root-portable-controls"
            / f"{sys.version_info.major}.{sys.version_info.minor}"
            / uuid.uuid4().hex
        )
        reader = SnapshotReader(destination)
        inventory = []
        for binding in evidence_bindings(reader, [proof_binding, produced["bundle_artifact"]]):
            held = reader.read(binding["path"])
            atomic_write_bytes_confined(owner, retained / binding["path"], held.content)
            inventory.append({**binding, "bytes": len(held.content)})
        atomic_write_bytes_confined(
            owner,
            retained / "inventory.json",
            json.dumps(
                {
                    "role": "original-controlled-core-cohort-storage-audit",
                    "original_root": str(root),
                    "files": inventory,
                    "total_bytes": sum(item["bytes"] for item in inventory),
                },
                sort_keys=True,
                indent=2,
            ).encode(),
        )
        yield destination, produced, context, proof_binding
    finally:
        saved.rename(root)


def test_genuine_original_process_census_cases_and_coverage_survive_origin_path_unavailability(genuine_portable):
    root, produced, context, proof_binding = genuine_portable
    actual = read_runtime_cohort(SnapshotReader(root), produced["bundle"], origin=context)
    assert actual["passed_counts"] == {"core": 2}
    bindings = evidence_bindings(SnapshotReader(root), [proof_binding, produced["bundle_artifact"]])
    assert any(binding["path"].endswith("census.json") for binding in bindings)
    assert any(binding["path"].endswith("coverage-data.json") for binding in bindings)
    assert any(binding["path"].endswith("process.json") for binding in bindings)


def test_portable_replay_is_private_to_one_unchanged_reader(genuine_portable):
    from infrastructure.project.public_root_portable import PortableCohort

    root, produced, context, _ = genuine_portable
    reader = SnapshotReader(root)
    cohort = PortableCohort(reader, produced["bundle_artifact"], context)
    first = cohort.read(reader)
    assert first["passed_counts"] == {"core": 2}
    first["passed_counts"]["core"] = 0
    first["coverage"]["files"].clear()
    second = cohort.read(reader)
    assert second["passed_counts"] == {"core": 2} and second["coverage"]["files"]
    with pytest.raises(ValueError, match="original reader"):
        cohort.read(SnapshotReader(root))
    extra = root / "output/readiness/extra-held-observation.json"
    extra.write_bytes(b"{}")
    try:
        reader.read(str(extra.relative_to(root)))
        extra.write_bytes(b"{}\n")
        with pytest.raises(ValueError, match="changed"):
            cohort.read(reader)
    finally:
        extra.unlink()


def test_portable_public_admission_requires_authenticated_handoff_context(genuine_portable):
    root, produced, _, proof_binding = genuine_portable
    with pytest.raises(ValueError, match="authenticated external"):
        read_portable_runtime(SnapshotReader(root), proof_binding, produced["bundle_artifact"])


@pytest.mark.parametrize("field", ["identity", "platform", "runtime", "providers"])
def test_portable_origin_cannot_replace_original_physical_runtime_host_or_provider_bytes(genuine_portable, field):
    root, produced, context, _ = genuine_portable
    values = copy.deepcopy(context.__dict__)
    if field == "identity":
        values[field][1] += 1
    elif field == "platform":
        values[field] = "linux" if context.platform == "darwin" else "darwin"
    elif field == "runtime":
        values[field]["interpreter_sha256"] = "0" * 64
    else:
        assert values[field], "genuine fixture providers must retain actual runtime sources"
        key = next(iter(values[field]))
        values[field][key] = "0" * 64
    with pytest.raises(ValueError):
        read_runtime_cohort(SnapshotReader(root), produced["bundle"], origin=OriginContext(**values))


def test_changed_hosted_context_binding_bytes_and_fresh_reader_cannot_reuse_origin_cache(genuine_portable):
    from infrastructure.project.public_hosted_origin import HostedReadbackContext
    import hashlib

    root, produced, _, proof_binding = genuine_portable
    manifest = root / "output/readiness/untrusted-control-origin.json"
    original = b'{"schema_version":"explicit-invalid-offline-control"}'
    manifest.write_bytes(original)
    binding = {"path": str(manifest.relative_to(root)), "sha256": hashlib.sha256(original).hexdigest()}
    context = HostedReadbackContext(binding, "example/public-template", 1, "f" * 40)
    reader = SnapshotReader(root, hosted_origin=context)
    with pytest.raises(ValueError, match="context mismatch"):
        read_portable_runtime(reader, proof_binding, produced["bundle_artifact"])
    assert reader.hosted_origin_authorizations == {}
    assert reader.public_path(binding["path"]) in reader.snapshots
    reader.hosted_origin = HostedReadbackContext(binding, "example/public-template", 2, "e" * 40)
    with pytest.raises(ValueError, match="context mismatch"):
        read_portable_runtime(reader, proof_binding, produced["bundle_artifact"])
    manifest.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="changed before hosted authentication"):
        read_portable_runtime(reader, proof_binding, produced["bundle_artifact"])
    fresh = SnapshotReader(root, hosted_origin=context)
    assert fresh.hosted_origin_authorizations == {} and fresh.snapshots == {}
    with pytest.raises(ValueError, match="hash changed"):
        read_portable_runtime(fresh, proof_binding, produced["bundle_artifact"])
    assert fresh.hosted_origin_authorizations == {}
    manifest.unlink()


def test_portable_binding_walk_distinguishes_observed_pytest_parameters(tmp_path: Path) -> None:
    """Exercise compressed census and literal chunk closure without granting hosted authority."""
    import time
    from typing import Any

    from infrastructure.project.public_acceptance_case_observer import _value
    from infrastructure.project.public_acceptance_evidence import write_json
    from infrastructure.project.public_root_case_contract import RECEIPT_SCHEMA, _root_identity
    from infrastructure.project.public_root_census_encoding import encode
    from infrastructure.project.public_root_lane_contract import CHUNK_SCHEMA, write
    from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths

    root = tmp_path.resolve()
    folder = root / "output/readiness/parameters"
    target = write_json(root, folder / "target.json", {"item": "held"})
    parameter = pytest.mark.parametrize("links", [[target]])
    args = _value(parameter.args)
    assert isinstance(args, list)
    pair = args[1][0][0]
    assert pair == {"path": {"type": "source-bound-string"}, "sha256": {"type": "source-bound-string"}}
    marker = {
        "name": parameter.name,
        "args": args,
        "kwargs": _value(parameter.kwargs),
        "origin": {"scope": "public-owned", "path": "tests/sample.py", "sha256": "a" * 64},
        "inherited_from": "tests/sample.py::test_items",
    }
    case = {"markers": [marker]}
    census: dict[str, Any] = {"schema_version": RECEIPT_SCHEMA, "role": "canonical-collection-only", "cases": [case]}
    chunk = {"schema_version": CHUNK_SCHEMA, "role": "actual-root-lane-chunk", "cases": [case]}
    for filename, payload in (("census.json", encode(census)), ("receipt.json", chunk)):
        binding = write_json(root, folder / filename, payload)
        assert evidence_bindings(SnapshotReader(root), [binding]) == [binding]

    # A real parametrize marker keeps the large case field visible while its
    # neighboring lists compress. Both walks must still visit the held link.
    names = [f"tests/sample.py::test_items[{index}-" + "z" * 80 + "]" for index in range(1000)]
    cases = [{"nodeid": name, "markers": []} for name in names]
    cases[0]["markers"] = [marker]
    reports = {name: [["setup", "passed"], ["call", "passed"], ["teardown", "passed"]] for name in names}
    payload = {**chunk, "cases": cases, "nodeids": names, "reports": reports, "spec_artifact": target}
    mixed = write(root, folder / "mixed/receipt.json", payload, _root_identity(root))
    snapshot = _artifact(SnapshotReader(root), mixed)
    physical = snapshot.json_object()
    assert physical["cases"] == cases
    assert physical["nodeids"]["role"] == "chunk.nodeids"
    assert physical["reports"]["role"] == "chunk.reports"
    assert _json(snapshot) == payload
    assert target in evidence_bindings(SnapshotReader(root), [mixed])
    paths = artifact_graph_paths(
        root, mixed["path"], SnapshotReader(root), deadline=time.monotonic() + 30, strict_bindings=True
    )
    assert paths[target["path"]] == target["sha256"]
    physical["spec_artifact"]["sha256"] = "0" * 64
    invalid_link = write_json(root, folder / "invalid/receipt.json", physical)
    with pytest.raises(ValueError, match="hash changed"):
        evidence_bindings(SnapshotReader(root), [invalid_link])
    with pytest.raises(ValueError, match="differs from its original reference"):
        artifact_graph_paths(
            root, invalid_link["path"], SnapshotReader(root), deadline=time.monotonic() + 30, strict_bindings=True
        )

    # Keep traversing real references at the same location, including adjacent to a placeholder.
    def with_literal(link: object) -> dict[str, Any]:
        changed = copy.deepcopy(census)
        changed["cases"][0]["markers"][0]["args"][1][0].append(link)
        return changed

    held = write_json(root, folder / "real/census.json", encode(with_literal(target)))
    assert target in evidence_bindings(SnapshotReader(root), [held])
    other_marker = copy.deepcopy(census)
    other_marker["cases"][0]["markers"][0]["name"] = "different"
    invalid = [
        {**census, "spec_artifact": pair},
        {**census, "cases": [{**case, "fixtures": {"link": pair}}]},
        other_marker,
        with_literal({**target, "sha256": "0" * 64}),
        with_literal({**target, "path": pair["path"]}),
        with_literal({**target, "sha256": pair["sha256"]}),
    ]
    for index, payload in enumerate(invalid):
        changed = write_json(root, folder / f"bad-{index}/census.json", encode(payload))
        with pytest.raises(ValueError):
            evidence_bindings(SnapshotReader(root), [changed])
    unrelated = write_json(root, folder / "other.json", chunk)
    with pytest.raises(ValueError):
        evidence_bindings(SnapshotReader(root), [unrelated])
