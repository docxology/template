"""Reconstruct native Mermaid command membership from held Source and writer roles."""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.rendering._web_mermaid_source import web_mermaid_sources
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_format_pdf_source_decode_bounds import SourceImageDecodeBudget
from infrastructure.reporting.native_mermaid_production_output import production_consumer, replay_production_output
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


@dataclass(frozen=True)
class _Occurrence:
    consumer: str
    output: Path
    raw_sha256: str
    normalized_sha256: str
    png_sha256: str


def _declared_diagrams(body: bytes) -> dict[str, bytes]:
    """Read the literal standalone source table without importing analysis code."""
    if b"render_mermaid_png" not in body:
        return {}
    if len(body) > 1024 * 1024:
        raise ValueError("standalone Mermaid source exceeds its analysis script limit")
    tree = ast.parse(body)
    constants: dict[str, str] = {}
    selected: dict[str, bytes] = {}
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            name, literal = statement.targets[0], statement.value
            if isinstance(name, ast.Name) and isinstance(literal, ast.Constant) and isinstance(literal.value, str):
                if name.id in constants:
                    raise ValueError("standalone Mermaid source repeats a literal declaration")
                constants[name.id] = literal.value
        if (
            not isinstance(statement, ast.AnnAssign)
            or not isinstance(statement.target, ast.Name)
            or statement.target.id != "DIAGRAMS"
        ):
            continue
        table = statement.value
        if selected or not isinstance(table, ast.Dict) or not 0 < len(table.keys) <= 100:
            raise ValueError("standalone Mermaid source lacks one finite literal table")
        for key, value in zip(table.keys, table.values, strict=True):
            if (
                not isinstance(key, ast.Constant)
                or not isinstance(key.value, str)
                or Path(key.value).name != key.value
                or Path(key.value).suffix != ".png"
                or key.value in selected
                or not isinstance(value, ast.Call)
                or not isinstance(value.func, ast.Attribute)
                or not isinstance(value.func.value, ast.Name)
                or value.func.value.id not in constants
                or value.func.attr != "rstrip"
                or value.keywords
                or len(value.args) != 1
                or not isinstance(value.args[0], ast.Constant)
                or value.args[0].value != "\n"
            ):
                raise ValueError("unsupported or ambiguous standalone Mermaid caller declaration")
            selected[key.value] = constants[value.func.value.id].rstrip("\n").encode()
    if not selected or not all(selected.values()):
        raise ValueError("standalone Mermaid caller lacks its literal source cohort")
    return selected


def production_roster(commands: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    """Compare independent producers without treating host paths or PIDs as portable."""
    return [
        (
            command["consumer"],
            Path(command["output_label"]).name,
            command["raw_source"]["sha256"],
            command["normalized_source"]["sha256"],
            command["native_output"]["pixels"],
            command["native_output"]["glyphs"],
            command["native_output"]["used_default_faces"],
            command["native_output"]["paint_runtime"].get("runtime_sha256"),
        )
        for command in commands
    ]


def _inline_outputs(
    rows: list[dict[str, Any]], consumer: str, figures: Path, reader: SnapshotReader, scope: str
) -> list[_Occurrence]:
    expected = []
    for ordinal, row in enumerate(rows, start=1):
        stem = f"inline_mermaid_{ordinal:04d}_{row['normal_source_sha256'][:12]}"
        prefix = f"projects/{scope}/output/figures/mermaid_inline/{stem}"
        if (
            row["ordinal"] != ordinal
            or row["production_stem"] != stem
            or row.get("source", {}).get("path") != prefix + ".mmd"
            or row.get("png", {}).get("path") != prefix + ".png"
            or not row.get("raw_fence_body_sha256")
        ):
            raise ValueError("Mermaid production lacks its complete exact hydrated inline occurrence")
        source = reader.read(prefix + ".mmd")
        png = reader.read(prefix + ".png")
        if source.sha256 != row["source"]["sha256"] or png.sha256 != row["png"]["sha256"]:
            raise ValueError("Mermaid hydrated occurrence asset changed during replay")
        expected.append(
            _Occurrence(
                consumer,
                figures / "mermaid_inline" / (stem + ".png"),
                row["raw_fence_body_sha256"],
                source.sha256,
                png.sha256,
            )
        )
    return expected


def _web_outputs(
    parsers: tuple[ArtifactSnapshot, bytes, bytes, tuple[str, str]] | None,
    projection: dict[str, Any] | None,
    figures: Path,
) -> list[_Occurrence]:
    if parsers is None:
        return []
    from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, _normalise_mermaid_source

    source, first, second, _ = parsers
    text = source.content.decode()
    rows = [] if projection is None else projection["occurrences"]
    sources = web_mermaid_sources(text, first, second)
    if len(sources) != len(rows):
        raise ValueError("Mermaid Web parser and successful raster occurrence counts differ")
    expected = []
    for item, row in zip(sources, rows, strict=True):
        match = _MERMAID_BLOCK_RE.fullmatch(text[slice(*item.source_range)])
        if match is None or row["ordinal"] != item.producer_ordinal or row["raster_uri"] != item.raster_uri:
            raise ValueError("Mermaid Web parser occurrence differs from writer input")
        raw = match.group("source")
        normalized = (_normalise_mermaid_source(raw.strip()) + "\n").encode()
        expected.append(
            _Occurrence(
                "web",
                figures / item.raster_uri.removeprefix("../figures/"),
                hashlib.sha256(raw.encode()).hexdigest(),
                hashlib.sha256(normalized).hexdigest(),
                row["png"]["sha256"],
            )
        )
    return expected


def replay_stage_productions(
    commands: list[dict[str, Any]],
    reader: SnapshotReader,
    *,
    scope: str,
    original_project: Path,
    hydration: dict[str, Any],
    analysis_script: bytes | None,
    render_stage: bool,
    web_parsers: tuple[ArtifactSnapshot, bytes, bytes, tuple[str, str]] | None,
    web_projection: dict[str, Any] | None,
    deadline: float,
) -> list[dict[str, Any]]:
    """Check complete, ordered consumer-specific rosters before crediting any output."""
    remaining(deadline)
    figures = original_project / "output/figures"
    expected: list[_Occurrence] = []
    if render_stage:
        inputs = hydration["pdf_recomposition"]["mermaid_transformations"]
        expected.extend(_inline_outputs(inputs, "pdf", figures, reader, scope))
        expected.extend(_web_outputs(web_parsers, web_projection, figures))
        if inputs:
            from infrastructure.reporting.native_oracle_obligation_compiler import _required_formats

            if {"docx", "epub"}.intersection(_required_formats(scope, reader)):
                expected.extend(_inline_outputs(inputs, "portable", figures, reader, scope))
    elif analysis_script is not None:
        for name, raw in _declared_diagrams(analysis_script).items():
            png = reader.read(f"projects/{scope}/output/figures/{name}")
            expected.append(
                _Occurrence(
                    "standalone",
                    figures / name,
                    hashlib.sha256(raw).hexdigest(),
                    hashlib.sha256(raw + b"\n").hexdigest(),
                    png.sha256,
                )
            )
    if len(commands) != len(expected):
        raise ValueError("Mermaid stage omitted or repeated a declared Source production")
    from infrastructure.reporting.native_mermaid_placement import production_obligations

    budget = SourceImageDecodeBudget(len(expected))
    checked = []
    for command, item in zip(commands, expected, strict=True):
        remaining(deadline)
        if (
            command["scope"] != scope
            or production_consumer(command) != item.consumer
            or command["output_label"] != str(item.output)
            or _file(command["raw_source"], reader).sha256 != item.raw_sha256
            or _file(command["normalized_source"], reader).sha256 != item.normalized_sha256
            or _file(command["output"], reader).sha256 != item.png_sha256
        ):
            raise ValueError("Mermaid production differs from the corresponding Source occurrence or held output")
        output = replay_production_output(command, reader, budget, deadline=deadline)
        checked.append(
            {
                **command,
                "consumer": item.consumer,
                "project_path": f"projects/{scope}/" + item.output.relative_to(original_project).as_posix(),
                "native_output": output,
                "unresolved_edges": production_obligations(output),
            }
        )
    remaining(deadline)
    return checked
