"""Read exact bounded readiness artifact references from an existing snapshot."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from infrastructure.project.public_portable_output import is_pipeline_output, pipeline_scope
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_hosted_publication import publication_root
from infrastructure.reporting.native_hosted_transport_archive import MAX_MEMBERS, MAX_TOTAL
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_value_from_bytes


def _original_gate(value: object, root: Path, owner: Path) -> object:
    """Keep the original graph separate from the reader's disposable Current root.

    A successful formats gate records the two independently regenerated comparisons
    alongside the Original launch. Their path coordinates are mixed across roots.
    The authenticated Original inputs, including all Office controls, are bound by
    native_execution_artifact. The complete gate bytes remain in the transport.
    """
    if owner.name != "formats-gate.json" or not isinstance(value, dict):
        return value
    from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
    from infrastructure.reporting.native_format_acceptance_contracts import NATIVE_SCHEMA
    from infrastructure.reporting.native_hosted_transport_archive import _hash
    from infrastructure.reporting.release_readiness_profile import ARTIFACT_SCHEMA

    scope, details = value.get("scope"), value.get("details")
    if (
        scope not in PUBLIC_PROJECT_NAMES
        or not owner.parent.as_posix().endswith(f"/{scope}")
        or value.get("schema_version") != ARTIFACT_SCHEMA
        or value.get("gate") != f"{scope}:formats"
        or value.get("status") != "pass"
        or not isinstance(details, dict)
        or details.get("schema_version") != NATIVE_SCHEMA
        or details.get("conformance_validated") is not True
    ):
        return value
    originals = {
        "specification_artifact": "spec.json",
        "process_artifact": "process.json",
        "sdk_closure_artifact": "sdk-execution-closure/receipt.json",
        "native_execution_artifact": "native-execution.json",
    }
    for field, name in originals.items():
        binding = details.get(field)
        if (
            not isinstance(binding, dict)
            or set(binding) != {"path", "sha256"}
            or binding["path"] != (owner.parent / name).relative_to(root).as_posix()
        ):
            raise ValueError("native formats gate omitted its exact Original launch bindings")
        _hash(binding["sha256"])
    comparisons = {"current_scope_replay", "office_diagram_cohorts"}
    current, office = details.get("current_scope_replay"), details.get("office_diagram_cohorts")
    if (
        not isinstance(current, dict)
        or not isinstance(current.get("closing_custody"), dict)
        or current["closing_custody"].get("scope") != scope
        or not isinstance(office, dict)
        or office.get("scope") != scope
    ):
        raise ValueError("native formats gate comparisons differ from its scope")
    return {**value, "details": {key: row for key, row in details.items() if key not in comparisons}}


def _mermaid_reference(value: dict[str, Any]) -> dict[str, Any]:
    """Consume only the two Source-owned npm manifest inventories, never other links."""
    from infrastructure.reporting.native_mermaid_batch_source_reference import SCHEMA as BATCH
    from infrastructure.reporting.native_mermaid_runtime_selection import SCHEMA, validate_source_mermaid_runtime
    from infrastructure.reporting.native_mermaid_source_reference import SCHEMA as SINGLE

    if value.get("schema_version") not in (SINGLE, BATCH):
        return value
    before, after = value.get("runtime_before"), value.get("runtime_after")
    if not any(
        isinstance(item, dict) and (item.get("schema_version") == SCHEMA or "installation" in item)
        for item in (before, after)
    ):
        return value  # A legacy package inventory has no npm manifest coordinates.
    if not isinstance(before, dict) or not isinstance(after, dict) or before != after:
        raise ValueError("Mermaid original runtime changed or lacks a complete observation pair")
    result = value.copy()
    for key, runtime in (("runtime_before", before), ("runtime_after", after)):
        validate_source_mermaid_runtime(runtime)
        # The validator checks every manifest against the locked package and
        # the complete dependency tree. Its path is relative to node_modules.
        installation = runtime["installation"].copy()
        del installation["package_manifests"]
        result[key] = {**runtime, "installation": installation}
    return result


def _browser_cdn_mirror(root: Path, owner: Path) -> Path | None:
    """Only an original browser observer or semantic control owns a mirror URL map."""
    from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES

    directory = owner.parent
    if not directory.is_relative_to(root / "output/readiness"):
        return None
    if re.fullmatch(r"observer-[0-9]{4}", directory.name):
        cell = directory.parent
    elif directory.name == "observation" and directory.parent.name.startswith("browser-semantic-"):
        from infrastructure.reporting.native_format_browser_semantic_controls import SEMANTIC_CONTROL_CODES

        if directory.parent.name.removeprefix("browser-semantic-") not in SEMANTIC_CONTROL_CODES:
            return None
        cell = directory.parent.parent
    else:
        return None
    if not any(cell.as_posix().endswith(f"/{scope}") for scope in PUBLIC_PROJECT_NAMES):
        return None
    return directory.relative_to(root) / "mirror"


def _browser_cdn_links(mirror: Path, mapping: object, deadline: float) -> Iterator[tuple[str, str, None]]:
    """Preserve exact shared paths or rebase a complete legacy mirror map."""
    from infrastructure.reporting.native_format_browser_cdn import CDN_DIRECTORY, PACKAGES
    from infrastructure.reporting.native_hosted_transport_archive import _hash, _path

    if not isinstance(mapping, dict) or not 0 < len(mapping) <= 3000:
        raise ValueError("browser CDN mapping is absent or exceeds its response census")
    if list(mapping) != sorted(mapping):
        raise ValueError("browser CDN mapping differs from its original sorted URL order")
    first = next(iter(mapping.values()))
    shared = isinstance(first, dict) and first.get("path") == (CDN_DIRECTORY / "0000").as_posix()
    for ordinal, (url, row) in enumerate(mapping.items()):
        remaining(deadline)
        member = next((url[len(prefix) :] for _, prefix in PACKAGES.values() if url.startswith(prefix)), None)
        label = (CDN_DIRECTORY / f"{ordinal:04d}").as_posix() if shared else f"native-cdn/{ordinal:04d}"
        if (
            not member
            or member == "."
            or any(char in member for char in "?#%")
            or not isinstance(row, dict)
            or set(row) != {"path", "sha256"}
            or row["path"] != label
        ):
            raise ValueError("browser CDN URL or mirror coordinate differs from its exact response slot")
        _path(member)
        target = label if shared else (mirror / label).as_posix()
        yield target, _hash(row["sha256"]), None


def artifact_references(
    root: Path, owner: Path, payload: object, *, deadline: float, strict_bindings: bool = False
) -> Iterator[tuple[str, str, int | None]]:
    """Yield exact readiness links. Extra owner fields never grant Root coordinates."""

    def walk(value: object) -> Iterator[tuple[str, str, int | None]]:
        remaining(deadline)
        if isinstance(value, dict):
            path, digest = value.get("path"), value.get("sha256")
            sized = set(value) == {"path", "sha256", "bytes"}
            size = value.get("bytes") if sized else None
            if sized and (
                not isinstance(path, str) or not isinstance(digest, str) or type(size) is not int or size < 0
            ):
                raise ValueError("bundle sized artifact binding is malformed")
            exact = set(value) in (
                {"path", "sha256"},
                {"path", "sha256", "bytes"},
                {"path", "sha256", "width_px", "height_px", "variance"},
            )
            if isinstance(path, str) and isinstance(digest, str) and exact:
                label = Path(path)
                if strict_bindings:
                    yield path, digest, size
                elif label.is_absolute():
                    if label.is_relative_to(root):
                        yield label.relative_to(root).as_posix(), digest, size
                elif label.name == path and path.startswith("payload-"):
                    yield (owner.parent / path).relative_to(root).as_posix(), digest, size
                else:
                    yield path, digest, size
            if isinstance(value.get("artifact"), str) and isinstance(value.get("artifact_sha256"), str):
                yield value["artifact"], value["artifact_sha256"], None
            if "runtime_before" in value or "runtime_after" in value:
                value = _mermaid_reference(value)
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)

    if owner.name == "cdn-map.json":
        mirror = _browser_cdn_mirror(root, owner)
        if mirror is not None:
            yield from _browser_cdn_links(mirror, payload, deadline)
            return
        if (
            owner.is_relative_to(root / "output/readiness")
            and isinstance(payload, dict)
            and any(url.startswith("https://cdn.jsdelivr.net/") for url in payload)
        ):
            raise ValueError("browser CDN map outside public evidence observer scope")
    yield from walk(payload if strict_bindings else _original_gate(payload, root, owner))


def artifact_graph_paths(
    root: Path, receipt: str, reader: SnapshotReader, *, deadline: float, strict_bindings: bool = False
) -> dict[str, str]:
    """Walk exact artifact bindings; preserve strict public or native payload labels."""
    pending: list[tuple[str, str | None, int | None]] = [(receipt, None, None)]
    paths: dict[str, str] = {}
    baselines: list[SnapshotReader] = []
    total = 0

    # One synchronous traversal of immutable observations. Bind the original
    # mapping and every entry before accepting any additions. No tool runs
    # between the two complete physical checks or inherits their result.
    remaining(deadline)
    if reader.root != root or not reader.unchanged():
        raise ValueError("candidate graph member changed before packing census")
    snapshots = reader.snapshots
    expected_snapshots = snapshots.copy()
    while pending:
        remaining(deadline)
        label, expected, expected_size = pending.pop()
        path = reader.public_path(label)
        prior = paths.get(label)
        if prior is not None and expected is not None and prior != expected:
            raise ValueError("candidate graph has conflicting exact artifact bindings")
        held = reader.read(label)
        if held.path != path or expected_snapshots.setdefault(path, held) is not held:
            raise ValueError("candidate graph lost its held artifact binding")
        remaining(deadline)
        if expected is not None and held.sha256 != expected:
            raise ValueError(
                "bundle artifact differs from its original reference"
                if strict_bindings
                else "candidate graph bytes differ from the verified binding"
            )
        if expected_size is not None and len(held.content) != expected_size:
            raise ValueError("bundle artifact differs from its original size")
        if not Path(label).is_relative_to("output/readiness"):
            continue
        if prior is not None:
            continue
        paths[label] = held.sha256
        total += len(held.content)
        if len(paths) > MAX_MEMBERS or total > MAX_TOTAL:
            raise ValueError("candidate evidence exceeds its Source-native whole-transport member/byte census")
        if label.endswith(".json"):
            from infrastructure.project.public_root_census_encoding import SCHEMA as CENSUS_ENCODING_SCHEMA, decode
            from infrastructure.project.public_root_leaf_encoding import decode_graph_observations

            output = is_pipeline_output(root, held.path)
            scope = pipeline_scope(root, held.path)
            if (output or scope is not None) and label != held.path.relative_to(root).as_posix():
                raise ValueError("portable pipeline path must be canonical")
            if output:
                continue
            payload = json_value_from_bytes(held.content)
            if scope is not None and publication_root(reader) != root:
                from infrastructure.project.public_acceptance_auxiliary_pipeline import portable_pipeline_links

                payload, baseline = portable_pipeline_links(scope, held.path, payload, reader, deadline=deadline)
                baselines.append(baseline)
            if isinstance(payload, dict) and payload.get("schema_version") == CENSUS_ENCODING_SCHEMA:
                payload = decode(payload)
            if isinstance(payload, dict):
                payload = decode_graph_observations(held.path.name, payload)
            pending.extend(
                artifact_references(root, held.path, payload, deadline=deadline, strict_bindings=strict_bindings)
            )
    remaining(deadline)
    if (
        reader.root != root
        or reader.snapshots is not snapshots
        or len(snapshots) != len(expected_snapshots)
        or any(snapshots.get(path) is not item for path, item in expected_snapshots.items())
        or any(not baseline.unchanged() for baseline in baselines)
        or not reader.unchanged()
    ):
        raise ValueError("candidate graph member changed during packing census")
    remaining(deadline)
    return paths
