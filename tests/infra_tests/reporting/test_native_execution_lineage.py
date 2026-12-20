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
from infrastructure.reporting.native_analysis_boundary_replay import _completed_output_paths
from infrastructure.reporting.native_code_native_locations import _held, _selected
from infrastructure.reporting.native_execution_lineage import (
    HYDRATION_STAGE,
    _entropy_check,
    _prose_check,
    _template_check,
    _origin,
    completed_origins,
    require_completed_selection,
    web_figure_origins,
)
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


def _metric(tmp_path: Path, name: str = "output/data/metrics.json") -> tuple[dict[str, Any], dict[str, Any]]:
    content = b'{"run":{"count":42}}\n'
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
    _register(stages[0], metric, [])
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
    image, row = _metric(tmp_path, "output/figures/chart.png")
    name = image["path"]
    stage = _stage(STAGE, [], [row])
    _register(stage, row, [])
    latest, _ = completed_origins([stage], SCOPE)
    held = _origin(image, Path(PROJECT), latest, SnapshotReader(tmp_path))
    role = {"producer_stage": STAGE, "body": image}
    asset = {"path": name, "sha256": image["sha256"]}
    observer = {"office_complete_source": {"reference": {"figures": [{"source": asset}], "cover": None}}}
    facts = {
        "scope": SCOPE,
        "generated_figure_roles": [role],
        "execution_lineage": {
            "generated": [{**role, "original_retained": row["retained"]}],
            "transmission": None,
            "inline_figures": [],
        },
    }
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer)
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    facts["execution_lineage"]["observed_figures"] = [
        {
            **role,
            "completed_write": {
                "ordinal": 1,
                "producer": {"source": PROJECT + "/src/plot.py", "function": "draw", "line": 4},
            },
        }
    ]
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    facts["execution_lineage"]["observed_figures"] = [held]
    # Even a completed write from the metrics stage is not the chart generator.
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    held["completed_write"]["prior_read_count"] = 1
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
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


@pytest.mark.parametrize("key", ["missing", "run_count"])
@pytest.mark.parametrize("braced", [True, False])
def test_template_absent_dollar_metric_is_never_resolved(key: str, braced: bool) -> None:
    token = "$" + ("{" + key + "}" if braced else key)
    with pytest.raises(ValueError, match="unresolved"):
        reconstruct_project_authored_hydration(SCOPE, token.encode(), {"run": {"other": 7}})


def test_escaped_dollar_preserves_literal_even_when_followed_by_a_metric_name() -> None:
    result = reconstruct_project_authored_hydration(SCOPE, b"$$missing $${unknown} $run_count", {"run": {"count": -7}})
    assert result is not None and result[0] == b"$missing ${unknown} -7"


def _web_mermaid_scope(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, _normalise_mermaid_source, _source_hash

    def save(path: str, data: bytes) -> dict[str, str]:
        label = f"{PROJECT}/output/{path}"
        _write(root, label, data)
        return {"path": label, "sha256": hashlib.sha256(data).hexdigest()}

    content = "Introduction.\n\n" + "\n\n".join(
        f"```mermaid\nflowchart TD\n  A --> {letter}\n```" for letter in ("B", "C")
    )
    canonical = save("web/canonical.md", content.encode())
    hydration = {"scope": SCOPE, "source_binding": ["sha", "identity"]}
    rows = []
    commands = []
    for ordinal, match in enumerate(_MERMAID_BLOCK_RE.finditer(content), 1):
        raw = match.group("source")
        normalized = _normalise_mermaid_source(raw.strip())
        name = f"inline_mermaid_{ordinal:04d}_{_source_hash(normalized)}.png"
        path = f"figures/mermaid_inline/web/{name}"
        png = b"\x89PNG\r\n\x1a\n" + bytes([ordinal])
        rows.append(
            {
                "ordinal": ordinal,
                "range": list(match.span()),
                "source_sha256": hashlib.sha256(match.group().encode()).hexdigest(),
                "raw_dsl_sha256": hashlib.sha256(raw.removesuffix("\n").encode()).hexdigest(),
                "normalized_dsl_sha256": hashlib.sha256(normalized.encode()).hexdigest(),
                "raster_uri": "../" + path,
                "png": save(path, png),
            }
        )
        tool = {
            "run_id": "actual",
            "command": ["mmdc", name],
            "original_exit_code": 0,
            "exit_code": 0,
            "timed_out": False,
            "custody_refused": False,
        }
        commands.append(
            {
                **hydration,
                "role": "inline",
                "consumer": "web",
                "command": tool["command"],
                "run_id": "actual",
                "output_before": None,
                "output_label": str(root / PROJECT / "output" / path),
                "tool_artifacts": [save("web/" + name + ".json", json.dumps(tool).encode())],
                "raw_source": save("web/" + name + ".raw", raw.encode()),
                "normalized_source": save("web/" + name + ".normalized", (normalized + "\n").encode()),
                "output": save("web/" + name, png),
            }
        )
    return (
        hydration,
        commands,
        [
            {
                "writer": "html",
                "stage_key": "render:html",
                "web_projection": {"canonical": canonical, "occurrences": rows},
            }
        ],
    )


def test_web_mermaid_has_a_separate_ordered_stage_roster(tmp_path: Path) -> None:
    hydration, commands, stages = _web_mermaid_scope(tmp_path)
    results = web_figure_origins(hydration, [{"consumer": "pdf"}, *commands], stages, SnapshotReader(tmp_path))
    assert [item["web_occurrence"]["ordinal"] for item in results] == [1, 2]
    assert {item["producer_stage"] for item in results} == {"render:html"}


@pytest.mark.parametrize(
    "defect", ["writer", "ordinal", "path", "commands", "raw_source", "normalized_source", "output", "consumer"]
)
def test_web_mermaid_refuses_ordinal_or_writer_swaps(tmp_path: Path, defect: str) -> None:
    hydration, commands, stages = _web_mermaid_scope(tmp_path)
    rows = stages[0]["web_projection"]["occurrences"]
    if defect == "writer":
        stages[0]["writer"] = "latex"
    elif defect == "ordinal":
        rows[0]["ordinal"] = 2
    elif defect == "path":
        rows[0]["png"], rows[1]["png"] = rows[1]["png"], rows[0]["png"]
    elif defect == "commands":
        commands.reverse()
    elif defect == "consumer":
        commands[0]["consumer"] = "portable"
    else:
        commands[0][defect], commands[1][defect] = commands[1][defect], commands[0][defect]
    with pytest.raises(ValueError, match="Web Mermaid"):
        web_figure_origins(hydration, commands, stages, SnapshotReader(tmp_path))


def _register(stage: dict[str, Any], row: dict[str, Any], reads: list[dict[str, Any]]) -> None:
    frame = {"source": stage["script"]["path"], "source_sha256": "a" * 64, "function": "main", "line": 42}
    raw = [
        {
            **{k: item[k] for k in ("path", "sha256", "bytes", "native_identity", "retained_path")},
            "consumer": frame,
            "ordinal": index,
            "origin": "original-incoming-body",
        }
        for index, item in enumerate(reads, 1)
    ]
    write = {
        **{k: row[k] for k in ("path", "sha256", "bytes", "native_identity", "retained_path")},
        "producer": frame,
        "producer_source": {"path": frame["source"], "sha256": frame["source_sha256"]},
        "ordinal": 1,
        "prior_registered_read_count": len(raw),
        "prior_registered_read_prefix_digest": canonical_digest(raw),
        "retained": {k: row["retained"][k] for k in ("path", "sha256")},
    }
    stage["registered_returned_reads"] = {"records": raw, "completed_writes": {"records": [write]}}


def test_touch_and_unregistered_identical_rewrite_cannot_establish_production(tmp_path: Path) -> None:
    actual, row = _metric(tmp_path)
    for offset in (1, 3):
        before = copy.deepcopy(row)
        before["native_identity"][offset] += 1
        stage = _stage(STAGE, [before], [row])
        origins, _ = completed_origins([stage], SCOPE)
        assert origins == {}
        with pytest.raises(ValueError, match="no successful same-run producer"):
            _origin(actual, Path(PROJECT), origins, SnapshotReader(tmp_path))
        _register(stage, row, [])
        origins, _ = completed_origins([stage], SCOPE)
        witnessed = _origin(actual, Path(PROJECT), origins, SnapshotReader(tmp_path))
        assert witnessed["completed_write"]["producer"]["function"] == "main"


def test_later_touch_cannot_inherit_an_earlier_registered_write(tmp_path: Path) -> None:
    _, row = _metric(tmp_path)
    writer = _stage(STAGE, [], [row])
    _register(writer, row, [])
    touched = copy.deepcopy(row)
    touched["native_identity"][3] += 1
    assert completed_origins([writer, _stage(HYDRATION_STAGE, [row], [touched])], SCOPE) == ({}, True)


@pytest.mark.parametrize("edge", ["retained", "digest", "identity", "prefix", "producer"])
def test_completed_event_must_match_the_actual_output_and_prior_input(tmp_path: Path, edge: str) -> None:
    _, row = _metric(tmp_path)
    config = {**row, "path": "manuscript/config.yaml"}
    stage = _stage(STAGE, [config], [config, row])
    _register(stage, row, [config])
    assert completed_origins([stage], SCOPE)[0]["output/data/metrics.json"][2]["prior_read_count"] == 1
    write = stage["registered_returned_reads"]["completed_writes"]["records"][0]
    if edge == "retained":
        write["retained"]["path"] += ".other"
    elif edge == "digest":
        write["sha256"] = "0" * 64
    elif edge == "identity":
        write["native_identity"] = [1, 2, 3, 4, 5]
    elif edge == "producer":
        write["producer_source"]["path"] += ".other"
    else:
        write["prior_registered_read_prefix_digest"] = canonical_digest([])
    with pytest.raises(ValueError):
        completed_origins([stage], SCOPE)


@pytest.mark.parametrize("payload", ["stats", "values"])
def test_active_zero_entropy_drop_retains_the_sign_of_both_payloads(payload: str) -> None:
    trace = {"steps": [{"belief_entropy": 0.25}, {"belief_entropy": 0.25}]}
    stats = {"entropy_" + key: 0.25 for key in ("initial", "terminal", "min", "max")}
    stats["entropy_drop"] = 0.0
    values = {"si_" + key: value for key, value in stats.items()}
    values["si_entropy_drop_formatted"] = "0.0000"
    _entropy_check(trace, stats, values)
    if payload == "stats":
        stats["entropy_drop"] = -0.0
    else:
        values["si_entropy_drop"] = -0.0
    with pytest.raises(ValueError, match="entropy sign"):
        _entropy_check(trace, stats, values)


def test_consistently_reversed_entropy_sign_fails_even_with_matching_formatted_values() -> None:
    trace = {"steps": [{"belief_entropy": 0.25}, {"belief_entropy": 0.75}]}
    stats = {
        "entropy_initial": 0.25,
        "entropy_terminal": 0.75,
        "entropy_drop": -0.5,
        "entropy_min": 0.25,
        "entropy_max": 0.75,
    }
    values = {"si_" + key: value for key, value in stats.items()}
    values["si_entropy_drop_formatted"] = "-0.5000"
    _entropy_check(trace, stats, values)
    stats["entropy_drop"] = values["si_entropy_drop"] = 0.5
    values["si_entropy_drop_formatted"] = "0.5000"
    with pytest.raises(ValueError, match="entropy sign"):
        _entropy_check(trace, stats, values)


def test_template_aggregate_cannot_count_a_negative_component_even_if_totals_match() -> None:
    metrics = {
        "project_sample_test_count": "12",
        "project_count": 1,
        "module_sample_python_file_count": 3,
        "module_count": 1,
        "all_projects_test_count": 12,
        "infra_test_count": 2,
        "total_test_count": 14,
        "infra_test_count_approx": "2",
        "total_test_count_approx": "14",
    }
    _template_check(metrics)
    metrics.update(module_sample_python_file_count=-3)
    with pytest.raises(ValueError, match="nonnegative"):
        _template_check(metrics)


def test_prose_signed_readability_must_match_original_report() -> None:
    report = {
        "files": [{"metrics": {"word_count": 10}}],
        "total_words": 10,
        "total_sentences": 1,
        "total_paragraphs": 1,
        "citation_keys": ["key"],
        "avg_flesch_kincaid_grade": 7.0,
        "avg_flesch_reading_ease": -2.0,
        "avg_gunning_fog": 3.0,
    }
    values = {
        "config_title": "Title",
        "files_analysed": 1,
        "total_words": 10,
        "total_sentences": 1,
        "total_paragraphs": 1,
        "citation_count": 1,
        "avg_grade_level": 7.0,
        "avg_reading_ease": -2.0,
        "avg_gunning_fog": 3.0,
        "longest_section_words": 10,
        "shortest_section_words": 10,
    }
    _prose_check(report, "Title", values)
    values["avg_reading_ease"] = 2.0
    with pytest.raises(ValueError, match="Prose metrics"):
        _prose_check(report, "Title", values)


def test_completed_write_observed_even_with_unchanged_boundary_identity(tmp_path: Path) -> None:
    actual, row = _metric(tmp_path)
    stage = _stage(STAGE, [row], [row])
    _register(stage, row, [])
    reads = stage["registered_returned_reads"]
    assert _completed_output_paths(reads, {row["path"]: row}) == {row["path"]}
    latest, _ = completed_origins([stage], SCOPE)
    held = _origin(actual, Path(PROJECT), latest, SnapshotReader(tmp_path))
    assert held["completed_write"]["prior_read_count"] == 0
    with pytest.raises(ValueError, match="last actual completed"):
        _completed_output_paths(reads, {})


@pytest.mark.parametrize("field", ["sha256", "native_identity", "retained_path", "bytes"])
def test_latest_verified_write_binds_actual_final_body(tmp_path: Path, field: str) -> None:
    _, row = _metric(tmp_path)
    stage = _stage(STAGE, [row], [row])
    _register(stage, row, [])
    reads = stage["registered_returned_reads"]
    events = reads["completed_writes"]["records"]
    events.append({**events[0], "ordinal": 2, field: None})
    with pytest.raises(ValueError, match="last actual completed"):
        _completed_output_paths(reads, {row["path"]: row})


@pytest.mark.parametrize("field", ["read_semantics", "producer", "ordinal", "prior_read_count"])
def test_variable_selector_rejects_reattributed_write_even_with_matching_bytes(tmp_path: Path, field: str) -> None:
    actual, row = _metric(tmp_path)
    other = {**row, "path": "output/data/auxiliary.json"}
    stage = _stage(STAGE, [other], [other, row])
    _register(stage, row, [other])
    latest, _ = completed_origins([stage], SCOPE)
    held = _origin(actual, Path(PROJECT), latest, SnapshotReader(tmp_path))
    analysis = {"scope": SCOPE, "ordered_stages": [stage], "produced_current_bodies": []}
    execution = {"variables": held, "observed_figures": [], "hydration_bridge": False, "transmission": None}
    require_completed_selection(analysis, execution, actual)
    held["completed_write"][field] = "altered"
    with pytest.raises(ValueError, match="registered write"):
        require_completed_selection(analysis, execution, actual)
