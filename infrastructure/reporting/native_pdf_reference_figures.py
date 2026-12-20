"""Freeze source-selected relative graphics for private manuscript reference builds."""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_contracts import create_private_native_directory
from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_format_scientific_pdf_observer import compile_scientific_pdf_assets
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from PIL import Image

# A complete AST occurrence must independently select the same local resource.
# Do not resolve TeX operands against the host, follow absolute paths or search
# for a similarly named image. Both real reference writers use the same sibling.
_GRAPHIC = re.compile(
    r"\\includegraphics(?:\[(?:[^\[\]\\%]|\\(?:linewidth|textheight|textwidth|[_%&])){1,4096}\])?\{\.\./figures/((?:mermaid_inline/)?[A-Za-z0-9][A-Za-z0-9_-]{0,180}\.png)\}"
)


def freeze_pdf_reference_figures(
    root: Path,
    directory: Path,
    scope: str,
    inputs: PDFSourceInputs,
    ast: bytes,
    tex: str,
    *,
    deadline: float,
) -> list[dict[str, str]]:
    """Stage PNGs at their original relative operands, preserving every occurrence."""
    remaining(deadline)
    calls = list(re.finditer(r"\\includegraphics\b", tex))
    if not calls or len(calls) > 20_000:
        raise ProjectionSourceUnsupported("whole PDF figure operands are missing or excessive")
    plan = compile_pdf_semantic_plan("manuscript:pdf", inputs.sources, ast)
    images = [row for row in plan.occurrences if row["kind"] == "Image"]
    if len(images) != len(calls):
        raise ProjectionSourceUnsupported("whole PDF figure operands differ from the Source occurrence count")
    selected = []
    for call, image in zip(calls, images, strict=True):
        remaining(deadline)
        match = _GRAPHIC.match(tex, call.start())
        value = image["content"]
        if (
            not match
            or not isinstance(value, list)
            or len(value) != 3
            or not isinstance(value[2], list)
            or len(value[2]) != 2
            or value[2][0] != "../figures/" + match[1]
        ):
            raise ProjectionSourceUnsupported("whole PDF figure needs exact ordered Source-relative PNG operands")
        selected.append(match[1])
    reader = SnapshotReader(root)
    assets = compile_scientific_pdf_assets(root, scope, inputs, plan, reader, deadline=deadline)
    if len(assets) != len(images):
        raise ValueError("whole PDF Source image occurrence identities are ambiguous")
    staged: dict[str, bytes] = {}
    rows = []
    for name, image in zip(selected, images, strict=True):
        remaining(deadline)
        asset = assets[image["identity"]]
        if asset["path"] != f"projects/{scope}/output/figures/{name}":
            raise ProjectionSourceUnsupported("whole PDF figure differs from the Source writer selection")
        body = reader.read(asset["path"])
        if body.sha256 != asset["sha256"]:
            raise ValueError("whole PDF Source image changed before freezing")
        if name not in staged:
            with Image.open(BytesIO(body.content), formats=["PNG"]) as png:
                if png.width * png.height > 32_000_000 or getattr(png, "is_animated", False):
                    raise ProjectionSourceUnsupported("whole PDF reference requires a bounded static PNG")
                png.verify()
            staged[name] = body.content
        rows.append({"identity": image["identity"], "name": name, **asset})
    if not reader.unchanged():
        raise ValueError("whole PDF source figure inputs changed during selection")
    folder = directory / "figures"
    create_private_native_directory(root, folder)
    if any(name.startswith("mermaid_inline/") for name in staged):
        create_private_native_directory(root, folder / "mermaid_inline")
    for name, data in staged.items():
        remaining(deadline)
        atomic_write_bytes_confined(root, folder / name, data, mode=0o600)
        if reader.read((folder / name).relative_to(root).as_posix()).content != data:
            raise ValueError("whole PDF private figure bytes differ from Source")
    if not reader.unchanged():
        raise ValueError("whole PDF original or staged figure inputs changed")
    return rows


def verify_pdf_reference_figures(
    rows: list[dict[str, str]],
    custody: dict[str, Any],
    directory: Path,
    relative: Path,
    reader: SnapshotReader,
    *,
    deadline: float,
) -> None:
    """Require the exact private dependency during discovery and fresh compilation.

    Producer paths identify original tool observations only. Reopen just the
    portable members inside the actual admitted attempt.
    """
    remaining(deadline)
    folder = directory / "figures"
    actual = [
        row
        for row in custody["before"]
        if Path(row["path"]).is_relative_to(folder) or Path(row["path"]).suffix.lower() == ".png"
    ]
    names = {row["name"]: row["sha256"] for row in rows}
    if custody["before"] != custody["after"] or len(actual) != len(names):
        raise ValueError("whole PDF recorded figure cohort changed or is incomplete")
    expected = []
    for name, digest in sorted(names.items()):
        remaining(deadline)
        body = reader.read((relative / "figures" / name).as_posix())
        if body.sha256 != digest:
            raise ValueError("whole PDF retained private image differs from the Source selection")
        expected.append(
            {"name": Path(name).name, "path": str(folder / name), "sha256": digest, "bytes": len(body.content)}
        )
    if actual != expected:
        raise ValueError("whole PDF tool did not read the exact frozen Source figures")
