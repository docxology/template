"""Per-project Source writers and scientific inputs for consumed PNGs.

Only a held, admitted public figure path is a candidate. A successful stage
supplies its actual script, writer frame, and the ordered read prefix. The
finite selectors below describe the additional dependency edge, including
the in-memory programs whose parameters live in Source. Native occurrence
and visual checks remain independent requirements.
"""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Any, NamedTuple

from infrastructure.core.pipeline.fingerprints import canonical_digest

_CONFIG = "manuscript/config.yaml"
_FIGURE = "output/figures/"
_STORY = "templates/template_storybook"
_STORY_SCRIPT = "90_build_storybook_pdf"
_STORY_CONFIG = "content/story.yaml"
_PAGES = _FIGURE + "storybook_pages/"
_CONTACT = _FIGURE + "storybook_contact_sheet.png"
_DATA = "output/data/"
_REPORT = "output/manuscript_report.json"
_SIA_RUN = "output/runs/run_1/run_summary.json"
_LITERATURE = {"advanced_literature_review", "literature_meta_analysis"}
_OFFLINE_LITERATURE = "templates/template_literature_meta_analysis"
_CITATION_GRAPH = _DATA + "citation_graph.gml"
_CITATION_METRICS = _DATA + "citation_network.json"
_CASE_STUDY = "manuscript/assets/data/sample_dataset.csv"
_KNOWLEDGE_INPUTS = frozenset(
    _DATA + name + ".json" for name in ("hypothesis_scores", "hypothesis_trends", "assertion_summary")
)
_LITERATURE_FIELDS = {
    "subfield_classification": ("field_overview", "field_summary subfield_distribution"),
    "temporal_analysis": ("temporal_plots", "growth_curve"),
    "subfield_timeline": ("temporal_plots", "subfield_timeline"),
    "citation_network": ("citation_plots", "citation_network degree_distribution"),
    "hypothesis_scores": ("hypothesis_charts", "hypothesis_dashboard"),
    "hypothesis_trends": ("hypothesis_charts", "evidence_timeline"),
    "assertion_summary": ("hypothesis_charts", "assertion_breakdown assertion_summary"),
    "descriptive_stats": ("descriptive_plots", "citation_distribution author_productivity top_venues"),
    "embedding_analysis": ("descriptive_plots", "similarity_heatmap"),
    "entities": ("descriptive_plots", "entity_bar_chart"),
}
_LITERATURE_PLOTS = {
    figure: (module, field) for field, (module, names) in _LITERATURE_FIELDS.items() for figure in names.split()
}
_LITERATURE_PLOTS.update(
    {
        "topic_term_bars": ("advanced/topics", "topics"),
        "word_cloud": ("advanced/word_cloud", "topics"),
        "cooccurrence_matrix": ("advanced/topics", "tfidf_data"),
        **{name: ("advanced/embeddings", "tfidf_data") for name in ("pca_embeddings", "term_heatmap", "dendrogram")},
    }
)
_ACTIVE_RENDER_INPUTS = {
    "sheaf_layers_overview": (_DATA + "sheaf_coverage_matrix.json",),
    "sheaf_coverage_heatmap": (_DATA + "sheaf_coverage_matrix.json",),
    "track_lane_promotion_map": (_DATA + "track_lane_matrix.json",),
    "artifact_contract_map": (_DATA + "artifact_contract_index.json",),
    "theorem_traceability_graph": (_DATA + "theorem_traceability_matrix.json", _DATA + "proof_dependency_graph.json"),
    "causal_ablation_heatmap": ("output/reports/ablation_sensitivity_report.json",),
    "scholarship_source_map": (_DATA + "scholarship_source_matrix.json",),
    "security_posture_map": ("output/reports/security_posture_audit.json",),
}
_GENERATORS = {
    **{name: "generate_figures" for inputs in _ACTIVE_RENDER_INPUTS.values() for name in inputs},
    "output/reports/invariants.json": "simulate_si_tmaze",
    _REPORT: "run_prose_pipeline",
    _DATA + "si_tmaze_trace.json": "simulate_si_tmaze",
    _DATA + "si_tmaze_summary.json": "simulate_si_tmaze",
    _DATA + "parameter_sweep.csv": "run_analytical_sweep",
    _DATA + "coverage_full.json": "02_measure_test_coverage",
    "output/search/results.json": "run_search_pipeline",
    _SIA_RUN: "run_sia_loop",
}
_ACTIVE_INPUTS = {
    **_ACTIVE_RENDER_INPUTS,
    "invariant_dashboard": ("output/reports/invariants.json",),
    "ising_mi_curve": (_DATA + "parameter_sweep.csv",),
    "si_belief_entropy_curve": (_DATA + "si_tmaze_trace.json",),
    "si_obs_action_trace": (_DATA + "si_tmaze_summary.json",),
    "si_tmaze_actions": (_DATA + "si_tmaze_summary.json",),
    "multi_track_architecture": ("tracks.yaml",),
    "semantic_gluing_graph": ("tracks.yaml", _CONFIG, "data/claim_ledger.yaml"),
}
_ACTIVE = "templates/template_active_inference"
_SHEAF_SOURCES = ("manuscript/sheaf/manifest.yaml", "manuscript/sheaf/tracks.yaml", "manuscript/sheaf/coverage.yaml")
_ACTIVE_SOURCES = {
    "multi_track_architecture": ("manuscript/sheaf/tracks.yaml",),
    "sheaf_layers_overview": _SHEAF_SOURCES,
    "sheaf_coverage_heatmap": _SHEAF_SOURCES,
    "scholarship_source_map": ("manuscript/references.bib",),
    "gnn_ontology_concordance": (
        "gnn/bernoulli_toy.gnn.md",
        "manuscript/sections/imrad/methods_analytical/ontology.yaml",
    ),
    "lean_boundary_status": tuple(
        f"lean/TemplateActiveInference/{name}.lean"
        for name in ("BernoulliToy", "EFEDecomposition", "PromotionProof", "SophisticatedInference")
    ),
}
_CHAPTERS = {
    "part_0_orientation": "logistic_growth",
    "part_0_core_methods": "linear_fit",
    "part_0_quantitative_foundations": "linear_fit",
    "part_I_first_principles": "logistic_growth",
    "part_I_building_blocks": "saturating_response",
    "part_I_structure_and_form": "saturating_response",
    "part_II_systems_overview": "logistic_growth",
    "part_II_dynamics_and_change": "exponential_decay",
    "part_II_regulation_and_control": "exponential_decay",
    "part_III_applied_models": "saturating_response",
    "part_III_frontiers": "saturating_response",
}


class _Rule(NamedTuple):
    script: str
    module: str
    function: str
    reads: tuple[str, ...] = ()


# Parameter-only plots are restricted to these specific program roles. The
# complete project Source inventory binds their in-memory inputs and defaults.
_SIMPLE = {
    "data_descriptor": _Rule(
        "generate_figures",
        "src/data_descriptor/figure_pipeline",
        "save",
        ("data/example_descriptor.json", "data/fixtures/measurements.csv", "data/fixtures/subjects.csv"),
    ),
    "eda_notebook": _Rule("eda_analysis", "scripts/eda_analysis", "run_eda", ("data/measurements.csv",)),
    "madlib": _Rule("01_generate_madlib_artifacts", "src/template_madlib/analysis_figures", "_save_figure", (_CONFIG,)),
    "methods_paper": _Rule("methods_analysis", "scripts/methods_analysis", "run_methods_analysis"),
}
_NAMED = {
    "pitch_deck": (
        "16_generate_charts",
        "src/template_pitch_deck/chart_rendering",
        {
            "coverage_by_exemplar": "render_coverage_bar_chart",
            "test_count_vs_coverage": "render_test_count_vs_coverage_scatter",
            "infra_subpackage_sizes": "render_infra_subpackage_donut",
        },
    ),
    "redacted_report": (
        "02_build_figures",
        "src/redacted_report/figures",
        {
            "disclosure_control_matrix": "_draw_matrix_figure",
            "redaction_flow": "_draw_flow_figure",
        },
    ),
    "formal": (
        "02_run_analysis",
        "src/template_formal/colony/visualization",
        {
            "colony_convergence_tick_distribution": "write_convergence_tick_histogram",
            "colony_demo_convergence": "write_demo_convergence_figure",
        },
    ),
}
_PLOTTERS = {
    "prose_project": ("y_generate_prose_figures", "src/template_prose_project/figures/figures", _REPORT),
    "search_project": (
        "y_generate_search_figures",
        "src/template_search_project/publish/figures",
        "output/search/results.json",
    ),
    "registered_report": ("generate_figures", "src/registered_report/figures", "data/example_registration.json"),
}


def _literature_plot_function(stem: str) -> str:
    """Both literature projects call the same plotters, including the shortened filename."""
    return "plot_assertion_type_breakdown" if stem == "assertion_breakdown" else "plot_" + stem


def _rule(scope: str, path: str) -> _Rule | None:
    if not scope.startswith("templates/template_") or not path.startswith(_FIGURE) or not path.endswith(".png"):
        return None
    key = scope.removeprefix("templates/template_")
    stem = PurePosixPath(path).stem
    needed: tuple[str, ...]
    if key in _SIMPLE:
        return _SIMPLE[key]
    if key in _NAMED:
        script, module, functions = _NAMED[key]
        return _Rule(script, module, functions[stem]) if stem in functions else None
    if key in _PLOTTERS:
        script, module, data = _PLOTTERS[key]
        return _Rule(script, module, "plot_" + stem, (data,))
    if key in _LITERATURE and stem in _LITERATURE_PLOTS:
        module, field = _LITERATURE_PLOTS[stem]
        needed = (_DATA + field + ".json",)
        if field == "citation_network":
            needed += (_CITATION_GRAPH,)
        if key == "advanced_literature_review":
            return _Rule("04_generate_figures", "scripts/04_generate_figures", "main", needed)
        return _Rule("04_generate_figures", "src/visualization/" + module, _literature_plot_function(stem), needed)
    if key == "active_inference":
        return _Rule(
            "generate_figures",
            "src/visualizations/figure_io",
            "save_figure_png",
            ("figures.yaml", *_ACTIVE_INPUTS.get(stem, ())),
        )
    if key == "template":
        module, function = {
            "architecture_overview": ("figure_architecture_overview", "generate_architecture_overview"),
            "comparative_feature_matrix": ("figure_comparative_matrix", "generate_comparative_feature_matrix"),
        }.get(stem, ("viz_palette", "save_presentation_panel"))
        return _Rule("generate_architecture_viz", "src/template_template/figures/" + module, function)
    if key == "newspaper":
        function = {"weather_7day": "weather_chart", "tides": "tide_chart", "crab_landings": "crab_landings_chart"}.get(
            stem, "generate_all"
        )
        return _Rule("10_generate_figures", "src/newspaper/figures", function, ("content/edition.yaml",))
    if scope == _STORY:
        if path == _CONTACT:
            return _Rule(_STORY_SCRIPT, "src/storybook/rendering", "build_contact_sheet", (_STORY_CONFIG,))
        if path.startswith(_PAGES) and path == _PAGES + stem + ".png":
            return _Rule(_STORY_SCRIPT, "src/storybook/illustration", "render_page_image", (_STORY_CONFIG,))
    if key == "textbook":
        if stem in _CHAPTERS:
            return _Rule("generate_figures", "src/visualization/plots", "generate_chapter_figures", (_CONFIG,))
        needed = (_CONFIG, _CASE_STUDY) if stem == "part_III_case_studies" else (_CONFIG,)
        return _Rule("generate_figures", "src/visualization/_scaffold", "save_figure", needed)
    if key == "autoscientists":
        script = "run_search_comparison" if stem == "search_comparison" else "run_ablation"
        return _Rule(script, "src/template_autoscientists/figures/figures", "_save")
    if key == "pools_rules_tools":
        module, function = {
            "cover_art": ("cover_figure", "generate_cover_art"),
            "rule_hierarchy": ("rule_hierarchy_figure", "_save"),
        }.get(stem, ("figures", "_save"))
        return _Rule("05_generate_figures", "src/template_pools_rules_tools/figures/" + module, function)
    if key == "autopoiesis":
        if stem == "cover_art":
            return _Rule("generate_cover_art", "src/template_autopoiesis/figures/cover_art", "render_cover")
        needed = (_DATA + "coverage_full.json",) if stem == "fig_coverage_by_module" else (_CONFIG,)
        return _Rule(
            "01_generate_manuscript_assets",
            "src/template_autopoiesis/manuscript/manuscript_figures",
            "fig_product_space_annotation" if stem == "fig_product_space" else stem,
            needed,
        )
    if key == "gold_refinement":
        if stem == "cover_visualization":
            return _Rule(
                "zz_generate_cover_visualization",
                "src/template_gold_refinement/cover_visualization",
                "_save_cover_figure",
                (_CONFIG,),
            )
        return _Rule("refinement_analysis", "src/figures/_common", "_save_figure", (_CONFIG,))
    if key == "autoresearch_project":
        needed = (_CONFIG, "autoresearch.yaml", "human_review.yaml")
        if not stem.startswith("autoresearch_"):
            needed += ("mnist_task.yaml", "data/mnist_small.npz")
        return _Rule(
            "run_autoresearch_loop", "src/template_autoresearch_project/figures/figures_core", "save_figure", needed
        )
    if key == "sia":
        module = {"sia_metric_progression": "sia_metrics", "sia_loop_topology": "sia_loop_diagram"}.get(stem, stem)
        needed = (_CONFIG,) if stem == "sia_loop_topology" else (_CONFIG, _SIA_RUN)
        return _Rule("run_sia_loop", "src/template_sia/figures/" + module, "write_" + stem, needed)
    return None


def _matches(rule: _Rule, scope: str, stage: str, producer: dict[str, Any]) -> bool:
    return (
        stage == f"analysis:scripts/{rule.script}.py"
        and producer["source"] == f"projects/{scope}/{rule.module}.py"
        and producer["function"] == rule.function
    )


def _input_stage(scope: str, path: str) -> str | None:
    if not path.startswith("output/"):
        return None
    if scope.removeprefix("templates/template_") in _LITERATURE:
        script = "03_build_knowledge_graph" if path in _KNOWLEDGE_INPUTS else "02_meta_analysis_pipeline"
    else:
        script = _GENERATORS[path]
    return f"analysis:scripts/{script}.py"


def _citation_roles(scope: str, producer: dict[str, Any], row: dict[str, Any]) -> bool:
    """Require the two real analysis and plotting sites, including Advanced's local callers."""
    if scope == _OFFLINE_LITERATURE:
        writer = ("src/analysis/pipeline_runner.py", "run_meta_analysis_pipeline")
        loader = "_load_json" if row["path"] == _CITATION_METRICS else "generate_all_figures"
        reader = ("src/visualization/figure_runner.py", loader)
    else:
        writer = ("scripts/02_meta_analysis_pipeline.py", "main")
        reader = ("scripts/04_generate_figures.py", "main")
    return all(
        frame["source"] == f"projects/{scope}/{path}" and frame["function"] == function
        for frame, (path, function) in ((producer, writer), (row["consumer"], reader))
    )


def _contact_inputs(
    graph: dict[str, Any],
    event: dict[str, Any],
    before: list[dict[str, Any]],
    config_ordinal: int,
) -> list[dict[str, Any]] | None:
    """Bind every thumbnail to the exact same-worker page it was read from."""
    writes = [row for row in graph["completed_writes"]["records"] if row["path"].startswith(_PAGES)]
    reads = [row for row in before if row["consumer"]["function"] == "build_contact_sheet"]
    if not writes or len(writes) != len(reads) or len({row["path"] for row in writes}) != len(writes):
        return None
    result = []
    for read, written in zip(reads, writes, strict=True):
        page = _rule(_STORY, written["path"])
        if (
            page is None
            or not _matches(page, _STORY, "analysis:scripts/" + _STORY_SCRIPT + ".py", written["producer"])
            or written["ordinal"] >= event["ordinal"]
            or not config_ordinal <= written["prior_registered_read_count"] < reads[0]["ordinal"]
            or read["origin"] != f"actual-completed-Source-write:{written['ordinal']}"
            or any(read["consumer"][k] != event["producer"][k] for k in ("source", "source_sha256"))
            or any(read[k] != written[k] for k in ("path", "sha256", "bytes", "native_identity", "retained_path"))
        ):
            return None
        result.append({k: read[k] for k in ("path", "sha256", "bytes", "ordinal", "consumer", "origin")})
    return result


def _story_pages(source: bytes) -> list[str]:
    """Recover the ordered image names from the same admitted YAML as print."""
    import yaml

    pages = yaml.safe_load(source)["pages"]
    if not pages or [page["number"] for page in pages] != list(range(len(pages))):
        raise ValueError("Storybook contact sheet requires the declared page order")
    return [_PAGES + ("00_cover.png" if i == 0 else f"{i:02d}_{page['slug']}.png") for i, page in enumerate(pages)]


def _active_sources(stem: str, before: list[dict[str, Any]], writes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect authored inputs for the independent public program check.

    Secret scans and inventory digests are not figure readers. The matrix and
    scholarship builders must consume their originals before writing the data.
    """
    sites = {
        ".yaml": ("template_active_inference/yaml_io", "load_yaml"),
        ".lean": ("visualizations/lean_boundary", "_scan_lean_file"),
        ".md": ("gnn/parser", "parse_gnn_file"),
        ".bib": ("roadmap_tracks/scholarship", "_bib_entries"),
    }
    result = []
    for path in _ACTIVE_SOURCES[stem]:
        source, function = sites[PurePosixPath(path).suffix]
        prefix = before
        if (stem.startswith("sheaf_") and path in _SHEAF_SOURCES[:2]) or path.endswith(".bib"):
            data = _ACTIVE_RENDER_INPUTS[stem][0]
            limit = next((w["prior_registered_read_count"] for w in reversed(writes) if w["path"] == data), 0)
            prefix = before[:limit]
        for row in reversed(prefix):
            if (
                row["path"] == path
                and row["origin"] == "original-incoming-body"
                and row["consumer"]["source"] == f"projects/{_ACTIVE}/src/{source}.py"
                and row["consumer"]["function"] == function
            ):
                result.append({k: row[k] for k in ("path", "sha256", "bytes", "ordinal", "consumer", "origin")})
                break
    return result


def figure_inputs(
    scope: str,
    path: str,
    stage: dict[str, Any],
    event: dict[str, Any],
    prior: dict[str, tuple[str, dict[str, Any], dict[str, Any]]],
) -> dict[str, Any] | None:
    """Join only actual earlier reads and the immediately preceding held writer.

    Caller has authenticated the entire ordered prefix against incoming bodies
    or earlier, same-stage completed writes. An earlier stage must have written
    every generated data input with exactly that retained and physical identity.
    The offline Literature profile instead consumes committed knowledge data.
    Its exact admitted bytes are checked independently in figure_programs.
    """
    rule = _rule(scope, path)
    key = stage["stage_key"]
    if rule is None or not _matches(rule, scope, key, event["producer"]):
        return None
    graph = stage["registered_returned_reads"]
    before = graph["records"][: event["prior_registered_read_count"]]
    inputs = []
    for name in rule.reads:
        writer = _input_stage(scope, name)
        candidates = [read for read in before if read["path"] == name]
        if not candidates:
            return None
        row = candidates[-1]
        if name == _CASE_STUDY and (
            row["consumer"]["source"] != f"projects/{scope}/src/textbook/analysis.py"
            or row["consumer"]["function"] != "load_case_study_observations"
        ):
            return None
        if writer == key:
            prefix = "actual-completed-Source-write:"
            if not row["origin"].startswith(prefix):
                return None
            number = int(row["origin"].removeprefix(prefix))
            if not 0 < number < event["ordinal"]:
                return None
            if scope == _ACTIVE:
                writes = graph["completed_writes"]["records"]
                previous_writes = [w for w in writes[: event["ordinal"] - 1] if w["path"] == name]
                if not previous_writes:
                    return None
                original = previous_writes[-1]
                coverage = name == _DATA + "sheaf_coverage_matrix.json"
                consumer = "manuscript/sheaf/coverage" if coverage else "visualizations/figure_helpers"
                producer = "manuscript/sheaf/coverage" if coverage else "template_active_inference/json_io"
                if (
                    original["ordinal"] != number
                    or original["prior_registered_read_count"] >= row["ordinal"]
                    or any(
                        original[k] != row[k] for k in ("path", "sha256", "bytes", "native_identity", "retained_path")
                    )
                    or row["consumer"]["source"] != f"projects/{scope}/src/{consumer}.py"
                    or row["consumer"]["function"] != ("load_coverage_json" if coverage else "load_json_artifact")
                    or original["producer"]["source"] != f"projects/{scope}/src/{producer}.py"
                    or original["producer"]["function"] != ("write_coverage_json" if coverage else "write_json")
                ):
                    return None
        elif row["origin"] != "original-incoming-body":
            return None
        elif scope == _OFFLINE_LITERATURE and name in _KNOWLEDGE_INPUTS:
            if name in prior or row["consumer"]["function"] != "_load_json":
                return None
        elif writer:
            previous = prior.get(name)
            if (
                not previous
                or previous[0] != writer
                or any(
                    previous[1][field] != row[field]
                    for field in ("path", "sha256", "bytes", "native_identity", "retained_path")
                )
            ):
                return None
            if name in {_CITATION_GRAPH, _CITATION_METRICS} and (
                len(candidates) != 1 or not _citation_roles(scope, previous[2]["producer"], row)
            ):
                return None
        inputs.append({k: row[k] for k in ("path", "sha256", "bytes", "ordinal", "consumer", "origin")})
    if _CITATION_GRAPH in rule.reads and inputs[0]["ordinal"] >= inputs[1]["ordinal"]:
        return None
    stem = PurePosixPath(path).stem
    if rule.function == "generate_chapter_figures":
        # The chapter is written via destination.write_bytes(generated.read_bytes()).
        # Demand the exact earlier chart produced in this same worker.
        name = _FIGURE + _CHAPTERS[stem] + ".png"
        earlier = [
            item for item in graph["completed_writes"]["records"][: event["ordinal"] - 1] if item["path"] == name
        ]
        original = _rule(scope, name)
        if (
            not earlier
            or original is None
            or not _matches(original, scope, key, earlier[-1]["producer"])
            or any(earlier[-1][k] != event[k] for k in ("sha256", "bytes"))
        ):
            return None
    evidence = {"script": stage["script"], "inputs": sorted(inputs, key=lambda row: row["ordinal"])}
    if scope == _ACTIVE and stem in _ACTIVE_SOURCES:
        evidence["authored"] = _active_sources(
            stem, before, graph["completed_writes"]["records"][: event["ordinal"] - 1]
        )
    if scope == _STORY:
        config = inputs[0]
        if (
            config["consumer"]["source"] != f"projects/{scope}/src/storybook/story.py"
            or config["consumer"]["function"] != "load_storybook"
        ):
            return None
        if path == _CONTACT:
            pages = _contact_inputs(graph, event, before, config["ordinal"])
            if not pages:
                return None
            evidence["contact_pages"] = pages
    return evidence


def _calls(program: ast.Module, function: str, line: int) -> list[ast.Call]:
    return [
        node
        for definition in ast.walk(program)
        if isinstance(definition, ast.FunctionDef) and definition.name == function
        for node in ast.walk(definition)
        if isinstance(node, ast.Call)
        and node.lineno <= line <= (node.end_lineno or node.lineno)
        and (
            (isinstance(node.func, ast.Attribute) and node.func.attr in ("save", "savefig", "write_bytes"))
            or (isinstance(node.func, ast.Name) and node.func.id == "generate_all_figures")
        )
    ]


def _offline_knowledge(
    row: dict[str, Any], inventory: dict[str, tuple[str, str]], read: Callable[[str], bytes]
) -> bool:
    """Verify a committed score input without claiming the optional live stage ran."""
    import yaml

    prefix = "projects/" + _OFFLINE_LITERATURE + "/"
    data = prefix + row["path"]
    config = prefix + _CONFIG
    runner = prefix + "src/visualization/figure_runner.py"
    if (
        inventory.get(data, ("", ""))[0] != "deliverable"
        or inventory.get(config, ("", ""))[0] != "file"
        or row["consumer"]["source"] != runner
        or inventory.get(runner) != ("file", row["consumer"]["source_sha256"])
        or row["consumer"]["function"] != "_load_json"
        or row["origin"] != "original-incoming-body"
    ):
        return False
    scripts = yaml.safe_load(read(config))["analysis"]["scripts"]
    body = read(data)
    return (
        isinstance(scripts, list)
        and "04_generate_figures.py" in scripts
        and "03_build_knowledge_graph.py" not in scripts
        and len(body) == row["bytes"]
        and hashlib.sha256(body).hexdigest() == row["sha256"]
    )


def figure_programs(
    scope: str,
    observed: list[dict[str, Any]],
    *,
    source_identity: str,
    records: tuple[tuple[str, str, str], ...],
    read: Callable[[str], bytes],
) -> dict[str, dict[str, str]]:
    """Bind the actual writer call, script defaults and all generator modules.

    The independent public inventory fixes eligible output paths and the whole
    project program, including constants in helper modules. Parse each original
    module only once. No generator code from the evidence tree is executed.
    """
    prefix = "projects/" + scope + "/"
    shared = "projects/templates/template_literature_meta_analysis/src/visualization/"
    advanced = scope == "templates/template_advanced_literature_review"
    inventory = {
        name: (kind, digest)
        for name, kind, digest in records
        if name.startswith(prefix) or (advanced and name.startswith(shared))
    }
    source = {name: digest for name, (kind, digest) in inventory.items() if kind == "file"}
    modules = {name: digest for name, digest in source.items() if name.endswith(".py")}
    program = canonical_digest(modules)
    cache: dict[str, ast.Module] = {}
    pages = _story_pages(read(prefix + _STORY_CONFIG)) if scope == _STORY else []

    def parsed(path: str) -> ast.Module:
        if path not in cache:
            cache[path] = ast.parse(read(path), filename=path)
        return cache[path]

    result = {}
    for item in observed:
        event = item["completed_write"]
        evidence = event.get("figure_inputs")
        if evidence is None:
            continue
        name = item["body"]["path"]
        frame = event["producer"]
        script = evidence["script"]
        if (
            inventory.get(name, ("", ""))[0] != "deliverable"
            or modules.get(frame["source"]) != frame["source_sha256"]
            or modules.get(script["path"]) != script["sha256"]
            or (
                scope == _OFFLINE_LITERATURE
                and any(
                    not _offline_knowledge(row, inventory, read)
                    for row in evidence["inputs"]
                    if row["path"] in _KNOWLEDGE_INPUTS
                )
            )
            or any(
                source.get(prefix + row["path"]) != row["sha256"]
                for row in evidence["inputs"]
                if not row["path"].startswith("output/")
            )
        ):
            continue
        if scope == _ACTIVE:
            authored = evidence.get("authored", [])
            if tuple(row["path"] for row in authored) != _ACTIVE_SOURCES.get(PurePosixPath(name).stem, ()):
                continue
            if any(source.get(prefix + row["path"]) != row["sha256"] for row in authored):
                continue
        if scope == _STORY:
            if name == prefix + _CONTACT:
                if [row["path"] for row in evidence["contact_pages"]] != pages:
                    continue
            elif name.removeprefix(prefix) not in pages:
                continue
        calls = _calls(parsed(frame["source"]), frame["function"], frame["line"])
        if len(calls) != 1:
            continue
        call = calls[0]
        if advanced:
            # The local script invokes the shared Literature runner. The worker
            # records the first project-local frame, outside the shared module.
            stem = PurePosixPath(name).stem
            module, _ = _LITERATURE_PLOTS[stem]
            function = _literature_plot_function(stem)
            runner = shared + "figure_runner.py"
            plot = shared + module + ".py"
            if (
                not isinstance(call.func, ast.Name)
                or call.func.id != "generate_all_figures"
                or runner not in modules
                or plot not in modules
                or not any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id == function
                    and any(isinstance(x, ast.Constant) and x.value == stem + ".png" for x in ast.walk(node))
                    for node in ast.walk(parsed(runner))
                )
                or not any(isinstance(node, ast.FunctionDef) and node.name == function for node in parsed(plot).body)
            ):
                continue
        elif isinstance(call.func, ast.Name):
            continue
        if isinstance(call.func, ast.Attribute) and call.func.attr == "write_bytes":
            if (
                frame["function"] != "generate_chapter_figures"
                or ast.unparse(call) != "destination.write_bytes(generated.read_bytes())"
            ):
                continue
        leaf = parsed(script["path"])
        if scope in {"templates/template_template", "templates/template_pitch_deck"}:
            used = {
                node.func.id
                for node in ast.walk(leaf)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            if not {"verify_reference_inputs", "data_repo_root"} <= used:
                continue
        program_binding = {
            "source_identity": source_identity,
            "project_program": program,
            "invocation": canonical_digest([ast.dump(leaf), ast.dump(call), name]),
        }
        result[name] = {
            **program_binding,
            "origin": canonical_digest([item["producer_stage"], item["body"], event, program_binding]),
        }
    return result


def verified_contact_projection(
    observed: list[dict[str, Any]],
    selected: list[tuple[str, dict[str, str]]],
) -> bool:
    """Match the ordered real thumbnail reads to the already checked print roster."""
    prefix = f"projects/{_STORY}/"
    sheets = [row for row in observed if row["body"]["path"] == prefix + _CONTACT]
    if len(sheets) != 1 or not selected:
        return False
    sheet = sheets[0]
    reads = sheet["completed_write"].get("figure_inputs", {}).get("contact_pages")
    if not reads:
        return False
    expected = [
        (str(index), {"path": prefix + read["path"], "sha256": read["sha256"]}) for index, read in enumerate(reads)
    ]
    expected.append(("contact", {"path": prefix + _CONTACT, "sha256": sheet["body"]["sha256"]}))
    return selected == expected


def verified_figure(origin: dict[str, Any], scope: str, programs: dict[str, dict[str, str]]) -> bool:
    """Project only a previously checked, complete, role-specific witness."""
    name = origin["body"]["path"]
    rule = _rule(scope, name.removeprefix("projects/" + scope + "/"))
    event = origin["completed_write"]
    proof = programs.get(name)
    evidence = event.get("figure_inputs")
    if not rule or not proof or not evidence or not _matches(rule, scope, origin["producer_stage"], event["producer"]):
        return False
    rows = evidence["inputs"]
    return (
        evidence["script"]["path"] == f"projects/{scope}/scripts/{rule.script}.py"
        and sorted(row["path"] for row in rows) == sorted(rule.reads)
        and all(0 < row["ordinal"] <= event["prior_read_count"] for row in rows)
        and [row["ordinal"] for row in rows] == sorted({row["ordinal"] for row in rows})
        and set(proof) == {"source_identity", "project_program", "invocation", "origin"}
        and all(isinstance(value, str) and len(value) == 64 for value in proof.values())
        and proof["origin"]
        == canonical_digest(
            [origin["producer_stage"], origin["body"], event, {k: v for k, v in proof.items() if k != "origin"}]
        )
    )
