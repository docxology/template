"""Join dedicated print and pitch writer inputs to their checked page observers.

Both native phases already admit the source package, tool observations, and
every file. Only interpret those held returns here. Never load project code,
launch a renderer, or infer coverage from a writer status.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact, _mapping
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_projection_checks import projection_page_contract
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

CheckedObservers = list[tuple[dict[str, Any], list[dict[str, Any]]]]


def _pitch(
    artifact: NativeArtifact,
    scope: str,
    roles: tuple[NativeArtifact, ...],
    checked: CheckedObservers,
    pairs: dict[str, Any] | None,
) -> tuple[str, ...]:
    from infrastructure.reporting.native_pitch_control_plan import IDS, SCOPE
    from infrastructure.reporting.native_pitch_source_parity import PITCH_VARIANTS

    if scope != SCOPE or tuple(row.id for row in roles) != IDS or not artifact.id.endswith(":" + artifact.format):
        raise ValueError("Pitch census requires the six configured roles in Source order")
    if not pairs or not pairs.get("pairs"):
        return ("Pitch complete checked Source pair census is unavailable",)
    rows = pairs["pairs"]
    if (
        pairs.get("schema_version") != "template-native-pitch-all-pairs-v1"
        or [row["variant"] for row in rows] != list(PITCH_VARIANTS)
        or [row["ids"] for row in rows] != [list(IDS[i : i + 2]) for i in range(0, len(IDS), 2)]
    ):
        raise ValueError("Pitch pair census omitted or reordered a configured variant")
    pair = rows[IDS.index(artifact.id) // 2]
    for observer, components in checked:
        model = observer.get("projection_contract")
        if not model or len(components) != 2:
            return (artifact.id + ": complete checked Pitch Source model is unavailable",)
        layout, companion = components
        package = artifact.format == "pptx"
        held = observer["source_package" if package else "source_native_reference"]
        pages = model.get("pages")
        if (
            model.get("schema_version") != "template-native-projection-source-v1"
            or not isinstance(pages, list)
            or not pages
            or type(pair["pages"]) is not int
            or len(pages) != pair["pages"]
            or model["digest"] != canonical_digest({k: v for k, v in model.items() if k != "digest"})
            or model["digest"] != pair["source_contract_digest"]
            or held["input_sha256"] != observer["input"]["sha256"]
            or held["contract" if package else "projection_contract"] != model
            or layout.get("contract") != model
            or len(layout["pages"]) != len(pages)
        ):
            raise ValueError("Pitch census changed the Source model, companion, or page roster")
        if package:
            if [row["page"] for row in companion["pages"]] != list(range(1, len(pages) + 1)):
                raise ValueError("Pitch package omitted or reordered Source pages")
        elif len(companion["native_projection"]["reference_pages"]) != len(pages):
            raise ValueError("Pitch PDF omitted complete Source page comparisons")
        # inspect_projection binds each page to its ordinal and signed Source text.
        for page, (expected, observed) in enumerate(zip(pages, layout["pages"], strict=True), 1):
            contract = projection_page_contract(page, expected["texts"])
            if observed.get("contract_digest") != contract.digest:
                raise ValueError("Pitch native page changed or reordered its Source occurrences")
    return ()


def _print(
    artifact: NativeArtifact,
    scope: str,
    roles: tuple[NativeArtifact, ...],
    checked: CheckedObservers,
    reader: SnapshotReader,
) -> tuple[str, ...]:
    from infrastructure.reporting.native_print_artifact_observer import REFERENCE_SCHEMA, selected_print_artifact

    if not selected_print_artifact(scope, artifact):
        raise ValueError("configured print census belongs to another role or scope")
    binding = checked[0][0].get("print_reference")
    if not binding:
        return (artifact.id + ": checked print Source reference is unavailable",)
    record = _file(binding, reader)
    packet = record.json_object()
    if packet.get("scope") != scope or packet.get("schema_version") != REFERENCE_SCHEMA:
        raise ValueError("configured print reference changed Source scope")
    source = packet["source"]
    if artifact.id.startswith("storybook:"):
        schema = "template-storybook-native-v1"
        kind = (
            "pdf"
            if artifact.format == "pdf"
            else "contact-sheet"
            if artifact.id == "storybook:contact-sheet"
            else "page"
        )
        order = source["filenames"]
        count = len(order)
        pages = source["pages"]
        if (
            [row.id for row in roles]
            != ["storybook:print:pdf", *(f"storybook:page:{i}" for i in range(count)), "storybook:contact-sheet"]
            or [PurePosixPath(row.path).name for row in roles[1:-1]] != source["filenames"]
            or len(pages) != count
            or any(reader.root / row["path"] != record.path.parent / f"page-{i:04d}.png" for i, row in enumerate(pages))
        ):
            raise ValueError("storybook census omitted or reordered a configured page")
    else:
        schema = "template-newspaper-print-projection-v1"
        kind = None
        # admit_print_reference compared every text row to the Source edition.
        # Bind the same authenticated obligations and numbered rasters to this PDF.
        filenames = _mapping(reader, f"projects/{scope}/content/edition.yaml")["pages"]
        count = len(filenames)
        order = source["obligations"]
        rasters = source["raster"]["rasters"]
        if (
            roles != (artifact,)
            or len(set(filenames)) != count
            or len(order) != count
            or len(rasters) != count
            or any(
                re.fullmatch(rf"raster-0000-0*{i}\.png", PurePosixPath(row["path"]).name) is None
                for i, row in enumerate(rasters, 1)
            )
        ):
            raise ValueError("newspaper census omitted or reordered a configured page")
    order_digest = canonical_digest(order)
    selected = int(artifact.id.rsplit(":", 1)[1]) if kind == "page" else None
    for observer, components in checked:
        projected = components[0].get("projection")
        if not projected or not observer.get("print_reference"):
            return (artifact.id + ": checked print page projection is unavailable",)
        if (
            projected.get("schema_version") != schema
            or projected.get("kind") != kind
            or components[0].get("source_page_order_sha256") != order_digest
            or "selected_page" not in components[0]
            or type(components[0].get("selected_page")) is not type(selected)
            or components[0]["selected_page"] != selected
            or not re.fullmatch(r"[a-f0-9]{64}", source["source_sha256"])
            or projected.get("source_sha256") != source["source_sha256"]
            or projected.get("artifact_sha256") != observer["input"]["sha256"]
            or type(projected.get("pages")) is not int
            or not 1 <= count <= 32
            or projected["pages"] != count
        ):
            raise ValueError("configured print census changed the Source or compared artifact")
    return ()


def configured_writer_census(
    artifact: NativeArtifact,
    scope: str,
    artifacts: tuple[NativeArtifact, ...],
    checked: CheckedObservers,
    pairs: dict[str, Any] | None,
    reader: SnapshotReader,
) -> tuple[str, ...]:
    """Validate the already-checked Original and distinct Current observations."""
    roles = tuple(row for row in artifacts if row.id.startswith(("pitch:", "storybook:", "newspaper:")))
    if (
        artifact not in roles
        or not checked
        or any(
            observer.get("id") != artifact.id
            or observer.get("format") != artifact.format
            or observer.get("input", {}).get("path") != artifact.path
            or not re.fullmatch(r"[a-f0-9]{64}", observer["input"].get("sha256", ""))
            for observer, _ in checked
        )
    ):
        raise ValueError("configured writer census changed the Source artifact identity")
    _file(checked[0][0]["input"], reader)
    if artifact.id.startswith("pitch:"):
        return _pitch(artifact, scope, roles, checked, pairs)
    return _print(artifact, scope, roles, checked, reader)
