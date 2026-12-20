"""Portable Root observations authenticated by the exact hosted artifact origin.

Current local readers require physical filesystem/runtime checks. Hosted readback
retains actual producer observations and checks them against current source and
the independently verified same-run artifact byte inventory.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import re
import sys
from weakref import ref

from infrastructure.core.implementation_custody import (
    capture_implementation_custody,
    source_file_digest,
    source_file_manifest,
)
from infrastructure.project.public_acceptance_evidence import bootstrap_command, runtime_identity
from infrastructure.project.public_root_case_contract import (
    _artifact,
    _json,
    _root_identity,
    _runtime_locations,
    _fresh_prefix,
)
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

SCHEMA = "template-root-portable-observation-v1"


def _providers(cases: list[dict[str, Any]], locations: dict[str, str]) -> dict[str, str]:
    """Check each distinct provider file afresh within this single observation."""
    origins: dict[str, str] = {}

    def walk(value: object) -> None:
        if isinstance(value, dict):
            if set(value) == {"scope", "path", "sha256"} and value["scope"] in {"runtime-site", "runtime-stdlib"}:
                scope, relative, expected = value["scope"], value["path"], value["sha256"]
                if (
                    not isinstance(relative, str)
                    or Path(relative).is_absolute()
                    or any(p in {"", ".", ".."} for p in relative.split("/"))
                ):
                    raise ValueError("portable provider path is not confined")
                identity = scope + ":" + relative
                if identity in origins:
                    if origins[identity] != expected:
                        raise ValueError("original provider has contradictory bytes")
                    return
                choices = ("purelib", "platlib") if scope == "runtime-site" else ("stdlib",)
                paths = {Path(locations[key]) / relative for key in choices}
                observed = {source_file_digest(path) for path in paths if path.is_file()}
                if expected not in observed:
                    raise ValueError("original selected provider changed")
                origins[identity] = expected
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(cases)
    return origins


def observe_origin(reader: SnapshotReader, census_spec: dict[str, Any], cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Observe actual producer bytes twice; never redistribute executable files."""
    import infrastructure

    implementation = capture_implementation_custody(fresh_pycache_prefix=_fresh_prefix())
    if implementation != census_spec["implementation"]:
        raise ValueError("original audited implementation changed before portable observation")
    return {
        "root": str(reader.root),
        "root_identity": _root_identity(reader.root),
        "platform": sys.platform,
        "runtime": runtime_identity(),
        "runtime_locations": _runtime_locations(),
        "implementation": implementation,
        "implementation_root": str(Path(infrastructure.__file__).absolute().parent),
        "provider_files": _providers(cases, _runtime_locations()),
    }


@dataclass(frozen=True)
class OriginContext:
    root: Path
    identity: list[int]
    platform: str
    runtime: dict[str, Any]
    locations: dict[str, str]
    implementation: dict[str, Any]
    implementation_root: Path
    providers: dict[str, str]

    def bootstrap(self, local_root: Path, module: str, *arguments: str) -> tuple[str, ...]:
        projected = tuple(
            str(self.root / Path(arg).relative_to(local_root))
            if Path(arg).is_absolute() and Path(arg).is_relative_to(local_root)
            else arg
            for arg in arguments
        )
        return bootstrap_command(
            Path(self.runtime["executable"]),
            local_root,
            module,
            *projected,
            command_root=self.root,
            implementation_root=self.implementation_root,
        )

    def provider(self, scope: str, relative: str, expected: str) -> None:
        if self.providers.get(scope + ":" + relative) != expected:
            raise ValueError("portable selected provider differs from original before/after observation")


def _parameter_string_pair(document: dict[str, Any], location: tuple[str | int, ...], pair: dict[str, Any]) -> bool:
    """Recognize only the observer's two string placeholders in a parameter row.

    The canonical census DAG can intern this same object elsewhere. Its
    location in this occurrence matters, even for an identical pair.
    """
    string = {"type": "source-bound-string"}
    if pair != {"path": string, "sha256": string}:
        return False
    match location:
        case ("cases", int(case), "markers", int(index), "args", 1, int(), int()):
            marker = document["cases"][case]["markers"][index]
            return (
                set(marker) == {"name", "args", "kwargs", "inherited_from", "origin"}
                and marker["name"] == "parametrize"
                and len(marker["args"]) == 2
                and marker["args"][0] == string
                and marker["kwargs"] == {}
                and isinstance(marker["origin"], dict)
                and marker["origin"].get("scope") == "public-owned"
            )
    return False


@dataclass(frozen=True)
class PortableClosure:
    """Hold only the exact immutable graph members, never a hosted verdict."""

    members: tuple[ArtifactSnapshot, ...]

    def bindings(self, reader: SnapshotReader) -> list[dict[str, str]]:
        result = []
        for member in self.members:
            if reader.snapshots.get(member.path) is not member:
                raise ValueError("portable graph lost an original held snapshot")
            if member.relative.startswith("output/readiness/"):
                result.append({"path": member.relative, "sha256": member.sha256})
        return result


def evidence_bindings(reader: SnapshotReader, roots: list[dict[str, str]]) -> list[dict[str, str]]:
    """Retain complete original closure; every byte must share one fixed owner."""
    return portable_closure(reader, roots).bindings(reader)


def portable_closure(reader: SnapshotReader, roots: list[dict[str, str]]) -> PortableClosure:
    """Decode all bound documents once, including compressed census and lane evidence."""
    found: dict[str, ArtifactSnapshot] = {}

    def visit(binding: dict[str, str]) -> None:
        held = _artifact(reader, binding)
        if held.relative in found:
            if found[held.relative] is not held:
                raise ValueError("portable closure has contradictory bytes")
            return
        found[held.relative] = held
        if held.relative.startswith("output/readiness/") and held.relative.endswith(".json"):
            from infrastructure.project.public_root_case_contract import RECEIPT_SCHEMA
            from infrastructure.project.public_root_lane_contract import CHUNK_SCHEMA

            document = _json(held)
            observed = (held.path.name, document.get("schema_version"), document.get("role")) in (
                ("census.json", RECEIPT_SCHEMA, "canonical-collection-only"),
                ("receipt.json", CHUNK_SCHEMA, "actual-root-lane-chunk"),
            )
            walk(document, document if observed else None, ())

    def walk(value: object, source: dict[str, Any] | None, location: tuple[str | int, ...]) -> None:
        if isinstance(value, dict):
            if set(value) == {"path", "sha256"} and (
                source is None or not _parameter_string_pair(source, location, value)
            ):
                visit(value)
            if isinstance(value.get("artifact"), str) and isinstance(value.get("artifact_sha256"), str):
                visit({"path": value["artifact"], "sha256": value["artifact_sha256"]})
            for key, item in value.items():
                walk(item, source, (*location, key) if source is not None else ())
        elif isinstance(value, list):
            for index, item in enumerate(value):
                walk(item, source, (*location, index) if source is not None else ())

    for binding in roots:
        visit(binding)
    return PortableClosure(tuple(found[path] for path in sorted(found)))


def _verify_portable_implementation(reader: SnapshotReader, original_files: dict[str, str]) -> None:
    """Match the authored Root inventory and the actual installed SDK independently."""
    current = capture_implementation_custody()
    authored = current["files"]
    if current["binding_kind"] == "installed-distribution":
        package = {
            f"infrastructure/{path}": digest
            for path, digest in source_file_manifest(
                reader.root / "infrastructure", frozenset({".py"}), deadline=reader.operation_deadline
            ).items()
        }
        if package != current["files"]:
            raise ValueError("portable installed SDK inventory differs from the current authored Root")
        scripts = source_file_manifest(reader.root / "scripts", frozenset({".py"}), deadline=reader.operation_deadline)
        authored = {
            **package,
            **{f"scripts/{path}": digest for path, digest in scripts.items()},
            **{name: reader.read(name).sha256 for name in ("pyproject.toml", "uv.lock", ".python-version")},
        }
    if original_files != authored:
        raise ValueError("portable implementation inventory differs from current exact authored source")


class PortableCohort:
    """Keep one successful lane and coverage reconstruction private to a snapshot."""

    def __init__(self, reader: SnapshotReader, bundle_binding: dict[str, str], context: OriginContext) -> None:
        from infrastructure.project.public_root_runtime_readback import read_runtime_cohort

        self._reader = ref(reader)
        self._context = deepcopy(context)
        bundle = _json(_artifact(reader, bundle_binding))
        self._result = read_runtime_cohort(reader, bundle, origin=self._context)
        self._spec = _artifact(reader, bundle["spec_artifact"])
        if not reader.unchanged():
            raise ValueError("portable Root source or original bytes changed")

    def read(self, reader: SnapshotReader) -> dict[str, Any]:
        """Recheck Source, deliverables, policy and all held physical bytes before reuse."""
        from infrastructure.project.public_root_runtime_contract import selection

        if self._reader() is not reader:
            raise ValueError("portable Root cohort requires the original reader")
        selection(reader, self._spec, origin=self._context)
        return deepcopy(self._result)


def read_portable_runtime(reader: SnapshotReader, proof_binding: object, bundle_binding: object) -> dict[str, Any]:
    """Verify trusted hosted origin, then independently reconstruct original evidence."""
    proof = _json(_artifact(reader, proof_binding))
    bundle = _json(_artifact(reader, bundle_binding))
    if (
        set(proof) != {"schema_version", "spec_artifact", "before", "after"}
        or proof["schema_version"] != SCHEMA
        or proof["spec_artifact"] != bundle["spec_artifact"]
        or proof["before"] != proof["after"]
    ):
        raise ValueError("portable Root original before/after custody differs")
    if not isinstance(proof_binding, dict) or not isinstance(bundle_binding, dict):
        raise ValueError("portable Root requires exact original bound observations")
    origin = reader.hosted_root_authorization.authorize_cohort(reader, proof_binding, bundle_binding)
    raw = proof["before"]
    names = {
        "root",
        "root_identity",
        "platform",
        "runtime",
        "runtime_locations",
        "implementation",
        "implementation_root",
        "provider_files",
    }
    if (
        not isinstance(raw, dict)
        or set(raw) != names
        or raw["platform"] != origin.platform
        or raw["runtime"]["python_version"] != origin.python_version
    ):
        raise ValueError("portable Root host/minor differs from fixed hosted owner")
    for path in (raw["root"], raw["implementation_root"], *raw["runtime_locations"].values()):
        if (
            not isinstance(path, str)
            or not Path(path).is_absolute()
            or ".." in Path(path).parts
            or "\\" in path
            or "\0" in path
        ):
            raise ValueError("portable origin locations must be exact absolute paths")
    if (
        not isinstance(raw["root_identity"], list)
        or len(raw["root_identity"]) != 2
        or any(type(item) is not int or item < 0 for item in raw["root_identity"])
    ):
        raise ValueError("portable physical origin observations are invalid")
    implementation = raw["implementation"]
    if (
        not isinstance(implementation, dict)
        or implementation.get("binding_kind") != "source-checkout"
        or implementation.get("bytecode_binding") != "fresh-owned-prefix"
        or not isinstance(implementation.get("files"), dict)
    ):
        raise ValueError("portable Root requires original audited checkout implementation")
    _verify_portable_implementation(reader, implementation["files"])
    if not isinstance(raw["provider_files"], dict) or any(
        not isinstance(key, str) or not isinstance(value, str) or re.fullmatch("[0-9a-f]{64}", value) is None
        for key, value in raw["provider_files"].items()
    ):
        raise ValueError("portable provider observation inventory is invalid")
    context = OriginContext(
        Path(raw["root"]),
        raw["root_identity"],
        raw["platform"],
        raw["runtime"],
        raw["runtime_locations"],
        implementation,
        Path(raw["implementation_root"]),
        raw["provider_files"],
    )
    return reader.hosted_root_authorization._read_cohort(reader, origin, proof_binding, bundle_binding, context)
