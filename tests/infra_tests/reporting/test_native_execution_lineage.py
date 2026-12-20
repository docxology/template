"""Execution and manuscript DATA joins. No test constructs native authority."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_code_native_locations import _held, _selected
from infrastructure.reporting.native_execution_lineage import HYDRATION_STAGE, _origin, completed_origins
from infrastructure.reporting.native_hydration_lineage import project_tokens
from infrastructure.reporting.native_oracle_phase import _html_execution_edges
from infrastructure.reporting.native_oracle_selected_lineage import (
    _comparable_lineage,
    _occurrences,
    selected_asset_lineage_residuals,
)
from infrastructure.reporting.native_projection_lineage import projected_assets
from infrastructure.reporting.native_selected_manuscript_transforms import (
    PROJECT_WRITERS,
    binding,
    reconstruct_project_authored_hydration,
    reconstruct_transmission_bookend,
)
from infrastructure.reporting.native_slide_hydration_ordinals import slide_assets, slide_paint_endpoints
from infrastructure.reporting.native_transmission_lineage import transmission_lineage
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.transmission.transmission_bookends import write_transmission_bookends

SCOPE = "templates/template_template"
PROJECT = "projects/" + SCOPE
STAGE = "analysis:scripts/generate_manuscript_metrics.py"


def _write(root: Path, name: str, content: bytes) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _stage(key: str, before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "stage_key": key,
        "script": {"path": f"{PROJECT}/{key.partition(':')[2]}"},
        "observed_process": {
            "pid": 2,
            "original_exit_code": 0,
            "observed_exit_code": 0,
            "timed_out": False,
            "custody_refused": False,
            "request_digest": "a" * 64,
            "analysis_nonce": "b" * 32,
        },
        "native_stage_original": {"worker_pid": 2, "actual_signed_os_exit": 0, "script_completion_intent": 0},
        "incoming": {"records": before},
        "outgoing": {"records": after},
    }


def _metric(tmp_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    content = b'{"run":{"count":42}}\n'
    name = "output/data/metrics.json"
    retained = "output/.pipeline/analysis-data/run/blobs/" + hashlib.sha256(content).hexdigest()
    for path in (name, retained):
        _write(tmp_path, f"{PROJECT}/{path}", content)
    reader = SnapshotReader(tmp_path)
    actual = reader.read(f"{PROJECT}/{name}")
    return binding(actual), {
        **binding(actual),
        "path": name,
        "retained_path": retained,
        "retained": binding(reader.read(f"{PROJECT}/{retained}")),
        "native_identity": list(actual.identity),
    }


def test_completed_output_requires_original_bytes_and_excludes_reusable_input(tmp_path: Path) -> None:
    actual, metric = _metric(tmp_path)
    assert completed_origins([_stage(STAGE, [metric], [metric])], SCOPE) == ({}, False)
    stages = [_stage(STAGE, [], [metric]), _stage(HYDRATION_STAGE, [metric], [metric])]
    origins, bridge = completed_origins(stages, SCOPE)
    assert bridge
    assert _origin(actual, Path(PROJECT), origins, SnapshotReader(tmp_path))["producer_stage"] == STAGE
    _write(tmp_path, metric["retained"]["path"], b'{"run":{"count":43}}\n')
    with pytest.raises(ValueError, match="retained output"):
        _origin(actual, Path(PROJECT), origins, SnapshotReader(tmp_path))


@pytest.mark.parametrize("edge", ["worker", "timeout", "exit", "custody", "identity", "omission", "retained"])
def test_successful_stage_requires_continuity_and_real_completion(tmp_path: Path, edge: str) -> None:
    _, row = _metric(tmp_path)
    first = _stage(STAGE, [], [row])
    later = copy.deepcopy(row)
    second = _stage(HYDRATION_STAGE, [later], [later])
    if edge == "worker":
        first["native_stage_original"]["worker_pid"] += 1
    elif edge == "timeout":
        first["observed_process"]["timed_out"] = True
    elif edge == "exit":
        first["native_stage_original"]["actual_signed_os_exit"] = 1
    elif edge == "custody":
        first["observed_process"]["custody_refused"] = True
    elif edge == "identity":
        later["native_identity"][0] += 1
    elif edge == "omission":
        second["incoming"]["records"].clear()
    else:
        row["retained"]["sha256"] = "b" * 64
    with pytest.raises(ValueError):
        completed_origins([first, second], SCOPE)


def test_bridge_permits_only_source_declared_mutable_metadata(tmp_path: Path) -> None:
    _, row = _metric(tmp_path)
    metadata = {**row, "path": "output/data/manuscript_metadata.json"}
    stages = [_stage(STAGE, [], [row]), _stage(HYDRATION_STAGE, [row, metadata], [row, metadata])]
    assert completed_origins(stages, SCOPE)[1]
    metadata["path"] = "output/data/unrelated.json"
    with pytest.raises(ValueError, match="lost custody"):
        completed_origins(stages, SCOPE)


def test_figure_origin_is_required_even_after_native_qualification(tmp_path: Path) -> None:
    name = PROJECT + "/output/figures/chart.png"
    _write(tmp_path, name, b"held scientific input")
    image = binding(SnapshotReader(tmp_path).read(name))
    role = {"producer_stage": STAGE, "body": image}
    asset = {"path": name, "sha256": image["sha256"]}
    observer = {"office_complete_source": {"reference": {"figures": [{"source": asset}], "cover": None}}}
    facts = {
        "scope": SCOPE,
        "generated_figure_roles": [role],
        "execution_lineage": {"generated": [role], "transmission": None, "inline_figures": []},
    }
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer)
    assert not selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    facts["execution_lineage"]["generated"] = []
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    asset["sha256"] = "2" * 64
    with pytest.raises(ValueError, match="observed producer"):
        selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)


def test_template_metrics_keep_authored_occurrences_and_exclude_literal_dollars(tmp_path: Path) -> None:
    original = b"${run_count} $$ $run_count\n"
    result = reconstruct_project_authored_hydration(SCOPE, original, {"run": {"count": 42}})
    assert result is not None
    consumed, mapping = result
    source_path = PROJECT + "/manuscript/01_metrics.md"
    output_path = PROJECT + "/output/manuscript/01_metrics.md"
    _write(tmp_path, source_path, original)
    _write(tmp_path, output_path, consumed)
    reader = SnapshotReader(tmp_path)
    row = {
        "ordinal": 1,
        "source": binding(reader.read(source_path)),
        "consumed": binding(reader.read(output_path)),
        "transformation": "Source-selected-project-authored-hydration",
        "project_hydration": {
            **mapping,
            "writer": {"path": PROJECT + "/" + PROJECT_WRITERS[SCOPE], "sha256": "f" * 64, "bytes": 1},
        },
    }
    hydration = {"scope": SCOPE, "ordered_inputs": [row]}
    occurrences, residuals = _occurrences(hydration)
    assert not residuals
    assert [(site["key"], site["ordinal"]) for site in occurrences] == [("run_count", 1), ("run_count", 3)]
    assert _selected(hydration, [row["consumed"]])[0] == occurrences
    assert _held(row["consumed"], reader).content == consumed
    with pytest.raises(ValueError, match="length"):
        _held({**row["consumed"], "bytes": 1}, reader)
    row["project_hydration"]["output_mapping_complete"] = False
    with pytest.raises(ValueError, match="occurrence map"):
        project_tokens(SCOPE, row)


@pytest.mark.parametrize("artifact", ["manuscript:html", "section:02_metrics.md:html"])
def test_html_consumption_binds_the_actual_execution_and_ordered_section(artifact: str) -> None:
    inputs = [
        {"path": PROJECT + "/output/manuscript/" + path, "sha256": "f" * 64, "bytes": 3}
        for path in ("01_intro.md", "02_metrics.md")
    ]
    facts = {
        "scope": SCOPE,
        "source_binding": ["commit", "source"],
        "pipeline_run_id": "core",
        "execution_lineage": {"pipeline_run_id": "core", "source_inputs": inputs},
    }
    owned = inputs if artifact == "manuscript:html" else inputs[1:]
    admission = {
        "commit": "commit",
        "source_identity": "source",
        "consumption": {"scope": SCOPE, "artifact_id": artifact, "run_id": "original", "source_inputs": list(owned)},
    }
    observer = {"observation": {"source_fidelity": {"source_admission": admission}}}
    assert _html_execution_edges(facts, artifact, observer, "original") == ()
    assert _html_execution_edges(facts, artifact, {}, "original")
    with pytest.raises(ValueError, match="executed Source"):
        _html_execution_edges(facts, artifact, observer, "current")
    admission["consumption"]["source_inputs"] = [inputs[0]]
    with pytest.raises(ValueError, match="executed Source"):
        _html_execution_edges(facts, artifact, observer, "original")


@pytest.fixture
def build_epoch() -> Iterator[str]:
    name = "SOURCE_DATE_EPOCH"
    before = os.environ.get(name)
    try:
        os.environ[name] = "1704067200"
        yield os.environ[name]
    finally:
        if before is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = before


def test_real_bookend_assets_and_manifest_must_survive_independent_regeneration(
    tmp_path: Path, build_epoch: str
) -> None:
    config = PROJECT + "/manuscript/config.yaml"
    _write(
        tmp_path,
        config,
        b"paper:\n  title: Example\n  version: '2.1'\npublication:\n  transmission_bookends:\n    enabled: true\n",
    )
    outputs = write_transmission_bookends(tmp_path / PROJECT, SCOPE, repo_root=tmp_path)
    assert outputs is not None
    rows = []
    reader = SnapshotReader(tmp_path)
    for path in outputs:
        rebuilt, details = reconstruct_transmission_bookend(reader.read(config), None, path.name)
        actual = reader.read(path.relative_to(tmp_path).as_posix())
        assert actual.content == rebuilt
        rows.append(
            {
                "transformation": "Source-generated-transmission-boundary",
                "consumed": binding(actual),
                "bookend": details,
                "absence_inputs": [PROJECT + "/output/data/publication_ledger.json"],
            }
        )
    graph = {"ordered_inputs": rows}
    result = transmission_lineage(SCOPE, graph, [], reader)
    assert result is not None and len(result["figures"]) == 2 and reader.unchanged()
    # The real stage regenerates the pair immediately before hydration.
    # A new inode is allowed only for these independently reproduced bytes.
    strip = result["figures"][1]
    record = {**strip, "path": strip["path"].removeprefix(PROJECT + "/")}
    stages = [_stage(STAGE, [record], [record]), _stage(HYDRATION_STAGE, [], [])]
    stages[1]["incoming"]["records"] = [{**record, "native_identity": [1]}]
    assert completed_origins(stages, SCOPE, transmission=result)[1]
    stages[1]["incoming"]["records"][0]["sha256"] = "b" * 64
    with pytest.raises(ValueError, match="lost custody"):
        completed_origins(stages, SCOPE, transmission=result)
    os.environ["SOURCE_DATE_EPOCH"] = str(int(build_epoch) + 366 * 86400)
    with pytest.raises(ValueError, match="transmission product"):
        transmission_lineage(SCOPE, graph, [], SnapshotReader(tmp_path))
    os.environ["SOURCE_DATE_EPOCH"] = build_epoch
    for item in (result["manifest"], *result["figures"]):
        output = tmp_path / item["path"]
        held = output.read_bytes()
        output.write_bytes(held + b"!")
        with pytest.raises(ValueError, match="transmission product"):
            transmission_lineage(SCOPE, graph, [], SnapshotReader(tmp_path))
        output.write_bytes(held)
    _write(tmp_path, PROJECT + "/output/data/publication_ledger.json", b'{"releases":[]}')
    with pytest.raises(ValueError, match="appeared"):
        transmission_lineage(SCOPE, graph, [], SnapshotReader(tmp_path))


def test_slide_assets_and_equal_numbers_follow_selected_native_ast_identity(tmp_path: Path) -> None:
    ast = (
        b'{"pandoc-api-version":[1,22],"meta":{},"blocks":[{"t":"Para","c":[{"t":"Str","c":"7"},{"t":"Str","c":"7"}]}]}'
    )
    contract = {"occurrences": [{"kind": "image", "target": "../figures/plot.png", "identity": "blocks/1"}]}
    paint = {
        "contract": contract,
        "findings": [],
        "blockers": [],
        "occurrences": [{"identity": "blocks/0/c/0"}, {"identity": "blocks/0/c/1"}],
    }
    observer = {
        "manuscript_projection": {"source": {"contract": contract}},
        "observation": {"source_paint": paint},
    }
    _write(tmp_path, PROJECT + "/output/figures/plot.png", b"held bytes")
    [(identity, image)] = slide_assets(observer, SCOPE, SnapshotReader(tmp_path))
    assert identity == "blocks/1" and image["sha256"] == hashlib.sha256(b"held bytes").hexdigest()
    site = {"kind": "literal-codepoint", "ast_path": ["blocks", 0, "c", 1, "c"]}
    position = {"start": {**site, "offset": 0}, "end": {**site, "offset": 1}}
    selected = slide_paint_endpoints(ast, position, observer)
    assert selected["roles"][0]["endpoints"] == [{"identity": "blocks/0/c/1"}]
    paint["occurrences"].pop()
    assert slide_paint_endpoints(ast, position, observer)["residuals"]


def test_pitch_projection_requires_same_produced_resource_and_keeps_repeated_pages(tmp_path: Path) -> None:
    scope = "templates/template_pitch_deck"
    name = f"projects/{scope}/output/figures/diagram.png"
    _write(tmp_path, name, b"held slide input")
    reader = SnapshotReader(tmp_path)
    image = reader.read(name)
    page = {"figure": True, "figure_projection": {"path": name, "sha256": image.sha256}}
    artifact = NativeArtifact("pitch:short:pdf", "pdf", f"projects/{scope}/output/pdf/deck.pdf")
    projection = {"schema_version": "template-native-projection-source-v1", "pages": [page, page]}
    observer = {"projection_contract": {**projection, "digest": canonical_digest(projection)}}
    entries = projected_assets(scope, artifact, observer, reader)
    assert entries is not None and [entry["identity"] for entry in entries] == ["0", "1"]
    assert entries[0]["asset"] == entries[1]["asset"]
    _write(tmp_path, name, b"changed slide input")
    with pytest.raises(ValueError, match="resource changed"):
        projected_assets(scope, artifact, observer, SnapshotReader(tmp_path))


def test_retained_current_semantics_allow_distinct_run_paths_but_not_producer_drift(tmp_path: Path) -> None:
    metric, record = _metric(tmp_path)
    facts = {
        "execution_lineage": {
            "variables": {"body": metric, "producer_stage": STAGE, "original_retained": record["retained"]},
            "generated": [],
            "source_inputs": [],
            "hydration_bridge": False,
            "inline_figures": [],
            "transmission": None,
        },
        "selected_occurrences": [],
        "generated_figure_roles": [],
    }
    current = copy.deepcopy(facts)
    current["execution_lineage"]["variables"]["original_retained"]["path"] = PROJECT + "/output/other-run"
    assert _comparable_lineage(facts) == _comparable_lineage(current)
    current["execution_lineage"]["variables"]["producer_stage"] = HYDRATION_STAGE
    assert _comparable_lineage(facts) != _comparable_lineage(current)


def _print_observer(
    root: Path,
    scope: str,
    source: dict[str, Any],
    page_count: int,
    path: str,
) -> dict[str, Any]:
    reference = {"scope": scope, "source": {"source_sha256": "a" * 64, **source}}
    packet = json.dumps(reference).encode()
    relative = f"projects/{scope}/output/reference.json"
    _write(root, relative, packet)
    digest = hashlib.sha256((root / path).read_bytes()).hexdigest()
    return {
        "print_reference": {"path": relative, "sha256": hashlib.sha256(packet).hexdigest()},
        "input": {"path": path, "sha256": digest},
        "observation": {"projection": {"source_sha256": "a" * 64, "artifact_sha256": digest, "pages": page_count}},
    }


def test_storybook_selected_page_must_match_reconstructed_pixels(tmp_path: Path) -> None:
    scope = "templates/template_storybook"
    directory = f"projects/{scope}/output/figures/storybook_pages"
    pages = []
    for index, color in enumerate(("red", "blue")):
        name = f"page{index}.png"
        image = io.BytesIO()
        Image.new("RGB", (2, 2), color).save(image, "PNG")
        original = f"projects/{scope}/output/reference/{name}"
        _write(tmp_path, original, image.getvalue())
        _write(tmp_path, f"{directory}/{name}", image.getvalue())
        pages.append({"path": original, "sha256": hashlib.sha256(image.getvalue()).hexdigest()})
    artifact = NativeArtifact("storybook:page:1", "png", f"{directory}/page1.png")
    source = {"pages": pages, "filenames": ["page0.png", "page1.png"]}
    observer = _print_observer(tmp_path, scope, source, 2, artifact.path)
    assets = projected_assets(scope, artifact, observer, SnapshotReader(tmp_path))
    assert assets == [{"identity": "1", "asset": {"path": artifact.path, "sha256": pages[1]["sha256"]}}]
    _write(tmp_path, artifact.path, (tmp_path / pages[0]["path"]).read_bytes())
    observer = _print_observer(tmp_path, scope, source, 2, artifact.path)
    with pytest.raises(ValueError, match="differs from independently rendered source"):
        projected_assets(scope, artifact, observer, SnapshotReader(tmp_path))


def test_newspaper_edition_uses_page_and_graphic_order(tmp_path: Path) -> None:
    scope = "templates/template_newspaper"
    project = f"projects/{scope}"
    path = "output/figures/example.png"
    _write(tmp_path, f"{project}/content/edition.yaml", b"pages: [first.yaml, second.yaml]")
    _write(tmp_path, f"{project}/content/pages/first.yaml", f"page: {{path: {path}}}".encode())
    _write(tmp_path, f"{project}/content/pages/second.yaml", f"ads: [{{graphic: {path}}}]".encode())
    _write(tmp_path, f"{project}/{path}", b"same generated data")
    artifact = NativeArtifact("newspaper:edition:pdf", "pdf", f"{project}/output/pdf/article.pdf")
    _write(tmp_path, artifact.path, b"held edition bytes")
    observer = _print_observer(tmp_path, scope, {}, 2, artifact.path)
    entries = projected_assets(scope, artifact, observer, SnapshotReader(tmp_path))
    assert entries is not None and [item["identity"] for item in entries] == ["0/0", "1/1"]
    assert entries[0]["asset"] == entries[1]["asset"]
    _write(tmp_path, f"{project}/content/pages/second.yaml", b"ads: [{graphic: ../foreign.png}]")
    with pytest.raises(ValueError, match="unsupported source resource"):
        projected_assets(scope, artifact, observer, SnapshotReader(tmp_path))
