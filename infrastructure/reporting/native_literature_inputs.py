"""Check how the offline Literature stages obtain corpus bytes and manuscript data."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from infrastructure.core.analysis_data_custody import same_analysis_body

_ADVANCED = "templates/template_advanced_literature_review"
LITERATURE_SCOPES = frozenset({"templates/template_literature_meta_analysis", _ADVANCED})


def require_literature_variables(
    scope: str,
    stages: list[dict[str, Any]],
    latest: dict[str, tuple[str, dict[str, Any], dict[str, Any]]],
    values: dict[str, Any],
    *,
    records: tuple[tuple[str, str, str], ...],
    read: Callable[[str], bytes],
) -> None:
    """Join the variable writer's reads to earlier stages of this run or admitted offline data."""
    advanced = scope == _ADVANCED
    prefix = f"projects/{scope}/"
    inject = "analysis:scripts/05_inject_variables.py"
    stages_by_key = {stage["stage_key"]: stage for stage in stages}
    origin = latest.get("output/data/manuscript_variables.json")
    if origin is None or origin[0] != inject or inject not in stages_by_key:
        raise ValueError("Literature variables require the actual injection stage")
    order = list(stages_by_key)
    earlier = order[: order.index(inject)]
    graph = stages_by_key[inject]["registered_returned_reads"]
    before: list[dict[str, Any]] = graph["records"][: origin[2]["prior_read_count"]]
    # Advanced delegates file I/O to the shared package. Its first local
    # frame is the context method that called the shared loader.
    loader = prefix + "src/manuscript/variables/" + ("context.py" if advanced else "io.py")
    digest = hashlib.sha256(read(loader)).hexdigest()

    def consumed(path: str) -> dict[str, Any]:
        hits = [row for row in before if row["path"] == path]
        if len(hits) != 1:
            raise ValueError("Literature variable input requires one actual earlier read: " + path)
        row = hits[0]
        function = "load_json"
        if path == "output/data/topics.json":
            function = "load_json_raw" if advanced else "load_pipeline_json_raw"
        consumer = row["consumer"]
        if (
            row["origin"] != "original-incoming-body"
            or consumer["source"] != loader
            or consumer["source_sha256"] != digest
            or consumer["function"] != function
        ):
            raise ValueError("Literature variable input lost its actual loader: " + path)
        return row

    generated = dict.fromkeys(
        (
            "temporal_analysis",
            "citation_network",
            "subfield_classification",
            "topics",
            "tfidf_data",
            "descriptive_stats",
            "entities",
            "keyphrases",
            "embedding_analysis",
        ),
        "analysis:scripts/02_meta_analysis_pipeline.py",
    )
    generated["fulltext_assessment"] = "analysis:scripts/06_fulltext_assessment.py"
    if advanced:
        generated["phase_metadata"] = "analysis:scripts/01b_fixture_phase_replay.py"
    for stem, stage in generated.items():
        path = f"output/data/{stem}.json"
        origin = latest.get(path)
        if (
            origin is None
            or origin[0] != stage
            or stage not in earlier
            or not same_analysis_body(consumed(path), origin[1])
        ):
            raise ValueError("Literature variables require the exact earlier generated input: " + path)

    # The default pipeline omits stages 03 and 10. Being present in a run's
    # incoming inventory alone cannot establish a committed score input.
    files = {path for path, kind, _ in records if kind == "deliverable" and path.startswith(prefix)}
    absent: set[str] = set()
    for stem in ("assertion_summary", "hypothesis_scores", "reproducibility_summary", "reproducibility_scores"):
        candidates = (f"output/data/{stem}.json", f"output/{stem}.json")
        selected = next((p for p in candidates if prefix + p in files), None)
        if any(row["path"] in candidates and row["path"] != selected for row in graph["records"]):
            raise ValueError("Literature variables consumed an uncommitted offline input: " + stem)
        if selected is None:
            absent.add(stem)
            continue
        actual = consumed(selected)
        body = read(prefix + selected)
        if selected in latest or len(body) != actual["bytes"] or hashlib.sha256(body).hexdigest() != actual["sha256"]:
            raise ValueError("Literature offline input differs from the committed body: " + selected)
    defaults: dict[str, str] = {}
    if "reproducibility_summary" in absent:
        defaults.update(
            REPRODUCIBILITY_MEAN_SCORE="pending",
            REPRODUCIBILITY_N_PAPERS_SCORED="0",
            REPRODUCIBILITY_LOW_SCORE_COUNT="0",
        )
        if advanced:
            defaults.update(REPRO_MEAN_SCORE="pending", REPRO_PAPERS_SCORED="0")
    if "reproducibility_scores" in absent:
        defaults["REPRODUCIBILITY_TABLE"] = "| Paper | Composite | Content | Structural |\n| --- | --- | --- | --- |"
    if any(values.get(key) != value for key, value in defaults.items()):
        raise ValueError("Literature cannot report scores without the offline assessment")


def literature_corpus(scope: str, stages: list[dict[str, Any]], read: Callable[[str], bytes]) -> None:
    """Bind each real reader to the committed corpus, separate from the phase exports."""
    prefix = f"projects/{scope}/"
    path = "output/data/corpus.jsonl"
    analysis = "analysis:scripts/02_meta_analysis_pipeline.py"
    fixture = "analysis:scripts/01b_fixture_phase_replay.py"
    sites = {analysis: ("src/literature/corpus.py", "load")}
    if scope == _ADVANCED:
        # Advanced uses the shared package's Corpus.load. Its nearest local
        # caller is the phase runner in 01b and the script itself in 02.
        sites = {
            fixture: ("src/multi_phase/search.py", "replay_fixture"),
            analysis: ("scripts/02_meta_analysis_pipeline.py", "main"),
        }
    fulltext = "analysis:scripts/06_fulltext_assessment.py"
    if any(stage["stage_key"] == fulltext for stage in stages):
        sites[fulltext] = ("scripts/06_fulltext_assessment.py", "main") if fixture in sites else sites[analysis]
    injection = "analysis:scripts/05_inject_variables.py"
    if any(stage["stage_key"] == injection for stage in stages):
        sites[injection] = (
            ("src/manuscript/variables/context.py", "from_output_dir")
            if scope == _ADVANCED
            else ("src/manuscript/variables/io.py", "count_jsonl_lines")
        )
    if [stage["stage_key"] for stage in stages if stage["stage_key"] in sites] != list(sites):
        raise ValueError("Literature requires its ordered corpus stages")
    body = read(prefix + path)
    original = None
    for stage in stages:
        key = stage["stage_key"]
        if key not in sites:
            continue
        graph = stage["registered_returned_reads"]
        inputs = [row for row in graph["records"] if row["path"] == path]
        writes = graph["completed_writes"]["records"]
        if len(inputs) != 1 or not writes or any(write["path"] == path for write in writes):
            raise ValueError("Literature requires one complete corpus read and observed analysis writes")
        row = inputs[0]
        module, function = sites[key]
        if (
            row["origin"] != "original-incoming-body"
            or row["consumer"]["source"] != prefix + module
            or row["consumer"]["source_sha256"] != hashlib.sha256(read(prefix + module)).hexdigest()
            or row["consumer"]["function"] != function
            or len(body) != row["bytes"]
            or hashlib.sha256(body).hexdigest() != row["sha256"]
            or (original is not None and not same_analysis_body(original, row))
            or any(row["ordinal"] > write["prior_registered_read_count"] for write in writes)
        ):
            raise ValueError("Literature analysis did not consume its exact committed corpus before writing")
        if key == fixture and not {"output/data/phase_metadata.json", "output/data/cross_phase_analysis.json"} <= {
            write["path"]
            for write in writes
            if write["producer"]["source"] == prefix + module and write["producer"]["function"] == function
        }:
            raise ValueError("Advanced Literature fixture requires its original phase outputs")
        original = row
