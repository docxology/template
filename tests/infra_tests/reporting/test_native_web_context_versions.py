"""Retained Web composition versions govern semantic, Mermaid and ordinal replay."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

from infrastructure.core.pipeline.artifacts import snapshot_current_artifact_manifest
from infrastructure.rendering._web_source_context import compose_web_source_context
from infrastructure.rendering.manuscript_composition import COMBINED_RELATIVE_PATH, write_manuscript_composition
from infrastructure.rendering.manuscript_ordinal_anchors import (
    annotate_manuscript_ordinals,
    require_complete_ordinal_ast_equivalence,
)
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_semantic_source import (
    semantic_source_plan,
    semantic_web_context,
    web_context_rebases_figures,
)
from infrastructure.reporting.native_html_hydration_ordinals import compose_html_ordinal_input
from infrastructure.reporting.native_hydration_reconstruction import _combined_body
from infrastructure.reporting.native_web_mermaid_comparison import authored_context
from infrastructure.reporting.native_web_mermaid_semantic_source import WebSemanticInput
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.validation.publication.rendered_provenance import write_rendered_provenance_receipt
from infrastructure.validation.rendered_snapshot import build_current_rendered_snapshot
from infrastructure.validation.output.validator import collect_detailed_validation_results
from tests.infra_tests.validation._rendered_provenance_helpers import _green_project

PROJECT = "templates/template_sia"
_PLAIN = "web-renderer-source-context-v"
_PAPER = "web-renderer-paper-source-context-v"


@pytest.mark.parametrize("frontmatter", [False, True])
@pytest.mark.parametrize("version", ["2", "3"])
def test_replay_preserves_recorded_web_context(tmp_path: Path, frontmatter: bool, version: str) -> None:
    original = _green_project(tmp_path, hydrated=False, track_sources=True)
    project = original.rename(original.with_name("template_sia"))
    manuscript = project / "manuscript"
    settings = {"paper": {"frontmatter": ["00a_plate.md"]}} if frontmatter else {}
    (manuscript / "config.yaml").write_text(yaml.safe_dump(settings))
    plate = manuscript / ("00a_plate.md" if frontmatter else "00_abstract.md")
    (project / "output/figures/plot.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle r="1"/></svg>')
    plate.write_bytes(b"# Plate\n\n![Figure](../output/figures/plot.svg){#fig:plate}\n")
    paths = [plate, *sorted(path for path in manuscript.glob("*.md") if path != plate)]
    bodies = tuple(path.read_bytes() for path in paths)
    count = int(frontmatter)
    algorithm = (_PAPER if frontmatter else _PLAIN) + version
    canonical = _combined_body(algorithm, bodies, settings, None)
    assert canonical is not None and (b"../output/figures/plot.svg" in canonical) == (version == "2")
    combined = project / COMBINED_RELATIVE_PATH
    combined.write_bytes(canonical)
    write_manuscript_composition(project, PROJECT, paths, combined, algorithm=algorithm)
    subprocess.run(["git", "add", "--", "projects"], cwd=tmp_path, check=True)
    snapshot_current_artifact_manifest(project / "output")
    snapshot = build_current_rendered_snapshot(tmp_path, PROJECT)
    report = project / "output/reports/validation_report.json"
    payload = json.loads(report.read_text())
    payload["validated_inputs"] = snapshot.validated_inputs_dict()
    payload["output_statistics"]["detailed_validation"] = collect_detailed_validation_results(
        project / "output", enabled_formats=("html",)
    )
    report.write_text(json.dumps(payload))
    write_rendered_provenance_receipt(tmp_path, PROJECT)
    reader = SnapshotReader(tmp_path)
    artifact = NativeArtifact("manuscript:html", "html", "output/web/index.html")
    content, sources, _ = semantic_source_plan(tmp_path, PROJECT, artifact, reader)
    assert content == canonical
    held = reader.read(combined.relative_to(tmp_path).as_posix())
    # A no-diagram writer consumes the same Markdown without substitutions.
    pandoc = shutil.which("pandoc")
    if not pandoc:
        pytest.skip("requires Pandoc")
    with Path(pandoc).open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    writer = WebSemanticInput(held, held, held, (), (pandoc, digest))
    raw = authored_context(tmp_path, PROJECT, sources, writer, reader)
    rebase = web_context_rebases_figures(algorithm, count)
    assert raw == compose_web_source_context(bodies, count, rebase_figures=rebase).encode()
    assert compose_html_ordinal_input(bodies, frontmatter_count=count, rebase_figures=rebase) == canonical
    assert reader.unchanged()

    combined.write_bytes(canonical + b"extra")
    with pytest.raises(ValueError, match="recorded composition"):
        semantic_web_context(SnapshotReader(tmp_path), PROJECT, sources, count)
    combined.write_bytes(canonical)

    # A receipt with the wrong version must fail even if the other algorithm matches.
    wrong = (_PAPER if frontmatter else _PLAIN) + ("3" if version == "2" else "2")
    write_manuscript_composition(project, PROJECT, paths, combined, algorithm=wrong)
    with pytest.raises(ValueError, match="recorded composition"):
        semantic_web_context(SnapshotReader(tmp_path), PROJECT, sources, count)
    with pytest.raises(ValueError, match="held Source inputs"):
        semantic_web_context(SnapshotReader(tmp_path), PROJECT, sources[::-1], count)


@pytest.mark.parametrize("version", ["2", "3"])
def test_annotated_web_context_uses_same_figure_spelling(version: str) -> None:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        pytest.skip("requires Pandoc")
    bodies = (b"![Plot](../../figures/x.png)\n", b"Score 42.")
    annotated, anchors = annotate_manuscript_ordinals(
        bodies, ((1, 1, "SCORE", 6, 8, hashlib.sha256(b"42").hexdigest()),)
    )
    algorithm = _PLAIN + version
    canonical = _combined_body(algorithm, bodies, {}, None)
    assert canonical is not None
    marked = compose_html_ordinal_input(
        annotated, boundary_bodies=bodies, rebase_figures=web_context_rebases_figures(algorithm, 0)
    )

    def parse(text: bytes) -> bytes:
        return subprocess.run(
            [pandoc, "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"],
            input=text,
            capture_output=True,
            timeout=20,
            check=True,
        ).stdout

    assert require_complete_ordinal_ast_equivalence(parse(marked), parse(canonical), anchors)


def test_unknown_or_wrong_partition_cannot_select_a_replay_version() -> None:
    for algorithm, count in ((_PLAIN + "4", 0), (_PLAIN + "3", 1), (_PAPER + "2", 0), ("fake-v3", 0)):
        with pytest.raises(ValueError, match="source partition"):
            web_context_rebases_figures(algorithm, count)
    assert not web_context_rebases_figures("web-renderer-combine-v1", 0)
    assert not web_context_rebases_figures("shared-paper-frontmatter-markdown-v1", 1)
