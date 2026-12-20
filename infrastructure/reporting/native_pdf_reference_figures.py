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
from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime
from infrastructure.reporting.native_pdf_reference_cover import (
    _COVER,
    cover_commands,
    select_pdf_cover,
    verify_staged_cover,
)
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from PIL import Image

# A complete AST occurrence must independently select the same local resource.
# Do not resolve TeX operands against the host, follow absolute paths or search
# for a similarly named image. Both real reference writers use the same sibling.
_GRAPHIC = re.compile(
    r"\\includegraphics(?:\[(?P<options>(?:[^\[\]\\%]|\{[\[\]]\}|"
    r"\\(?:linewidth|textheight|textwidth|textbackslash)(?![a-zA-Z@])|\\[_%&{}]|\\\^\{\}|"
    r"\\texorpdfstring\{\\ensuremath\{\\(?:times\}\}\{x|to\}\}\{->|Delta\}\}\{Delta)\}){1,4096})\])?"
    r"\{(?P<target>(?:\.\./)?figures/(?P<name>(?:mermaid_inline/|gallery/gallery_)?"
    r"[A-Za-z0-9][A-Za-z0-9_-]{0,180}\.png))\}"
)


def _operand(tex: str, start: int) -> re.Match[str]:
    match = _GRAPHIC.match(tex, start)
    if not match or len(match["options"] or "") > 4096:
        raise ProjectionSourceUnsupported("whole PDF figure needs an exact Source-relative PNG operand")
    return match


def project_pdf_figure_paths(tex: str, manuscript: Path, output: Path, *, deadline: float) -> str:
    """Apply the writer only to admitted graphics, before config-driven title injection."""
    from infrastructure.rendering._pdf_figure_paths import fix_figure_paths

    parts: list[str] = []
    cursor = 0
    for ordinal, call in enumerate(re.finditer(r"\\includegraphics\b", tex)):
        remaining(deadline)
        if ordinal >= 20_000:
            raise ProjectionSourceUnsupported("whole PDF figure operands are excessive")
        match = _operand(tex, call.start())
        actual = fix_figure_paths(match[0], manuscript, output)
        expected = tex[call.start() : match.start("target")] + "../figures/" + match["name"] + "}"
        if actual != expected:
            raise ProjectionSourceUnsupported("PDF writer changed more than the exact figure prefix")
        parts.extend((tex[cursor : call.start()], actual))
        cursor = match.end()
    return "".join((*parts, tex[cursor:]))


def _verify_png(data: bytes) -> None:
    with Image.open(BytesIO(data), formats=["PNG"]) as png:
        if png.width * png.height > 32_000_000 or getattr(png, "is_animated", False):
            raise ProjectionSourceUnsupported("whole PDF reference requires a bounded static PNG")
        png.verify()


def freeze_pdf_reference_figures(
    root: Path,
    directory: Path,
    scope: str,
    inputs: PDFSourceInputs,
    ast: bytes,
    tex: str,
    *,
    deadline: float,
    cover: dict[str, str] | None = None,
    guard: SnapshotReader | None = None,
) -> list[dict[str, str]]:
    """Stage PNGs at their original relative operands, preserving every occurrence."""
    remaining(deadline)
    calls = list(re.finditer(r"\\includegraphics\b", tex))
    if not calls or len(calls) > 20_000:
        raise ProjectionSourceUnsupported("whole PDF figure operands are missing or excessive")
    reader = SnapshotReader(root) if guard is None else guard
    if reader.root != root or cover != select_pdf_cover(scope, inputs, reader):
        raise ValueError("PDF reference cover differs from the independent Source selection")
    if cover is not None:
        source = directory / "projection/source"
        verify_staged_cover(inputs, cover, source.relative_to(root), reader)
        _verify_png(reader.read(cover["path"]).content)
        _, command = cover_commands(inputs, cover, source)
        if not tex.startswith(command, calls[0].start()) or tex.count(command) != 1:
            raise ProjectionSourceUnsupported("whole PDF title needs the exact first configured cover command")
        calls = calls[1:]
    plan = compile_pdf_semantic_plan("manuscript:pdf", inputs.sources, ast)
    images = [row for row in plan.occurrences if row["kind"] == "Image"]
    if len(images) != len(calls):
        raise ProjectionSourceUnsupported("whole PDF figure operands differ from the Source occurrence count")
    selected = []
    for call, image in zip(calls, images, strict=True):
        remaining(deadline)
        match = _operand(tex, call.start())
        value = image["content"]
        if (
            match["target"] != "../figures/" + match["name"]
            or not isinstance(value, list)
            or len(value) != 3
            or not isinstance(value[2], list)
            or len(value[2]) != 2
            or value[2][0] not in (match["target"], "figures/" + match["name"])
        ):
            raise ProjectionSourceUnsupported("whole PDF figure needs exact ordered Source-relative PNG operands")
        selected.append(match["name"])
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
            _verify_png(body.content)
            staged[name] = body.content
        rows.append({"identity": image["identity"], "name": name, **asset})
    if not reader.unchanged():
        raise ValueError("whole PDF source figure inputs changed during selection")
    folder = directory / "figures"
    create_private_native_directory(root, folder)
    for subfolder in ("mermaid_inline", "gallery"):
        if any(name.startswith(subfolder + "/") for name in staged):
            create_private_native_directory(root, folder / subfolder)
    for name, data in staged.items():
        remaining(deadline)
        atomic_write_bytes_confined(root, folder / name, data, mode=0o600)
        if reader.read((folder / name).relative_to(root).as_posix()).content != data:
            raise ValueError("whole PDF private figure bytes differ from Source")
    if not reader.unchanged():
        raise ValueError("whole PDF original or staged figure inputs changed")
    return rows


def _private_images(rows: list[dict[str, str]], cover: dict[str, str] | None) -> dict[str, tuple[str, str]]:
    """Assign one flat compiler name per distinct projected file, preserving repeated uses."""
    images: dict[str, tuple[str, str]] = {}
    for row in rows:
        path = "figures/" + row["name"]
        if not _GRAPHIC.fullmatch(r"\includegraphics{../" + path + "}"):
            raise ValueError("whole PDF private graphics require exact admitted figure names")
        _, digest = images.setdefault(path, (f"figure-{len(images):06d}.png", row["sha256"]))
        if digest != row["sha256"]:
            raise ValueError("whole PDF repeated figure has inconsistent Source bytes")
    if cover is not None:
        if not _COVER.fullmatch(cover["name"]):
            raise ValueError("whole PDF private cover has no admitted name")
        images["projection/source/" + cover["name"]] = ("cover.png", cover["sha256"])
    return images


def stage_pdf_reference_figures(
    runtime: CitationRuntime,
    inputs: PDFSourceInputs,
    tex: bytes,
    rows: list[dict[str, str]],
    guard: SnapshotReader,
    *,
    cover: dict[str, str] | None,
) -> bytes:
    """Keep the independent projection and its math offsets. Relocate only validated operands for this TeX job."""
    remaining(runtime.deadline)
    reference = runtime.directory.parent
    images = _private_images(rows, cover)
    text = tex.decode()
    calls = list(re.finditer(r"\\includegraphics\b", text))
    if len(calls) != len(rows) + int(cover is not None) or len(calls) > 20_000 or guard.root != runtime.root:
        raise ValueError("whole PDF compiler graphics differ from the projected cohort")
    spans: list[tuple[int, int, str]] = []
    if cover is not None:
        _, command = cover_commands(inputs, cover, reference / "projection/source")
        first = calls[0].start()
        path = "projection/source/" + cover["name"]
        if not text.startswith(command, first) or text.count(command) != 1:
            raise ValueError("whole PDF compiler changed the projected cover command")
        start = first + command.rindex("../" + path)
        spans.append((start, start + len("../" + path), images[path][0]))
        calls = calls[1:]
    for call, row in zip(calls, rows, strict=True):
        remaining(runtime.deadline)
        match = _operand(text, call.start())
        path = "figures/" + row["name"]
        if match["target"] != "../" + path:
            raise ValueError("whole PDF compiler changed an ordered projected figure")
        spans.append((*match.span("target"), images[path][0]))

    # Use the runtime's own input inventory for every pass. Older kpathsea
    # releases reject even confined parent references with openin_any=p.
    for source, (name, digest) in images.items():
        remaining(runtime.deadline)
        body = guard.read((reference / source).relative_to(runtime.root).as_posix())
        if body.sha256 != digest:
            raise ValueError("whole PDF projected graphic changed before private compilation")
        private = runtime.freeze(name, body.content)
        if guard.read(private.relative_to(runtime.root).as_posix()).content != body.content:
            raise ValueError("whole PDF private compiler graphic differs from its projection")
    if not guard.unchanged():
        raise ValueError("whole PDF graphics changed across private compiler staging")

    pieces: list[str] = []
    cursor = 0
    for start, end, replacement in spans:
        pieces.extend((text[cursor:start], replacement))
        cursor = end
    return "".join((*pieces, text[cursor:])).encode()


def verify_pdf_reference_figures(
    rows: list[dict[str, str]],
    custody: dict[str, Any],
    directory: Path,
    relative: Path,
    reader: SnapshotReader,
    *,
    deadline: float,
    cover: dict[str, str] | None = None,
) -> list[dict[str, dict[str, str]]]:
    """Join a single compiler's exact recorder/backend inventory to both retained copies.

    The producer's absolute directory only labels native observations. Reopen
    the projected and compiler-local files under the admitted portable root.
    """
    remaining(deadline)
    images = _private_images(rows, cover)
    actual = [
        row
        for row in custody["before"]
        if Path(row["path"]).is_relative_to(directory.parent / "figures") or Path(row["path"]).suffix.lower() == ".png"
    ]
    if custody["before"] != custody["after"] or len(actual) != len(images):
        raise ValueError("whole PDF recorded figure cohort changed or is incomplete")
    expected = []
    artifacts = []
    for path, (name, digest) in sorted(images.items(), key=lambda pair: pair[1][0]):
        remaining(deadline)
        projected = reader.read((relative.parent / path).as_posix())
        private = reader.read((relative / name).as_posix())
        if projected.sha256 != digest or private.content != projected.content:
            raise ValueError("whole PDF retained private image differs from the Source selection")
        expected.append({"name": name, "path": str(directory / name), "sha256": digest, "bytes": len(private.content)})
        artifacts.append(
            {
                "projected": {"path": projected.relative, "sha256": digest},
                "compiled": {"path": private.relative, "sha256": digest},
            }
        )
    if actual != expected:
        raise ValueError("whole PDF tool did not read the exact frozen Source figures")
    return artifacts
