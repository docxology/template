"""Rebuild exact consumed image rosters from admitted projection contracts.

The print, manuscript-slide and Pitch observers independently compare the
native artifact to the full source. Here we select which completed generated
resources each specific projection actually consumes, preserving repetitions.
"""

from __future__ import annotations

from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def has_projection_assets(artifact_id: str) -> bool:
    """Separate the configured adapters from the ordinary manuscript asset contracts."""
    return artifact_id.endswith(":slides") or artifact_id.startswith(("pitch:", "storybook:", "newspaper:"))


def _print_assets(
    scope: str, artifact: NativeArtifact, observer: dict[str, Any], reader: SnapshotReader
) -> list[tuple[str, dict[str, str]]]:
    """Select complete configured figures after the source-only raster comparison."""
    from infrastructure.reporting.native_storybook_source import pixels

    if "print_reference" not in observer:
        raise ValueError("configured print requires an admitted source reference")
    reference = _file(observer["print_reference"], reader)
    packet = reference.json_object()
    source = packet["source"]
    projected = observer["observation"]["projection"]
    if (
        packet["scope"] != scope
        or projected["source_sha256"] != source["source_sha256"]
        or projected["artifact_sha256"] != _file(observer["input"], reader).sha256
    ):
        raise ValueError("configured print lost its actual source or compared artifact")
    project = f"projects/{scope}"
    result: list[tuple[str, dict[str, str]]] = []
    if scope == "templates/template_storybook":
        pages = source["pages"]
        names = source["filenames"]
        if len(names) != len(pages) or len(pages) != projected["pages"]:
            raise ValueError("storybook print lost the complete generated page order")
        for index, (name, held) in enumerate(zip(names, pages, strict=True)):
            if artifact.id.startswith("storybook:page:") and artifact.id != "storybook:page:" + str(index):
                continue
            image = reader.read(f"{project}/output/figures/storybook_pages/{name}")
            if pixels(image.content) != pixels(_file(held, reader).content):
                raise ValueError("generated storybook page differs from independently rendered source")
            result.append((str(index), {"path": image.relative, "sha256": image.sha256}))
        if not result:
            raise ValueError("configured storybook publication lost its selected page")
        if artifact.id == "storybook:contact-sheet":
            image = _file(observer["input"], reader)
            if pixels(image.content) != pixels(_file(source["contact_sheet"], reader).content):
                raise ValueError("generated storybook contact sheet differs from the complete source")
            result.append(("contact", {"path": image.relative, "sha256": image.sha256}))
    else:
        import yaml

        edition = yaml.safe_load(reader.read(f"{project}/content/edition.yaml").content)
        if len(edition["pages"]) != projected["pages"]:
            raise ValueError("newspaper asset roster lacks a complete configured edition")

        active: set[int] = set()

        def visit(value: object, page: int) -> None:
            if not isinstance(value, (dict, list)):
                return
            if id(value) in active:
                raise ValueError("newspaper source contains a recursive reference")
            active.add(id(value))
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in {"path", "graphic"} and item:
                        if not isinstance(item, str) or not item.startswith("output/figures/"):
                            raise ValueError("newspaper selected an unsupported source resource")
                        image = reader.read(f"{project}/{item}")
                        result.append((f"{page}/{len(result)}", {"path": image.relative, "sha256": image.sha256}))
                    visit(item, page)
            else:
                for item in value:
                    visit(item, page)
            active.remove(id(value))

        for page, name in enumerate(edition["pages"]):
            visit(yaml.safe_load(reader.read(f"{project}/content/pages/{name}").content), page)
    return result


def projected_assets(
    scope: str, artifact: NativeArtifact, observer: dict[str, Any], reader: SnapshotReader
) -> list[dict[str, Any]] | None:
    """Get the per-artifact roster from each already admitted projection adapter."""
    if not has_projection_assets(artifact.id):
        return None
    from infrastructure.reporting.native_print_artifact_observer import selected_print_artifact

    if artifact.id.endswith(":slides"):
        from infrastructure.reporting.native_slide_hydration_ordinals import slide_assets

        selected = slide_assets(observer, scope, reader)
    elif selected_print_artifact(scope, artifact):
        selected = _print_assets(scope, artifact, observer, reader)
    elif scope == "templates/template_pitch_deck" and artifact.id.startswith("pitch:"):
        projection = observer.get("projection_contract")
        if (
            not isinstance(projection, dict)
            or projection.get("schema_version") != "template-native-projection-source-v1"
            or projection["digest"] != canonical_digest({k: v for k, v in projection.items() if k != "digest"})
            or not projection["pages"]
        ):
            raise ValueError("Pitch asset roster changed the complete checked projection")
        selected = []
        for page, item in enumerate(projection["pages"]):
            figure = item["figure_projection"]
            if item["figure"] is not (figure is not None):
                raise ValueError("Pitch asset roster omitted a configured page figure")
            if figure is not None:
                image = reader.read(figure["path"])
                if image.sha256 != figure["sha256"]:
                    raise ValueError("Pitch generated resource changed from its complete projection")
                selected.append((str(page), {"path": image.relative, "sha256": image.sha256}))
    else:
        raise ValueError("projection resource roster lacks a matching configured adapter")
    return [{"identity": identity, "asset": asset} for identity, asset in selected]
