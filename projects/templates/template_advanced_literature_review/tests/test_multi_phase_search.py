"""Contract tests for phase-aware literature search behavior."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from literature.corpus import Corpus
from literature.models import Paper
from multi_phase.contracts import (
    build_cross_phase_conflict_report,
    score_llm_calibration,
    validate_cross_phase_conflicts,
    validate_llm_calibration,
    validate_phase_artifact_manifest,
    validate_phase_boundaries,
    validate_phase_provenance,
)
from multi_phase.search import (
    LLMFilterEngine,
    MultiPhaseSearchRunner,
    PhasedPaper,
    PhaseMetadata,
)


@pytest.fixture
def sample_config() -> dict[str, object]:
    """Return a minimal phase configuration with one optional LLM filter."""
    return {
        "project_config": {
            "search_phases": {
                "phase_1_foundation": {
                    "name": "Foundation Phase",
                    "description": "Basic search",
                    "queries": ["test query"],
                    "max_results_per_query": 100,
                    "engines": {"arxiv": True, "openalex": False},
                    "deterministic_filters": {
                        "min_year": 2020,
                        "min_citation_count": 5,
                    },
                }
            },
            "llm_filters": {
                "test_filter": {
                    "prompt": "Classify this: {abstract}",
                    "apply_to_phases": ["phase_1_foundation"],
                    "keep_values": ["yes"],
                }
            },
            "llm_extraction": {
                "model": "gemma3:4b",
                "base_url": "http://127.0.0.1:1",
                "temperature": 0.1,
                "timeout_seconds": 1,
                "max_retries": 1,
            },
        }
    }


@pytest.fixture
def config_path(tmp_path: Path, sample_config: dict[str, object]) -> Path:
    """Write ``sample_config`` to a temporary YAML file."""
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(sample_config), encoding="utf-8")
    return path


@pytest.fixture
def sample_papers() -> list[Paper]:
    """Return papers spanning the deterministic filter boundaries."""
    return [
        Paper(
            title="Test Paper 1",
            abstract="This is a test abstract about exoplanets.",
            year=2022,
            citation_count=10,
            venue="Nature",
        ),
        Paper(
            title="Test Paper 2",
            abstract="Another test abstract about atmospheres.",
            year=2019,
            citation_count=2,
            venue="arXiv",
        ),
        Paper(
            title="Test Paper 3",
            abstract="A third test paper.",
            year=2023,
            citation_count=15,
            venue="Science",
        ),
    ]


@pytest.fixture
def llm_server(request: pytest.FixtureRequest) -> Iterator[str]:
    """Serve a real local Ollama-compatible response without external I/O."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
            assert self.path == "/api/generate"
            assert payload["stream"] is False
            body = json.dumps(getattr(request, "param", {"response": '"yes".'})).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_phase_metadata_initialization() -> None:
    metadata = PhaseMetadata(
        phase_id="test_phase",
        name="Test Phase",
        description="A test phase",
        start_time=1000.0,
    )
    assert metadata.queries_executed == []
    assert metadata.deterministic_filters_applied == {}
    assert metadata.depends_on == []


def test_phased_paper_records_discovery_phase() -> None:
    phased = PhasedPaper(
        paper=Paper(title="Test", abstract="Test abstract"),
        discovered_in_phase="phase_1",
    )
    assert phased.phases_found_in == ["phase_1"]


def test_deterministic_filters(config_path: Path, sample_papers: list[Paper], tmp_path: Path) -> None:
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    recent = runner.apply_deterministic_filters(sample_papers, {"min_year": 2020})
    cited = runner.apply_deterministic_filters(sample_papers, {"min_citation_count": 10})
    venues = runner.apply_deterministic_filters(sample_papers, {"venue_patterns": ["nature"]})
    older = runner.apply_deterministic_filters(sample_papers, {"max_year": 2022})
    unknown_venue = Paper(title="Unknown venue", abstract="Text", venue=None)
    venue_or_unknown = runner.apply_deterministic_filters(
        [*sample_papers, unknown_venue], {"venue_patterns": ["nature"]}
    )
    assert [paper.title for paper in recent] == ["Test Paper 1", "Test Paper 3"]
    assert [paper.title for paper in cited] == ["Test Paper 1", "Test Paper 3"]
    assert [paper.title for paper in venues] == ["Test Paper 1"]
    assert [paper.title for paper in older] == ["Test Paper 1", "Test Paper 2"]
    assert [paper.title for paper in venue_or_unknown] == [
        "Test Paper 1",
        "Unknown venue",
    ]


def test_llm_filter_uses_real_local_http_server(llm_server: str, sample_papers: list[Paper]) -> None:
    engine = LLMFilterEngine(
        {
            "model": "gemma3:4b",
            "base_url": llm_server,
            "temperature": 0.1,
            "timeout_seconds": 2,
            "max_retries": 1,
        }
    )
    result = engine.apply_filter(
        sample_papers[0],
        {"prompt": "Is this relevant? {abstract}", "keep_values": ["yes"]},
    )
    assert result == "yes"


def test_llm_filter_handles_missing_abstract_and_connection_failure() -> None:
    engine = LLMFilterEngine(
        {
            "base_url": "http://127.0.0.1:1",
            "timeout_seconds": 1,
            "max_retries": 1,
        }
    )
    assert (
        engine.apply_filter(
            Paper(title="No abstract"),
            {"prompt": "Classify: {abstract}"},
        )
        == "no_abstract"
    )
    assert (
        engine.apply_filter(
            Paper(title="Unavailable", abstract="Content"),
            {"prompt": "Classify: {abstract}"},
        )
        == "error"
    )


def test_runner_initialization(config_path: Path, tmp_path: Path) -> None:
    output_dir = tmp_path / "custom-output"
    runner = MultiPhaseSearchRunner(config_path, output_dir=output_dir)
    assert "phase_1_foundation" in runner.search_phases
    assert "test_filter" in runner.llm_filters
    assert runner.llm_engine is not None
    assert runner.output_dir == output_dir.resolve()


def test_phase_configuration_validation_rejects_invalid_temporal_bounds(tmp_path: Path) -> None:
    config_path = tmp_path / "invalid.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "project_config": {
                    "search_phases": {
                        "phase_a": {
                            "queries": ["first"],
                            "deterministic_filters": {"min_year": 2025, "max_year": 2020},
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    report = runner.validate_phase_configuration()
    assert report["status"] == "fail"
    assert report["issues"][0]["code"] == "invalid_year_bounds"
    with pytest.raises(ValueError, match="Invalid phase configuration"):
        runner.replay_fixture(tmp_path / "missing.jsonl")


def test_phase_boundary_contract_rejects_non_numeric_and_empty_queries() -> None:
    issues = validate_phase_boundaries(
        {
            "phase": {
                "queries": [""],
                "temporal_boundary": {"min_year": "recent", "max_year": 2020},
            }
        }
    )
    assert {issue["code"] for issue in issues} == {"invalid_queries", "invalid_temporal_bound"}


def test_phase_boundary_contract_rejects_malformed_phase_shapes() -> None:
    """Malformed phase containers fail at the phase boundary, not in search code."""
    assert validate_phase_boundaries([])[0]["code"] == "phases_not_mapping"
    issues = validate_phase_boundaries(
        {
            "not-a-phase": "text",
            "bad-filters": {"queries": ["q"], "deterministic_filters": []},
            "bad-boundary": {"queries": ["q"], "temporal_boundary": []},
            "none-filters": {"queries": ["q"], "deterministic_filters": None},
            "bad-year": {"queries": ["q"], "temporal_boundary": {"max_year": 2020.5}},
        }
    )
    assert {issue["code"] for issue in issues} == {
        "phase_not_mapping",
        "invalid_filters",
        "invalid_temporal_boundary",
        "invalid_temporal_bound",
    }


def test_cross_phase_conflict_contract_requires_explicit_polarity() -> None:
    assert validate_cross_phase_conflicts(
        [
            {"paper_id": "p1", "claim_id": "c1", "polarity": "support"},
            {"paper_id": "p1", "claim_id": "c1", "polarity": "contradict"},
        ]
    ) == ["conflicting polarity for p1/c1: support and contradict"]
    assert validate_cross_phase_conflicts([{"paper_id": "p1", "claim_id": "c1"}])


def test_cross_phase_conflict_contract_rejects_malformed_collections() -> None:
    """Non-mapping and malformed assertions remain visible diagnostics."""
    issues = validate_cross_phase_conflicts(["bad", {"paper_id": "p1", "claim_id": "c1", "polarity": "other"}])
    assert len(issues) == 2
    assert validate_cross_phase_conflicts({}) == ["assertions must be a list"]


def test_phase_provenance_requires_source_and_rejects_duplicate_rows() -> None:
    records = [
        {"phase": "phase_1", "artifact": "phase_1.jsonl", "producer": "runner", "source": "fixture"},
        {"phase": "phase_1", "artifact": "phase_1.jsonl", "producer": "runner", "source": "fixture"},
        {"phase": "phase_2", "artifact": "../private.jsonl", "producer": "", "source": ""},
    ]
    issues = validate_phase_provenance(records, ["phase_1", "phase_2"])
    assert any("duplicate phase provenance" in issue for issue in issues)
    assert any("unsafe" in issue for issue in issues)
    assert any("requires a producer" in issue for issue in issues)
    assert any("requires a source" in issue for issue in issues)


def test_cross_phase_conflict_report_is_review_not_scientific_support() -> None:
    report = build_cross_phase_conflict_report(
        [
            {"phase": "phase_1", "paper_id": "p1", "claim_id": "c1", "polarity": "support", "source": "a"},
            {
                "phase": "phase_2",
                "paper_id": "p1",
                "claim_id": "c1",
                "polarity": "contradict",
                "source": "b",
            },
        ],
        ["phase_1", "phase_2"],
    )
    assert report["status"] == "review"
    assert report["conflicts"]
    assert build_cross_phase_conflict_report(None, ["phase_1"])["status"] == "not_configured"


def test_llm_calibration_contract_scores_offline_fixture() -> None:
    cases = [
        {"id": "yes-1", "abstract": "measured signal", "expected": "yes"},
        {"id": "no-1", "abstract": "future work", "expected": "no"},
    ]
    assert validate_llm_calibration(cases) == []
    assert score_llm_calibration(cases, {"yes-1": "yes", "no-1": "no"})["accuracy"] == 1.0
    assert score_llm_calibration(cases, {"yes-1": "yes"})["status"] == "review"


def test_llm_calibration_contract_rejects_bad_fixture_and_predictions() -> None:
    """Calibration fixtures require unique IDs, text, and known labels."""
    cases = [
        {"id": "duplicate", "abstract": "text", "expected": "yes"},
        {"id": "duplicate", "abstract": "", "expected": "maybe"},
        "not-a-case",
    ]
    issues = validate_llm_calibration(cases)
    assert any("duplicate" in issue for issue in issues)
    assert any("abstract" in issue for issue in issues)
    assert any("expected" in issue for issue in issues)
    assert any("mapping" in issue for issue in issues)
    assert score_llm_calibration([], {})["status"] == "invalid"


def test_tracked_llm_filter_calibration_fixture_is_valid_and_scorable() -> None:
    """data/llm_filter_calibration.json is a tracked fixture with no prior
    parser or integration test (data/AGENTS.md requires one for every fixture
    in this directory). Load it through the real calibration contract used by
    the LLM-filter pipeline (``src/multi_phase/contracts.py``).
    """
    project_root = Path(__file__).resolve().parent.parent
    fixture_path = project_root / "data" / "llm_filter_calibration.json"
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))

    assert payload["schema_version"] == "advanced-literature-review/llm-filter-calibration/1"
    cases = payload["cases"]
    assert validate_llm_calibration(cases) == []

    perfect_predictions = {case["id"]: case["expected"] for case in cases}
    result = score_llm_calibration(cases, perfect_predictions)
    assert result["status"] == "pass"
    assert result["accuracy"] == 1.0
    assert result["n"] == len(cases) == 4

    partial = score_llm_calibration(cases, {"positive-1": "yes"})
    assert partial["status"] == "review"
    assert "missing predictions" in partial["issues"][0]


def test_phase_artifact_manifest_contract_rejects_duplicate_and_unknown_paths() -> None:
    manifest = {
        "phase_order": ["phase_1"],
        "artifacts": [
            {"path": "phase_1.jsonl", "phases": ["phase_1"]},
            {"path": "phase_1.jsonl", "phases": ["phase_2"]},
        ],
    }
    issues = validate_phase_artifact_manifest(manifest)
    assert any("duplicate artifact path" in issue for issue in issues)
    assert any("unknown phase" in issue for issue in issues)


def test_phase_artifact_manifest_contract_rejects_unsafe_and_malformed_rows() -> None:
    """Artifact manifests reject traversal, empty attribution, and bad roots."""
    assert validate_phase_artifact_manifest([]) == ["manifest must be a mapping"]
    assert validate_phase_artifact_manifest({"phase_order": ["p", "p"], "artifacts": []}) == [
        "phase_order must be a list of unique phase IDs"
    ]
    assert validate_phase_artifact_manifest({"phase_order": ["p"], "artifacts": "bad"}) == ["artifacts must be a list"]
    issues = validate_phase_artifact_manifest(
        {
            "phase_order": ["p"],
            "artifacts": [
                "bad",
                {"path": "../escape.json", "phases": []},
                {"path": "empty.json", "phases": []},
            ],
        }
    )
    assert any("mapping" in issue for issue in issues)
    assert any("unsafe path" in issue for issue in issues)
    assert any("at least one phase" in issue for issue in issues)
    assert any(
        "sha256" in issue
        for issue in validate_phase_artifact_manifest(
            {
                "phase_order": ["p"],
                "artifacts": [{"path": "p.jsonl", "phases": ["p"], "sha256": "bad", "size_bytes": -1}],
            }
        )
    )


def test_phase_artifact_manifest_verifies_current_bytes_and_rejects_symlink_escape(tmp_path: Path) -> None:
    """A passing manifest must describe the files that are actually present."""
    artifact = tmp_path / "phase.jsonl"
    artifact.write_text('{"paper": "p1"}\n', encoding="utf-8")
    manifest = {
        "phase_order": ["phase_1"],
        "artifacts": [
            {
                "path": artifact.name,
                "phases": ["phase_1"],
                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                "size_bytes": artifact.stat().st_size,
            }
        ],
    }
    assert validate_phase_artifact_manifest(manifest, artifact_root=tmp_path) == []

    artifact.write_text('{"paper": "changed"}\n', encoding="utf-8")
    assert any(
        "sha256 does not match" in issue for issue in validate_phase_artifact_manifest(manifest, artifact_root=tmp_path)
    )

    outside = tmp_path.parent / "outside-phase.jsonl"
    outside.write_text("private\n", encoding="utf-8")
    escaped = dict(manifest)
    escaped["artifacts"] = [{**manifest["artifacts"][0], "path": "escaped.jsonl"}]
    (tmp_path / "escaped.jsonl").symlink_to(outside)
    assert any(
        "must not be a symlink" in issue for issue in validate_phase_artifact_manifest(escaped, artifact_root=tmp_path)
    )


def test_llm_phase_filter_records_retained_provenance(
    config_path: Path,
    llm_server: str,
    sample_papers: list[Paper],
    tmp_path: Path,
) -> None:
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    assert runner.llm_engine is not None
    runner.llm_engine.base_url = llm_server
    paper = sample_papers[0]
    runner.all_phased_papers[paper.canonical_id] = PhasedPaper(
        paper=paper,
        discovered_in_phase="phase_1_foundation",
    )
    kept = runner.apply_llm_filters([paper], "phase_1_foundation")
    assert kept == [paper]
    assert runner.all_phased_papers[paper.canonical_id].llm_filters_passed == {"test_filter": "yes"}

    runner.llm_filters["test_filter"]["keep_values"] = ["no"]
    assert runner.apply_llm_filters([paper], "phase_1_foundation") == []
    runner.llm_filters["test_filter"].pop("keep_values")
    runner.llm_filters["test_filter"]["keep_categories"] = ["yes"]
    assert runner.apply_llm_filters([paper], "phase_1_foundation") == [paper]
    assert runner.apply_llm_filters([paper], "unconfigured_phase") == [paper]


@pytest.mark.parametrize("keep_key", ["keep_values", "keep_categories"])
def test_failed_filter_retains_unclassified_cases_for_review(config_path: Path, keep_key: str) -> None:
    runner = MultiPhaseSearchRunner(config_path, project_root=config_path.parent)
    phase = "phase_1_foundation"
    config = runner.llm_filters["test_filter"]
    config[keep_key] = config.pop("keep_values")
    missing = Paper(title="Missing abstract", abstract="   ")
    unavailable = Paper(title="Unavailable provider", abstract="A real abstract.")

    # The test configuration directs requests to the closed loopback port.
    kept = runner.apply_llm_filters([missing, unavailable], phase)
    assert kept == [missing, unavailable]
    assert runner.llm_phase_status[phase] == "completed_with_errors"
    assert runner.llm_unclassified[phase] == {
        missing.canonical_id: {"test_filter": "no_abstract"},
        unavailable.canonical_id: {"test_filter": "error"},
    }
    assert list(runner.all_phased_papers) == [missing.canonical_id, unavailable.canonical_id]
    assert all(not item.llm_filters_passed for item in runner.all_phased_papers.values())
    runner.phase_metadata[phase] = PhaseMetadata(phase, "Foundation", "", start_time=0)
    assert runner._live_phase_metadata()[phase]["llm_unclassified"] == runner.llm_unclassified[phase]


def test_real_rejection_is_distinct_from_missing_abstract(config_path: Path, llm_server: str) -> None:
    runner = MultiPhaseSearchRunner(config_path, project_root=config_path.parent)
    assert runner.llm_engine is not None
    runner.llm_engine.base_url = llm_server
    phase = "phase_1_foundation"
    missing = Paper(title="Unclassified")
    classified = Paper(title="Classified", abstract="A real abstract.")
    runner.llm_filters["test_filter"]["keep_values"] = ["no"]

    assert runner.apply_llm_filters([missing, classified], phase) == [missing]
    assert runner.llm_unclassified[phase] == {missing.canonical_id: {"test_filter": "no_abstract"}}
    assert classified.canonical_id not in runner.all_phased_papers

    runner.llm_filters["test_filter"]["keep_values"] = ["yes"]
    assert runner.apply_llm_filters([classified], phase) == [classified]
    assert runner.llm_phase_status[phase] == "completed"
    assert phase not in runner.llm_unclassified
    assert runner.all_phased_papers[classified.canonical_id].llm_filters_passed == {"test_filter": "yes"}


@pytest.mark.parametrize("llm_server", [{"response": " ... "}, {"response": None}, {}, []], indirect=True)
def test_empty_provider_answer_requires_review(config_path: Path, llm_server: str) -> None:
    runner = MultiPhaseSearchRunner(config_path, project_root=config_path.parent)
    assert runner.llm_engine is not None
    runner.llm_engine.base_url = llm_server
    phase = "phase_1_foundation"
    paper = Paper(title="Needs review", abstract="A real abstract.")

    assert runner.apply_llm_filters([paper], phase) == [paper]
    assert runner.llm_phase_status[phase] == "completed_with_errors"
    assert runner.llm_unclassified[phase][paper.canonical_id] == {"test_filter": "error"}
    assert not runner.all_phased_papers[paper.canonical_id].llm_filters_passed


def test_retry_replaces_only_the_repeated_phases_decisions(config_path: Path, llm_server: str) -> None:
    runner = MultiPhaseSearchRunner(config_path, project_root=config_path.parent)
    assert runner.llm_engine is not None
    unavailable = runner.llm_engine.base_url
    phase = "phase_1_foundation"
    paper = Paper(title="Repeated", abstract="A real abstract.")
    runner.llm_engine.base_url = llm_server
    assert runner.apply_llm_filters([paper], phase) == [paper]
    assert runner.all_phased_papers[paper.canonical_id].llm_filters_passed == {"test_filter": "yes"}

    runner.llm_engine.base_url = unavailable
    assert runner.apply_llm_filters([paper], phase) == [paper]
    assert runner.llm_unclassified[phase][paper.canonical_id] == {"test_filter": "error"}
    assert not runner.all_phased_papers[paper.canonical_id].llm_filters_passed

    runner.llm_engine.base_url = llm_server
    runner.llm_filters["test_filter"]["apply_to_phases"].append("another_phase")
    survivor = Paper(title=paper.title, abstract="Updated abstract from the other phase.")
    assert survivor.canonical_id == paper.canonical_id
    assert runner.apply_llm_filters([survivor], "another_phase") == [survivor]
    assert runner.all_phased_papers[paper.canonical_id].paper is paper
    runner.llm_filters["test_filter"]["keep_values"] = ["no"]
    assert runner.apply_llm_filters([paper], phase) == []
    retained = runner.all_phased_papers[paper.canonical_id]
    assert retained.phases_found_in == ["another_phase"]
    assert retained.discovered_in_phase == "another_phase"
    assert retained.paper is survivor
    assert retained.llm_filters_passed == {"test_filter": "yes"}
    assert phase not in runner.llm_unclassified

    # A successful retry joins after the surviving discovery. Removing that
    # discovery should then promote the retry's own metadata.
    runner.llm_filters["test_filter"]["keep_values"] = ["yes"]
    retried = Paper(title=paper.title, abstract="Revised first-phase record.")
    assert runner.apply_llm_filters([retried], phase) == [retried]
    assert retained.paper is survivor
    assert runner.apply_llm_filters([], "another_phase") == []
    assert retained.phases_found_in == [phase]
    assert retained.discovered_in_phase == phase
    assert retained.paper is retried


def test_no_llm_configuration_returns_original_list(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("project_config: {}\n", encoding="utf-8")
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    papers = [Paper(title="Paper", abstract="Text")]
    assert runner.apply_llm_filters(papers, "phase") is papers


def test_phase_overlap_calculation(config_path: Path, tmp_path: Path) -> None:
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    runner.all_phased_papers = {
        "id1": PhasedPaper(
            paper=Paper(title="Paper 1", abstract="Test"),
            discovered_in_phase="phase_1",
            phases_found_in=["phase_1", "phase_2"],
        ),
        "id2": PhasedPaper(
            paper=Paper(title="Paper 2", abstract="Test"),
            discovered_in_phase="phase_1",
        ),
        "id3": PhasedPaper(
            paper=Paper(title="Paper 3", abstract="Test"),
            discovered_in_phase="phase_2",
        ),
    }
    overlap = runner._calculate_phase_overlap()
    assert overlap["phase_1"]["phase_2"]["intersection"] == 1
    assert overlap["phase_1"]["phase_2"]["jaccard_similarity"] == pytest.approx(1 / 3)


def test_deduplication_and_phase_registry(config_path: Path, tmp_path: Path) -> None:
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    original = Paper(title="Same", abstract="First")
    duplicate = Paper(title="Same", abstract="Second")
    assert runner._deduplicate_papers([original, duplicate]) == [original]

    runner._record_phase_papers([original], "phase_1")
    runner._record_phase_papers([duplicate], "phase_2")
    runner._record_phase_papers([duplicate], "phase_2")
    phased = runner.all_phased_papers[original.canonical_id]
    assert phased.paper is original
    assert phased.phases_found_in == ["phase_1", "phase_2"]


def test_cross_phase_citation_validation(tmp_path: Path) -> None:
    config = {
        "project_config": {
            "search_phases": {
                "phase_1": {"queries": []},
                "phase_2": {"queries": [], "depends_on": ["phase_1"]},
            },
            "phase_integration": {
                "citation_validation": {
                    "enabled": True,
                    "min_cross_phase_citations": 1,
                }
            },
        }
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    foundation = Paper(title="Foundation", abstract="Base")
    later = Paper(
        title="Later",
        abstract="Follow-up",
        references=[foundation.canonical_id],
    )
    runner.all_phased_papers = {
        foundation.canonical_id: PhasedPaper(foundation, "phase_1"),
        later.canonical_id: PhasedPaper(later, "phase_2"),
    }
    result = runner.validate_cross_phase_citations()
    assert result["phase_2"]["papers_with_sufficient_citations"] == 1
    assert result["phase_2"]["citation_rate"] == 1
    assert result["phase_2"]["papers_without_sufficient_citations"] == []

    conflicting = Paper(title="Conflicting follow-up", abstract="Contradictory result")
    runner.all_phased_papers[conflicting.canonical_id] = PhasedPaper(conflicting, "phase_2")
    analysis = runner.build_cross_phase_analysis(runner.validate_cross_phase_citations())
    assert analysis["citation_validation"]["status"] == "review"
    assert (
        conflicting.canonical_id
        in analysis["citation_validation"]["results"]["phase_2"]["papers_without_sufficient_citations"]
    )
    assert "do not establish scientific support" in analysis["claim_boundary"]


def test_cross_phase_citation_validation_can_be_disabled(config_path: Path, tmp_path: Path) -> None:
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    assert runner.validate_cross_phase_citations() == {}


def test_execute_phase_with_disabled_engines_is_hermetic(tmp_path: Path) -> None:
    config = {
        "project_config": {
            "search": {
                "term": "test",
                "query": "test",
                "engines": {},
                "clear_corpus": True,
                "resume": False,
            },
            "search_phases": {
                "phase_1": {
                    "name": "Hermetic phase",
                    "queries": ["test"],
                    "engines": {},
                    "deterministic_filters": {"min_year": 2020},
                }
            },
        }
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    runner = MultiPhaseSearchRunner(
        config_path,
        project_root=tmp_path,
        output_dir=tmp_path / "results",
    )
    assert runner.execute_phase("phase_1", runner.search_phases["phase_1"]) == []
    metadata = runner.phase_metadata["phase_1"]
    assert metadata.queries_executed == ["test"]
    assert metadata.papers_discovered == 0
    assert metadata.papers_final == 0
    assert not list(tmp_path.glob("tmp*.yaml"))


def test_empty_pipeline_writes_to_injected_output(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("project_config: {}\n", encoding="utf-8")
    output_dir = tmp_path / "results"
    runner = MultiPhaseSearchRunner(config_path, output_dir=output_dir)
    runner.apply_llm_filters([Paper(title="From an earlier run")], "earlier")
    runner.run()
    assert not runner.all_phased_papers and not runner.llm_phase_status
    assert (output_dir / "combined_corpus.jsonl").read_text(encoding="utf-8") == ""
    metadata = json.loads((output_dir / "phase_metadata.json").read_text(encoding="utf-8"))
    assert metadata["total_unique_papers"] == 0
    assert metadata["phases"] == {}


def test_phase_pipeline_writes_phase_provenance(tmp_path: Path) -> None:
    config = {"project_config": {"search_phases": {"phase_1": {"name": "Empty phase", "queries": [], "engines": {}}}}}
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    output_dir = tmp_path / "results"
    runner = MultiPhaseSearchRunner(
        config_path,
        project_root=tmp_path,
        output_dir=output_dir,
    )
    runner.run(specific_phase="phase_1")
    assert (output_dir / "phase_1_corpus.jsonl").is_file()
    metadata = json.loads((output_dir / "phase_metadata.json").read_text(encoding="utf-8"))
    assert metadata["phases"]["phase_1"]["papers_final"] == 0
    manifest = json.loads((output_dir / "phase_artifact_manifest.json").read_text(encoding="utf-8"))
    assert manifest["execution_mode"] == "live"
    assert {entry["path"] for entry in manifest["artifacts"]} >= {
        "phase_1_corpus.jsonl",
        "combined_corpus.jsonl",
        "phase_metadata.json",
        "cross_phase_analysis.json",
    }
    assert all(len(entry["sha256"]) == 64 for entry in manifest["artifacts"])
    assert all(isinstance(entry["size_bytes"], int) for entry in manifest["artifacts"])
    assert all(row["producer_revision"] == "working-tree" for row in manifest["provenance"])
    analysis = json.loads((output_dir / "cross_phase_analysis.json").read_text(encoding="utf-8"))
    assert analysis["hypothesis_scoring"]["status"] == "pending_knowledge_graph"


def test_fixture_replay_writes_deterministic_phase_artifacts(tmp_path: Path) -> None:
    config = {
        "project_config": {
            "search_phases": {
                "phase_1": {"name": "Broad", "queries": ["all papers"], "engines": {}},
                "phase_2": {
                    "name": "Focused",
                    "queries": ['"focused" AND "exoplanet"'],
                    "engines": {},
                    "deterministic_filters": {"min_year": 2020},
                },
            }
        }
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    corpus_path = tmp_path / "corpus.jsonl"
    papers = [
        Paper(title="Broad exoplanet paper", abstract="A focused atmosphere study", year=2022),
        Paper(title="Older focused paper", abstract="exoplanet context", year=2019),
    ]
    Corpus(papers=papers).save(corpus_path)
    output_dir = tmp_path / "results"
    runner = MultiPhaseSearchRunner(config_path, output_dir=output_dir)

    runner.replay_fixture(corpus_path)

    metadata = json.loads((output_dir / "phase_metadata.json").read_text(encoding="utf-8"))
    assert metadata["replay_mode"] == "fixture"
    assert metadata["phases"]["phase_1"]["papers_final"] == 2
    assert metadata["phases"]["phase_2"]["papers_final"] == 1
    assert metadata["phases"]["phase_1"]["start_time"] == 0.0
    assert (output_dir / "combined_corpus.jsonl").is_file()
    assert (output_dir / "phase_2_corpus.jsonl").is_file()
    analysis_path = output_dir / "cross_phase_analysis.json"
    assert analysis_path.is_file()
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    assert analysis["phase_order"] == ["phase_1", "phase_2"]
    assert analysis["citation_validation"]["status"] == "not_configured"
    manifest = json.loads((output_dir / "phase_artifact_manifest.json").read_text(encoding="utf-8"))
    assert manifest["execution_mode"] == "fixture"
    assert manifest["phase_order"] == ["phase_1", "phase_2"]
    assert manifest["schema_version"] == "advanced-literature-review/phase-artifact-manifest/1"
    assert validate_phase_artifact_manifest(manifest, artifact_root=output_dir) == []
    assert [
        (entry["path"], entry["phases"], entry["paper_count"])
        for entry in manifest["artifacts"]
        if "paper_count" in entry
    ] == [
        ("phase_1_corpus.jsonl", ["phase_1"], 2),
        ("phase_2_corpus.jsonl", ["phase_2"], 1),
        ("combined_corpus.jsonl", ["phase_1", "phase_2"], 2),
    ]
    assert [
        (row["phase"], row["source"]) for row in manifest["provenance"] if row["artifact"] == "combined_corpus.jsonl"
    ] == [("phase_1", "fixture"), ("phase_2", "fixture")]
    assert all(len(entry["sha256"]) == 64 for entry in manifest["artifacts"])


def test_unknown_phase_fails_before_network(config_path: Path, tmp_path: Path) -> None:
    runner = MultiPhaseSearchRunner(config_path, output_dir=tmp_path / "output")
    with pytest.raises(ValueError, match="Phase 'missing' not found"):
        runner.run(specific_phase="missing")


def test_thin_cli_runs_from_outside_project(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parent.parent
    config_path = tmp_path / "config.yaml"
    config_path.write_text("project_config: {}\n", encoding="utf-8")
    output_dir = tmp_path / "cli-output"
    completed = subprocess.run(
        [
            sys.executable,
            str(project_root / "scripts" / "01_multi_phase_search.py"),
            "--config-path",
            str(config_path),
            "--output-dir",
            str(output_dir),
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    assert (output_dir / "phase_metadata.json").is_file()
    manifest = json.loads((output_dir / "phase_artifact_manifest.json").read_text(encoding="utf-8"))
    assert manifest["execution_mode"] == "fixture"
