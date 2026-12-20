"""Exercise finite figure roles on checked-in project programs and real authored chapters."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.prose.report import analyze_files
from infrastructure.rendering import _mermaid_v122
from infrastructure.reporting.native_execution_lineage import _prose_inputs, standalone_figure_origins
from infrastructure.reporting.native_figure_production import (
    _rule,
    _story_pages,
    figure_inputs,
    figure_programs,
    verified_contact_projection,
    verified_figure,
)
from infrastructure.reporting.native_mermaid_production_roles import _declared_diagrams
from infrastructure.reporting.native_oracle_selected_lineage import selected_asset_lineage_residuals
from infrastructure.reporting.native_selected_manuscript_transforms import binding
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

ROOT = Path(__file__).resolve().parents[3]
TEMPLATES = ROOT / "projects/templates"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_actual_deliverables_have_their_named_source_writer() -> None:
    """Inspect the declared programs as data. Code and Mermaid use their own adapters."""
    definitions: dict[Path, set[str]] = {}
    seen = set()
    for project in sorted(TEMPLATES.glob("template_*")):
        if project.name == "template_code_project":
            continue
        for image in sorted((project / "output/figures").rglob("*.png")):
            if image.stem.startswith(("inline_mermaid_", "transmission_")):
                continue
            if project.name == "template_pitch_deck" and image.name in _declared_diagrams(
                (project / "scripts/15_generate_diagrams.py").read_bytes()
            ):
                continue
            role = _rule("templates/" + project.name, image.relative_to(project).as_posix())
            assert role is not None, image
            assert (project / "scripts" / (role.script + ".py")).is_file(), image
            module = project / (role.module + ".py")
            if module not in definitions:
                definitions[module] = {
                    node.name for node in ast.walk(ast.parse(module.read_bytes())) if isinstance(node, ast.FunctionDef)
                }
            assert role.function in definitions[module], (image, role)
            seen.add(project.name)
    assert len(seen) == 23
    _check_storybook_dependencies()
    _check_active_dependencies()


def _check_active_dependencies() -> None:
    """Reject a tracked chart input unless its current producer preceded the actual reader."""
    scope = "templates/template_active_inference"
    base = f"projects/{scope}/src/"
    coverage = "data/sheaf_coverage_matrix"
    expected = {
        "sheaf_layers_overview": [coverage],
        "sheaf_coverage_heatmap": [coverage],
        "track_lane_promotion_map": ["data/track_lane_matrix"],
        "artifact_contract_map": ["data/artifact_contract_index"],
        "theorem_traceability_graph": ["data/theorem_traceability_matrix", "data/proof_dependency_graph"],
        "causal_ablation_heatmap": ["reports/ablation_sensitivity_report"],
        "scholarship_source_map": ["data/scholarship_source_matrix"],
        "security_posture_map": ["reports/security_posture_audit"],
    }
    producer = {"source": base + "visualizations/figure_io.py", "function": "save_figure_png"}
    reader = SnapshotReader(ROOT)
    for stem, deps in expected.items():
        path = f"output/figures/{stem}.png"
        reads = []
        writes = []
        for i, name in enumerate(["figures.yaml", *deps]):
            filename = f"output/{name}.json" if i else name
            body = reader.read(f"projects/{scope}/{filename}")
            identity = {
                "path": filename,
                "sha256": body.sha256,
                "bytes": len(body.content),
                "native_identity": list(body.identity),
                "retained_path": "held/" + body.sha256,
            }
            writer = {"source": base + "template_active_inference/json_io.py", "function": "write_json"}
            consumer = {"source": base + "visualizations/figure_helpers.py", "function": "load_json_artifact"}
            if name == coverage:
                writer = {"source": base + "manuscript/sheaf/coverage.py", "function": "write_coverage_json"}
                consumer = {"source": writer["source"], "function": "load_coverage_json"}
            if i:
                writes.append({**identity, "producer": writer, "ordinal": i, "prior_registered_read_count": 0})
            origin = f"actual-completed-Source-write:{i}" if i else "original-incoming-body"
            reads.append({**identity, "ordinal": i + 1, "consumer": consumer, "origin": origin})
        graph = {"records": reads, "completed_writes": {"records": writes}}
        stage = {"stage_key": "analysis:scripts/generate_figures.py", "script": {}, "registered_returned_reads": graph}
        event = {"producer": producer, "prior_registered_read_count": len(reads), "ordinal": len(writes) + 1}
        actual = figure_inputs(scope, path, stage, event, {})
        assert actual and [x["path"] for x in actual["inputs"]] == [r["path"] for r in reads]
        assert not figure_inputs(scope, path, stage, {**event, "prior_registered_read_count": len(reads) - 1}, {})
        for i in range(len(writes)):
            for field, value in (
                ("sha256", "0" * 64),
                ("native_identity", []),
                ("origin", "original-incoming-body"),
                ("consumer", producer),
            ):
                changed = copy.deepcopy(stage)
                changed["registered_returned_reads"]["records"][i + 1][field] = value
                assert not figure_inputs(scope, path, changed, event, {})
            for field, value in (("producer", producer), ("prior_registered_read_count", len(reads))):
                changed = copy.deepcopy(stage)
                changed["registered_returned_reads"]["completed_writes"]["records"][i][field] = value
                assert not figure_inputs(scope, path, changed, event, {})
        writes.clear()
        assert not figure_inputs(scope, path, stage, event, {})


def _check_storybook_dependencies() -> None:
    """Check ordered input joins independently of the complete print pixel tests."""
    scope = "templates/template_storybook"
    project = ROOT / "projects" / scope
    name = "output/figures/storybook_contact_sheet.png"
    config = "content/story.yaml"
    pages = _story_pages((project / config).read_bytes())
    assert pages == sorted(
        p.relative_to(project).as_posix() for p in (project / "output/figures/storybook_pages").glob("*.png")
    )

    def frame(filename: str, function: str) -> dict[str, Any]:
        module = project / "src/storybook" / (filename + ".py")
        return {"source": module.relative_to(ROOT).as_posix(), "source_sha256": _sha(module), "function": function}

    def body(path: str) -> dict[str, Any]:
        image = SnapshotReader(ROOT).read(f"projects/{scope}/{path}")
        return {
            "path": path,
            "sha256": image.sha256,
            "bytes": len(image.content),
            "native_identity": list(image.identity),
            "retained_path": "held/" + image.sha256,
        }

    builder = frame("rendering", "build_contact_sheet")
    illustrator = frame("illustration", "render_page_image")
    reads = [
        {**body(config), "ordinal": 1, "consumer": frame("story", "load_storybook"), "origin": "original-incoming-body"}
    ]
    writes = []
    selected = []
    for index, page in enumerate(pages):
        image = body(page)
        writes.append({**image, "producer": illustrator, "ordinal": index + 1, "prior_registered_read_count": 1})
        reads.append(
            {**image, "consumer": builder, "ordinal": index + 2, "origin": f"actual-completed-Source-write:{index + 1}"}
        )
        selected.append((str(index), {"path": f"projects/{scope}/{page}", "sha256": image["sha256"]}))
    stage = {
        "stage_key": "analysis:scripts/90_build_storybook_pdf.py",
        "script": {},
        "registered_returned_reads": {"records": reads, "completed_writes": {"records": writes}},
    }
    event = {"producer": builder, "prior_registered_read_count": len(reads), "ordinal": len(writes) + 1}
    inputs = figure_inputs(scope, name, stage, event, {})
    assert inputs and [row["path"] for row in inputs["contact_pages"]] == pages
    contact = {"path": f"projects/{scope}/{name}", "sha256": _sha(project / name)}
    selected.append(("contact", contact))
    observed = [{"body": contact, "completed_write": {"figure_inputs": inputs}}]
    assert verified_contact_projection(observed, selected)
    assert not verified_contact_projection(observed, selected[:-1])
    assert not verified_contact_projection(observed, [selected[1], selected[0], *selected[2:]])
    assert not figure_inputs(scope, name, stage, {**event, "prior_registered_read_count": len(reads) - 1}, {})
    for key in ("native_identity", "path", "sha256", "retained_path", "origin", "bytes", "consumer"):
        wrong = copy.deepcopy(stage)
        wrong["registered_returned_reads"]["records"][1][key] = reads[0][key]
        assert not figure_inputs(scope, name, wrong, event, {})
    reads[1], reads[2] = reads[2], reads[1]
    assert not figure_inputs(scope, name, stage, event, {})
    reads[1], reads[2] = reads[2], reads[1]
    writes[0]["producer"] = builder
    assert not figure_inputs(scope, name, stage, event, {})
    writes[0]["producer"] = illustrator
    reads[0]["consumer"] = builder
    assert not figure_inputs(scope, name, stage, event, {})


def _origin(key: str, stem: str) -> tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]:
    scope = "templates/template_" + key
    path = "output/figures/" + stem + ".png"
    role = _rule(scope, path)
    assert role is not None
    project = ROOT / "projects" / scope
    module = project / (role.module + ".py")
    leaf = project / f"scripts/{role.script}.py"
    line = next(
        node.lineno
        for fn in ast.walk(ast.parse(module.read_bytes()))
        if isinstance(fn, ast.FunctionDef) and fn.name == role.function
        for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "savefig"
    )
    producer = {
        "source": module.relative_to(ROOT).as_posix(),
        "source_sha256": _sha(module),
        "function": role.function,
        "line": line,
    }
    stage = {
        "stage_key": f"analysis:scripts/{role.script}.py",
        "script": {"path": leaf.relative_to(ROOT).as_posix(), "sha256": _sha(leaf), "bytes": leaf.stat().st_size},
        "registered_returned_reads": {"records": []},
    }
    writer = {"producer": producer, "prior_registered_read_count": 0, "ordinal": 1}
    image = project / path
    digest = _sha(image)
    origin = {
        "producer_stage": stage["stage_key"],
        "body": {"path": image.relative_to(ROOT).as_posix(), "sha256": digest, "bytes": image.stat().st_size},
        "original_retained": {
            "path": "projects/" + scope + "/output/.pipeline/analysis-data/run/blobs/" + digest,
            "sha256": digest,
            "bytes": image.stat().st_size,
        },
        "completed_write": {
            "ordinal": 1,
            "producer": producer,
            "prior_read_count": 0,
            "read_semantics": canonical_digest([]),
        },
    }
    return path, stage, writer, origin


def test_in_memory_generator_needs_actual_program_parameters_and_matched_writer() -> None:
    scope = "templates/template_methods_paper"
    path, stage, writer, origin = _origin("methods_paper", "step_counts")
    evidence = figure_inputs(scope, path, stage, writer, {})
    assert evidence and evidence["inputs"] == []
    event = origin["completed_write"]
    event["figure_inputs"] = evidence
    name = origin["body"]["path"]
    leaf = stage["script"]
    records = ((leaf["path"], "file", leaf["sha256"]), (name, "deliverable", ""))
    programs = figure_programs(
        scope,
        [origin],
        source_identity=canonical_digest(records),
        records=records,
        read=lambda p: (ROOT / p).read_bytes(),
    )
    assert verified_figure(origin, scope, programs)
    assert not verified_figure(origin, scope, {})
    role = {key: value for key, value in origin.items() if key != "completed_write"}
    facts = {
        "scope": scope,
        "generated_figure_roles": [role],
        "execution_lineage": {
            "source_binding": ["commit", canonical_digest(records)],
            "transmission": None,
            "inline_figures": [],
            "observed_figures": [origin],
            "generated": [role],
            "figure_programs": programs,
        },
    }
    asset = {k: origin["body"][k] for k in ("path", "sha256")}
    observer = {"office_complete_source": {"reference": {"figures": [{"source": asset}], "cover": None}}}
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer)
    assert not selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    changed = copy.deepcopy(origin)
    changed["body"]["sha256"] = "b" * 64
    assert not verified_figure(changed, scope, programs)
    changed_program = copy.deepcopy(programs)
    changed_program[name]["project_program"] = "b" * 64
    assert not verified_figure(origin, scope, changed_program)
    event["producer"]["line"] = 1
    assert not figure_programs(
        scope,
        [origin],
        source_identity=canonical_digest(records),
        records=records,
        read=lambda p: (ROOT / p).read_bytes(),
    )
    assert selected_asset_lineage_residuals(facts, "manuscript:docx", observer, native_qualified=True)
    stage["stage_key"] = "analysis:scripts/other.py"
    assert figure_inputs(scope, path, stage, writer, {}) is None


@pytest.mark.parametrize(
    "stem",
    ["hypothesis_dashboard", "evidence_timeline", "assertion_summary", "assertion_breakdown"],
)
def test_offline_literature_requires_exact_committed_scores_and_observed_consumer(stem: str) -> None:
    from infrastructure.core.pipeline.artifacts._inventory import collect_stable_output_inventory

    scope = "templates/template_literature_meta_analysis"
    project = ROOT / "projects" / scope
    path, stage, writer, origin = _origin("literature_meta_analysis", stem)
    rule = _rule(scope, path)
    assert rule
    data = project / rule.reads[0]
    runner = project / "src/visualization/figure_runner.py"
    config = project / "manuscript/config.yaml"
    row = {
        "path": rule.reads[0],
        "sha256": _sha(data),
        "bytes": data.stat().st_size,
        "consumer": {
            "source": runner.relative_to(ROOT).as_posix(),
            "source_sha256": _sha(runner),
            "function": "_load_json",
        },
        "origin": "original-incoming-body",
        "ordinal": 1,
    }
    assert figure_inputs(scope, path, stage, writer, {}) is None
    stage["registered_returned_reads"]["records"] = [row]
    writer["prior_registered_read_count"] = 1
    assert not figure_inputs(scope, path, stage, writer, {row["path"]: ("other", row, {})})
    evidence = figure_inputs(scope, path, stage, writer, {})
    assert evidence
    origin["completed_write"].update(figure_inputs=evidence, prior_read_count=1)
    module, script = ROOT / writer["producer"]["source"], ROOT / stage["script"]["path"]
    records = tuple(
        [(p.relative_to(ROOT).as_posix(), "file", _sha(p)) for p in (runner, config, module, script)]
        + [
            (p.relative_to(ROOT).as_posix(), "deliverable", "")
            for p in collect_stable_output_inventory(project / "output").files
        ]
    )

    def verify() -> bool:
        programs = figure_programs(
            scope,
            [origin],
            source_identity=canonical_digest(records),
            records=records,
            read=lambda p: (ROOT / p).read_bytes(),
        )
        return verified_figure(origin, scope, programs)

    assert verify()
    evidence["inputs"][0]["sha256"] = hashlib.sha256(data.read_bytes() + b" ").hexdigest()
    assert not verify()
    row["consumer"]["function"] = "unrelated"
    assert not figure_inputs(scope, path, stage, writer, {})


def test_prose_figure_needs_actual_prior_report_writer_and_physical_identity() -> None:
    scope = "templates/template_prose_project"
    path, stage, writer, _ = _origin("prose_project", "citation_density")
    name = "output/manuscript_report.json"
    original = {
        "path": name,
        "sha256": "b" * 64,
        "bytes": 101,
        "native_identity": [1, 2, 3, 4, 5],
        "retained_path": "retained/report",
    }
    prior = {name: ("analysis:scripts/run_prose_pipeline.py", original, {})}
    read = {**original, "ordinal": 1, "consumer": writer["producer"], "origin": "original-incoming-body"}
    stage["registered_returned_reads"]["records"] = [read]
    assert not figure_inputs(scope, path, stage, writer, prior)
    writer["prior_registered_read_count"] = 1
    assert not figure_inputs(scope, path, stage, writer, {})
    assert not figure_inputs(scope, path, stage, writer, {name: ("analysis:scripts/other.py", original, {})})
    assert figure_inputs(scope, path, stage, writer, prior)
    for key in ("path", "sha256", "native_identity", "retained_path", "origin"):
        stage["registered_returned_reads"]["records"] = [{**read, key: "different"}]
        assert not figure_inputs(scope, path, stage, writer, prior)


@pytest.mark.parametrize(
    "stem,dependency",
    [
        ("si_belief_entropy_curve", "si_tmaze_trace.json"),
        ("si_tmaze_actions", "si_tmaze_summary.json"),
        ("ising_mi_curve", "parameter_sweep.csv"),
    ],
)
def test_active_requires_both_style_and_its_own_earlier_numerical_input(stem: str, dependency: str) -> None:
    scope = "templates/template_active_inference"
    path = "output/figures/" + stem + ".png"
    stage_key = "analysis:scripts/generate_figures.py"
    data = "output/data/" + dependency
    script = "run_analytical_sweep" if stem == "ising_mi_curve" else "simulate_si_tmaze"
    frame = {"source": "projects/" + scope + "/src/visualizations/figure_io.py", "function": "save_figure_png"}
    event = {"producer": frame, "prior_registered_read_count": 2, "ordinal": 1}
    reads = [
        {
            "origin": "original-incoming-body",
            "ordinal": i,
            "consumer": frame,
            "path": filename,
            "sha256": "2" * 64,
            "bytes": 12,
            "retained_path": filename,
            "native_identity": [1, 2, 3, 4, 5],
        }
        for i, filename in enumerate(("figures.yaml", data), 1)
    ]
    stage = {"stage_key": stage_key, "script": {}, "registered_returned_reads": {"records": reads}}
    prior = {data: (f"analysis:scripts/{script}.py", reads[-1], {})}
    assert figure_inputs(scope, path, stage, event, prior)
    assert not figure_inputs(scope, path, stage, event, {})
    for i in range(2):
        assert not figure_inputs(scope, path, stage, {**event, "prior_registered_read_count": i}, prior)
    reads[0]["path"] = "manuscript/config.yaml"
    assert not figure_inputs(scope, path, stage, event, prior)


def test_measured_chapters_recompute_the_actual_prose_report() -> None:
    project = TEMPLATES / "template_prose_project"
    reader = SnapshotReader(ROOT)
    key = "analysis:scripts/run_prose_pipeline.py"
    leaf = binding(reader.read((project / "scripts/run_prose_pipeline.py").relative_to(ROOT).as_posix()))
    cfg = binding(reader.read((project / "src/template_prose_project/pipeline/config.py").relative_to(ROOT).as_posix()))
    records = []
    chapters = {}
    for file in [project / "manuscript/config.yaml", *sorted((project / "manuscript").glob("[0-9]*.md"))]:
        item = reader.read(file.relative_to(ROOT).as_posix())
        if file.suffix == ".md":
            chapters[file.name] = item.content.decode()
            source, function = leaf, "main"
        else:
            source, function = cfg, "load_project_config"
        records.append(
            {
                "path": file.relative_to(project).as_posix(),
                "sha256": item.sha256,
                "bytes": len(item.content),
                "native_identity": list(item.identity),
                "retained_path": "held/" + item.sha256,
                "origin": "original-incoming-body",
                "consumer": {"source": source["path"], "source_sha256": source["sha256"], "function": function},
            }
        )
    report = analyze_files(chapters).to_dict()
    stage = {
        "script": leaf,
        "incoming": {"records": copy.deepcopy(records)},
        "registered_returned_reads": {"records": records},
    }
    writer = {
        "producer_stage": key,
        "completed_write": {
            "prior_read_count": len(records),
            "producer": {
                "source": "projects/templates/template_prose_project/src/template_prose_project/pipeline/__init__.py",
                "function": "run_prose_pipeline",
            },
        },
    }
    variables = {"producer_stage": key, "completed_write": {"prior_read_count": 1}}
    assert _prose_inputs(report, writer, variables, {key: stage}, reader)
    for defect in ("config", "late", "order", "sign", "body", "site"):
        bad, ops, worker, payload = copy.deepcopy((report, stage, writer, variables))
        reads = ops["registered_returned_reads"]["records"]
        if defect == "config":
            payload["completed_write"]["prior_read_count"] = 0
        elif defect == "late":
            worker["completed_write"]["prior_read_count"] -= 1
        elif defect == "order":
            bad["files"].reverse()
        elif defect == "sign":
            bad["files"][0]["metrics"]["word_count"] += 1
        elif defect == "body":
            reads[1]["sha256"] = "0" * 64
        else:
            reads[1]["consumer"]["function"] = "validate"
        with pytest.raises(ValueError, match="Prose"):
            _prose_inputs(bad, worker, payload, {key: ops}, reader)


def test_pitch_standalone_commands_and_exact_projection_page(tmp_path: Path) -> None:
    scope = "templates/template_pitch_deck"
    project = "projects/" + scope + "/"
    script = project + "scripts/15_generate_diagrams.py"
    source = (ROOT / script).read_bytes()
    reader = SnapshotReader(tmp_path)

    def hold(name: str, data: bytes) -> dict[str, str]:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}

    hold(script, source)
    key = "analysis:scripts/15_generate_diagrams.py"
    records = []
    stage = {
        "stage_key": key,
        "script": binding(reader.read(script)),
        "native_stage_original": {"worker_pid": 7},
        "outgoing": {"records": records},
    }
    analysis = {"scope": scope, "source_binding": ["commit", "identity"], "ordered_stages": [stage]}
    commands = []
    for name, raw in _declared_diagrams(source).items():
        path = "output/figures/" + name
        png = (ROOT / project / path).read_bytes()
        asset = hold(project + path, png)
        records.append({**asset, "path": path, "bytes": len(png)})
        args = ["node", name + ".mjs", name + ".json", _mermaid_v122.PRODUCTION_PNG + "=standalone"]
        tool = {
            "run_id": "original",
            "owner_pid": 7,
            "command": args,
            "original_exit_code": 0,
            "exit_code": 0,
            "timed_out": False,
            "custody_refused": False,
        }
        commands.append(
            {
                **tool,
                "role": "standalone",
                "consumer": "standalone",
                "scope": scope,
                "source_binding": analysis["source_binding"],
                "selected_command": args,
                "output_label": str(tmp_path / project / path),
                "raw_source": hold(project + "output/" + name + ".mmd", raw),
                "normalized_source": hold(project + "output/" + name + ".input", raw + b"\n"),
                "output": asset,
                "native_output": {"png_sha256": asset["sha256"], "consumer": "standalone"},
                "tool_artifacts": [hold(project + "output/" + name + ".json", json.dumps(tool).encode())],
            }
        )
    items = standalone_figure_origins(analysis, commands, reader)
    assert len(items) == len(commands) == 3
    for change in ("order", "missing", "raw", "stage", "caller", "tool", "png", "consumer"):
        wrong, sequence = copy.deepcopy((analysis, commands))
        if change == "order":
            sequence.reverse()
        elif change == "missing":
            sequence.pop()
        elif change == "raw":
            sequence[0]["raw_source"] = sequence[1]["raw_source"]
        elif change == "stage":
            wrong["ordered_stages"][0]["stage_key"] = "analysis:scripts/16_generate_charts.py"
        elif change == "caller":
            sequence[0]["owner_pid"] = 8
        elif change == "tool":
            sequence[0]["tool_artifacts"] = sequence[1]["tool_artifacts"]
        elif change == "png":
            sequence[0]["native_output"]["png_sha256"] = "1" * 64
        else:
            sequence[0]["consumer"] = "pdf"
        with pytest.raises(ValueError, match="Pitch"):
            standalone_figure_origins(wrong, sequence, reader)
    artifact = "pitch:short:pdf"
    asset = commands[0]["output"]
    projection = {
        "schema_version": "template-native-projection-source-v1",
        "pages": [{"figure": True, "figure_projection": asset}],
    }
    observer = {"projection_contract": {**projection, "digest": canonical_digest(projection)}}
    entry = {"identity": "0", "asset": asset}
    facts = {
        "scope": scope,
        "generated_figure_roles": items,
        "code_native_locations": {"artifacts": [{"artifact_id": artifact, "projection_assets": [entry]}]},
        "execution_lineage": {"standalone_figures": items, "transmission": None, "inline_figures": []},
    }
    assert not selected_asset_lineage_residuals(facts, artifact, observer, native_qualified=True)
    entry["identity"] = "1"
    with pytest.raises(ValueError, match="projected page"):
        selected_asset_lineage_residuals(facts, artifact, observer, native_qualified=True)
