"""Replay the complete paired publication boundary from its held historical inputs."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from infrastructure.reporting.native_selected_manuscript_transforms import binding, transmission_inputs
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader
from infrastructure.transmission.transmission_barcode_strip import (
    MANIFEST_FILENAME,
    STRIP_FILENAME,
    write_transmission_barcode_strip,
    write_transmission_manifest,
)
from infrastructure.transmission.transmission_bookends import FIGURE_NAME
from infrastructure.transmission.transmission_figure import write_transmission_diagram

TRANSMISSION_EDGE = "generated-transmission-figure-integrity-strip-and-publication-history-authority:"


def transmission_figures(scope: str) -> tuple[str, str]:
    root = f"projects/{scope}/output/figures"
    return f"{root}/{FIGURE_NAME}", f"{root}/{STRIP_FILENAME}"


def _products(
    config: ArtifactSnapshot, ledger: ArtifactSnapshot | None, scope: str, reader: SnapshotReader
) -> list[dict[str, Any]]:
    """Regenerate in isolation, then compare every byte to the real rendered inputs."""
    raw, context = transmission_inputs(config, ledger)
    authors = raw.get("authors")
    names = (*transmission_figures(scope), f"projects/{scope}/output/data/{MANIFEST_FILENAME}")
    result = []
    with tempfile.TemporaryDirectory(prefix="native-transmission-replay-") as temporary:
        work = Path(temporary)
        write_transmission_diagram(work / FIGURE_NAME, current={"doi": context.doi, "pdf_sha256": context.pdf_sha256})
        write_transmission_manifest(work / MANIFEST_FILENAME, context)
        write_transmission_barcode_strip(
            work / STRIP_FILENAME, context=context, authors=authors if isinstance(authors, list) else []
        )
        for path in names:
            held = reader.read(path)
            if held.content != (work / held.path.name).read_bytes():
                raise ValueError("transmission product differs from the actual config and publication history")
            result.append(binding(held))
    return result


def transmission_lineage(
    scope: str, hydration: dict[str, Any], stages: list[dict[str, Any]], reader: SnapshotReader
) -> dict[str, Any] | None:
    """Close only a genuine pair with continuous ledger custody, including absence."""
    rows = [
        row
        for row in hydration["ordered_inputs"]
        if row.get("transformation") == "Source-generated-transmission-boundary"
    ]
    if not rows:
        return None
    if [row["bookend"]["boundary"] for row in rows] != ["begin", "end"]:
        raise ValueError("transmission provenance requires both ordered reconstructed bookends")
    first, last = (row["bookend"] for row in rows)
    if any(first[key] != last[key] for key in ("ledger", "config")):
        raise ValueError("transmission bookends disagree about publication inputs")
    config = reader.read(first["config"]["path"])
    if binding(config) != first["config"]:
        raise ValueError("transmission config changed after reconstruction")
    relative = "output/data/publication_ledger.json"
    path = f"projects/{scope}/{relative}"
    ledger = reader.read(path) if first["ledger"] is not None else None
    if ledger is not None and binding(ledger) != first["ledger"]:
        raise ValueError("transmission ledger changed after reconstruction")
    if ledger is None and any(path not in row.get("absence_inputs", ()) for row in rows):
        raise ValueError("transmission ledger lacks a checked absence")
    previous = None
    for stage in stages:
        for boundary in ("incoming", "outgoing"):
            matches = [item for item in stage[boundary]["records"] if item["path"] == relative]
            if (ledger is None and matches) or (
                ledger is not None
                and (
                    len(matches) != 1
                    or matches[0]["sha256"] != ledger.sha256
                    or matches[0]["bytes"] != len(ledger.content)
                    or previous is not None
                    and matches[0] != previous
                )
            ):
                raise ValueError("publication history changed across supervised analysis or hydration")
            previous = matches[0] if matches else None
    if ledger is not None and not stages:
        # No observed historical ledger. An unauthenticated history cannot
        # establish the publication boundary from a copy of its own output.
        return None

    def check_absences() -> None:
        for row in rows:
            for missing in row.get("absence_inputs", ()):
                path = reader.root / missing
                if path.exists() or path.is_symlink():
                    raise ValueError("transmission ledger or receipt appeared during replay")

    check_absences()
    products = _products(config, ledger, scope, reader)
    check_absences()
    return {
        "boundaries": [row["consumed"] for row in rows],
        "ledger": first["ledger"],
        "config": first["config"],
        "figures": products[:2],
        "manifest": products[2],
    }
