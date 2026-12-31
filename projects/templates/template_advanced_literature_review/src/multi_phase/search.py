"""Advanced Multi-Phase Literature Search with LLM Filtering.

Executes a multi-phase search strategy where each phase can build on
previous phases, apply both deterministic and LLM-based filters, and
maintain detailed phase metadata for analysis.

Usage:
    python 01_multi_phase_search.py [--config-path manuscript/config.yaml]
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from config_loader import _load_yaml
from literature.corpus import Corpus
from literature.models import Paper
from literature.search_runner import run_literature_search
from multi_phase.contracts import (
    _build_phase_artifact_manifest,
    build_cross_phase_conflict_report,
    validate_phase_artifact_manifest,
    validate_phase_boundaries,
)
from multi_phase.llm_filter import LLMFilterEngine
from multi_phase.models import PhasedPaper, PhaseMetadata

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PHASE_ARTIFACT_MANIFEST_SCHEMA = "advanced-literature-review/phase-artifact-manifest/1"
CROSS_PHASE_ANALYSIS_SCHEMA = "advanced-literature-review/cross-phase-analysis/1"

logger = logging.getLogger(__name__)


class MultiPhaseSearchRunner:
    """Main runner for multi-phase literature search."""

    def __init__(
        self,
        config_path: Path,
        *,
        project_root: Path = PROJECT_ROOT,
        output_dir: Path | None = None,
        config_source_bytes: bytes | None = None,
    ):
        """Initialize the multi-phase search runner from a config file.

        Args:
            config_path: Path to the YAML configuration file.
            project_root: Root directory of the project.
            output_dir: Directory for output data; defaults to
                ``project_root / "output" / "data"``.
        """
        self.config_path = config_path
        self.project_root = project_root.resolve()
        self.output_dir = output_dir.resolve() if output_dir is not None else self.project_root / "output" / "data"
        self.config = _load_yaml(config_path, source_bytes=config_source_bytes)
        self.project_config = self.config.get("project_config", {})
        self.search_phases: dict[str, Any] = self.project_config.get("search_phases", {})
        self.llm_filters: dict[str, Any] = self.project_config.get("llm_filters", {})
        self.llm_phase_status: dict[str, str] = {}
        self.llm_unclassified: dict[str, dict[str, dict[str, str]]] = {}
        self._phase_passes: dict[str, dict[str, dict[str, str]]] = {}
        self._phase_papers: dict[str, dict[str, Paper]] = {}

        self.phase_metadata: dict[str, PhaseMetadata] = {}
        self.all_phased_papers: dict[str, PhasedPaper] = {}

        # Initialize LLM filter engine if filters are configured
        self.llm_engine: LLMFilterEngine | None = None
        if self.llm_filters:
            llm_config = self.project_config.get("llm_extraction", {})
            self.llm_engine = LLMFilterEngine(llm_config)

    def apply_deterministic_filters(self, papers: list[Paper], filters: dict[str, Any]) -> list[Paper]:
        """Apply deterministic filters to a list of papers."""
        filtered = list(papers)

        if "min_year" in filters:
            min_year = filters["min_year"]
            filtered = [p for p in filtered if p.year is None or p.year >= min_year]

        if "max_year" in filters:
            max_year = filters["max_year"]
            filtered = [p for p in filtered if p.year is None or p.year <= max_year]

        if "min_citation_count" in filters:
            min_citations = filters["min_citation_count"]
            filtered = [p for p in filtered if p.citation_count is None or p.citation_count >= min_citations]

        if "venue_patterns" in filters:
            venue_patterns = [p.lower() for p in filters["venue_patterns"]]

            def matches_venue(paper: Paper) -> bool:
                """Return True if the paper's venue matches any allowed pattern."""
                if not paper.venue:
                    return True  # No venue = keep (don't penalize missing data)
                venue_lower = paper.venue.lower()
                return any(pat in venue_lower for pat in venue_patterns)

            filtered = [p for p in filtered if matches_venue(p)]

        return filtered

    def _reset_run(self) -> None:
        """Keep live searches and deterministic replays independent on a reused runner."""
        self.phase_metadata.clear()
        self.all_phased_papers.clear()
        self.llm_unclassified.clear()
        self.llm_phase_status.clear()
        self._phase_passes.clear()
        self._phase_papers.clear()

    def _reset_filter_phase(self, phase_id: str) -> None:
        """Discard a previous attempt without losing any other phase's classifications."""
        self.llm_unclassified.pop(phase_id, None)
        self._phase_passes[phase_id] = {}
        for canonical_id in self._phase_papers.pop(phase_id, {}):
            record = self.all_phased_papers[canonical_id]
            record.phases_found_in.remove(phase_id)
            if not record.phases_found_in:
                del self.all_phased_papers[canonical_id]
                continue
            record.discovered_in_phase = record.phases_found_in[0]
            record.paper = self._phase_papers[record.discovered_in_phase][canonical_id]
            record.llm_filters_passed.clear()
            for other in record.phases_found_in:
                record.llm_filters_passed.update(self._phase_passes.get(other, {}).get(canonical_id, {}))

    def apply_llm_filters(self, papers: list[Paper], phase_id: str) -> list[Paper]:
        """Record retained papers, including unclassified cases that need review."""
        self._reset_filter_phase(phase_id)
        if not self.llm_engine or not self.llm_filters:
            self.llm_phase_status[phase_id] = "skipped_provider_unavailable" if self.llm_filters else "not_configured"
            self._record_phase_papers(papers, phase_id)
            return papers

        filtered = []
        try:
            from tqdm import tqdm
        except ImportError:
            iterator = papers
        else:
            iterator = tqdm(papers, desc=f"LLM filtering {phase_id}")

        unresolved_count = 0
        applied_count = 0
        for paper in iterator:
            keep_paper = True
            llm_results: dict[str, str] = {}
            unresolved: dict[str, str] = {}

            for filter_id, filter_config in self.llm_filters.items():
                if phase_id not in filter_config.get("apply_to_phases", []):
                    continue

                result = self.llm_engine.apply_filter(paper, filter_config)
                applied_count += 1
                if result in {"error", "no_abstract"}:
                    unresolved[filter_id] = result
                    unresolved_count += 1
                    continue

                llm_results[filter_id] = result
                keep_values = filter_config.get("keep_values", [])
                keep_categories = filter_config.get("keep_categories", [])

                if keep_values and result not in keep_values:
                    keep_paper = False
                    break

                if keep_categories and result not in keep_categories:
                    keep_paper = False
                    break

            if keep_paper:
                filtered.append(paper)
                canonical_id = paper.canonical_id
                if unresolved:
                    self.llm_unclassified.setdefault(phase_id, {})[canonical_id] = unresolved
                self._record_phase_papers([paper], phase_id)
                if llm_results:
                    self._phase_passes[phase_id][canonical_id] = llm_results
                    self.all_phased_papers[canonical_id].llm_filters_passed.update(llm_results)

        if unresolved_count:
            logger.warning("Phase %s had %d unclassified filter results", phase_id, unresolved_count)
        self.llm_phase_status[phase_id] = (
            "completed_with_errors" if unresolved_count else ("completed" if applied_count else "not_applicable")
        )
        return filtered

    @staticmethod
    def _deduplicate_papers(papers: list[Paper]) -> list[Paper]:
        """Return the first record for each canonical paper identifier."""
        seen_ids: set[str] = set()
        unique_papers: list[Paper] = []
        for paper in papers:
            canonical_id = paper.canonical_id
            if canonical_id not in seen_ids:
                seen_ids.add(canonical_id)
                unique_papers.append(paper)
        return unique_papers

    def _record_phase_papers(self, papers: list[Paper], phase_id: str) -> None:
        """Merge retained papers into the cross-phase provenance registry."""
        observed = self._phase_papers.setdefault(phase_id, {})
        for paper in papers:
            canonical_id = paper.canonical_id
            observed.setdefault(canonical_id, paper)
            if canonical_id not in self.all_phased_papers:
                self.all_phased_papers[canonical_id] = PhasedPaper(
                    paper=paper,
                    discovered_in_phase=phase_id,
                )
                continue
            phases = self.all_phased_papers[canonical_id].phases_found_in
            if phase_id not in phases:
                phases.append(phase_id)

    def execute_phase(self, phase_id: str, phase_config: dict[str, Any]) -> list[Paper]:
        """Execute a single search phase using the existing search infrastructure."""
        logger.info(f"=== Starting phase: {phase_id} ===")

        metadata = PhaseMetadata(
            phase_id=phase_id,
            name=phase_config.get("name", phase_id),
            description=phase_config.get("description", ""),
            start_time=time.time(),
            depends_on=phase_config.get("depends_on", []),
        )

        queries = phase_config.get("queries", [])
        max_results_per_query = phase_config.get("max_results_per_query", 500)
        engines_config = phase_config.get("engines", {})

        metadata.queries_executed = queries

        all_papers: list[Paper] = []

        import argparse

        # Execute each query using the existing search runner
        for i, query in enumerate(queries):
            logger.info(f"Phase {phase_id} query {i + 1}/{len(queries)}: {query}")

            # Create a temporary config with this query to prevent override
            import copy
            import tempfile

            temp_config = copy.deepcopy(self.config)
            temp_config["project_config"]["search"]["query"] = query
            temp_config["project_config"]["search"]["max_results"] = max_results_per_query
            temp_config["project_config"]["search"]["engines"] = engines_config

            with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False, dir=str(self.project_root)) as f:
                yaml.dump(temp_config, f)
                temp_config_path = Path(f.name)

            try:
                phase_output_dir = self.output_dir / "queries" / phase_id / str(i)

                args = argparse.Namespace(
                    config=str(temp_config_path),
                    query=query,
                    max_results=max_results_per_query,
                    start_year=None,
                    resume=False,
                    clear_corpus=True,
                    output_dir=str(phase_output_dir),
                    skip_arxiv=not engines_config.get("arxiv", False),
                    skip_s2=not engines_config.get("semantic_scholar", False),
                    skip_openalex=not engines_config.get("openalex", False),
                    skip_crossref=not engines_config.get("crossref", False),
                    skip_pubmed=not engines_config.get("pubmed", False),
                    skip_sovietrxiv=not engines_config.get("sovietrxiv", False),
                    skip_chinarxiv=not engines_config.get("chinarxiv", False),
                    skip_europepmc=not engines_config.get("europepmc", False),
                    skip_biorxiv=not engines_config.get("biorxiv", False),
                )

                corpus_path = run_literature_search(args, project_root=self.project_root)
                if corpus_path.exists():
                    query_corpus = Corpus.load(corpus_path)
                    all_papers.extend(query_corpus.papers)
                    logger.info(f"  Query {i + 1}: {len(query_corpus.papers)} papers")
                else:
                    logger.warning(f"  Query {i + 1}: No results file created")
            except (
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
                yaml.YAMLError,
            ) as exc:
                logger.error("  Query %d failed: %s", i + 1, exc)
            finally:
                if temp_config_path.exists():
                    temp_config_path.unlink()

        # Deduplicate within phase
        unique_papers = self._deduplicate_papers(all_papers)

        metadata.papers_discovered = len(unique_papers)
        logger.info(f"Phase {phase_id}: {len(unique_papers)} unique papers discovered")

        # Apply deterministic filters
        deterministic_filters = phase_config.get("deterministic_filters", {})
        if deterministic_filters:
            filtered_papers = self.apply_deterministic_filters(unique_papers, deterministic_filters)
            metadata.deterministic_filters_applied = deterministic_filters
            metadata.papers_after_deterministic_filters = len(filtered_papers)
            logger.info(f"Phase {phase_id}: {len(filtered_papers)} papers after deterministic filters")
        else:
            filtered_papers = unique_papers
            metadata.papers_after_deterministic_filters = len(filtered_papers)

        # Apply LLM filters
        llm_filtered_papers = self.apply_llm_filters(filtered_papers, phase_id)
        metadata.papers_after_llm_filters = len(llm_filtered_papers)
        metadata.llm_filter_status = self.llm_phase_status.get(phase_id, "not_configured")

        metadata.papers_final = len(llm_filtered_papers)
        metadata.end_time = time.time()
        self.phase_metadata[phase_id] = metadata

        logger.info(
            f"Phase {phase_id} completed: {len(llm_filtered_papers)} final papers "
            f"({metadata.end_time - metadata.start_time:.1f}s)"
        )
        return llm_filtered_papers

    def validate_cross_phase_citations(self) -> dict[str, Any]:
        """Validate citation relationships between phases."""
        validation_config = self.project_config.get("phase_integration", {}).get("citation_validation", {})
        if not validation_config.get("enabled", False):
            return {}

        min_citations = validation_config.get("min_cross_phase_citations", 2)

        phase_papers: dict[str, set[str]] = {}
        for cid, phased in self.all_phased_papers.items():
            for phase_id in phased.phases_found_in:
                if phase_id not in phase_papers:
                    phase_papers[phase_id] = set()
                phase_papers[phase_id].add(cid)

        validation_results: dict[str, Any] = {}

        for phase_id in self.search_phases:
            if phase_id not in phase_papers:
                continue

            phase_config = self.search_phases[phase_id]
            depends_on = phase_config.get("depends_on", [])

            if not depends_on:
                continue

            citing_papers = 0
            total_papers = len(phase_papers[phase_id])
            papers_without_sufficient_citations: list[str] = []

            for cid in phase_papers[phase_id]:
                paper = self.all_phased_papers[cid].paper
                citations_found = 0
                for dep_phase in depends_on:
                    if dep_phase in phase_papers:
                        for ref_id in paper.references:
                            if ref_id in phase_papers[dep_phase]:
                                citations_found += 1

                if citations_found >= min_citations:
                    citing_papers += 1
                else:
                    papers_without_sufficient_citations.append(cid)

            validation_results[phase_id] = {
                "total_papers": total_papers,
                "papers_with_sufficient_citations": citing_papers,
                "papers_without_sufficient_citations": sorted(papers_without_sufficient_citations),
                "citation_rate": citing_papers / total_papers if total_papers > 0 else 0,
                "min_required_citations": min_citations,
                "depends_on": depends_on,
            }

        return validation_results

    def build_cross_phase_analysis(self, citation_validation: dict[str, Any]) -> dict[str, Any]:
        """Build deterministic cross-phase evidence without overstating causality.

        The search stage can establish corpus membership, overlap, and configured
        citation relationships. It cannot establish that a hypothesis is true;
        claim-level scoring belongs to the knowledge-graph stage. Keeping that
        boundary explicit prevents a citation-structure diagnostic from being
        rendered as scientific support.
        """
        phase_ids = list(self.phase_metadata) or list(self.search_phases)
        phase_membership = {
            phase_id: {
                "paper_count": sum(
                    1 for phased in self.all_phased_papers.values() if phase_id in phased.phases_found_in
                ),
                "paper_ids": sorted(
                    cid for cid, phased in self.all_phased_papers.items() if phase_id in phased.phases_found_in
                ),
            }
            for phase_id in phase_ids
        }
        configured = bool(citation_validation)
        citation_status = "not_configured"
        if configured:
            citation_status = (
                "pass"
                if all(result["papers_without_sufficient_citations"] == [] for result in citation_validation.values())
                else "review"
            )
        configured_assertions = self.project_config.get("cross_phase_assertions")
        conflict_validation = build_cross_phase_conflict_report(configured_assertions, phase_ids)
        return {
            "schema_version": CROSS_PHASE_ANALYSIS_SCHEMA,
            "analysis_scope": [
                "phase membership",
                "cross-phase overlap",
                "configured citation sufficiency",
            ],
            "claim_boundary": (
                "Citation structure and phase overlap are provenance diagnostics; "
                "they do not establish scientific support, replication, or causality."
            ),
            "phase_order": phase_ids,
            "phase_membership": phase_membership,
            "phase_overlap": self._calculate_phase_overlap(),
            "citation_validation": {
                "status": citation_status,
                "results": citation_validation,
            },
            "conflict_validation": conflict_validation,
            "hypothesis_scoring": {
                "status": "pending_knowledge_graph",
                "artifact": "hypothesis_scores.json",
                "claim_boundary": (
                    "The knowledge-graph stage may attach configured hypothesis "
                    "scores after assertion extraction; no score is inferred here."
                ),
            },
        }

    def _calculate_phase_overlap(self) -> dict[str, Any]:
        """Calculate overlap statistics between phases."""
        phase_sets: dict[str, set[str]] = {}
        for cid, phased in self.all_phased_papers.items():
            for phase_id in phased.phases_found_in:
                if phase_id not in phase_sets:
                    phase_sets[phase_id] = set()
                phase_sets[phase_id].add(cid)

        overlap_matrix: dict[str, Any] = {}
        for phase1 in phase_sets:
            overlap_matrix[phase1] = {}
            for phase2 in phase_sets:
                if phase1 != phase2:
                    intersection = len(phase_sets[phase1] & phase_sets[phase2])
                    union = len(phase_sets[phase1] | phase_sets[phase2])
                    jaccard = intersection / union if union > 0 else 0
                    overlap_matrix[phase1][phase2] = {
                        "intersection": intersection,
                        "jaccard_similarity": jaccard,
                    }

        return overlap_matrix

    def validate_phase_configuration(self) -> dict[str, Any]:
        """Validate phase IDs, dependency order, queries, and year bounds."""
        phase_ids = list(self.search_phases)
        known = set(phase_ids)
        issues: list[dict[str, str]] = []
        for index, (phase_id, raw_config) in enumerate(self.search_phases.items()):
            config = raw_config if isinstance(raw_config, dict) else {}
            if "queries" not in config:
                issues.append({"phase": phase_id, "code": "missing_queries", "message": "phase has no queries"})
            dependencies = config.get("depends_on", [])
            if not isinstance(dependencies, list):
                dependencies = [dependencies]
            for dependency in dependencies:
                if dependency not in known:
                    issues.append(
                        {
                            "phase": phase_id,
                            "code": "unknown_dependency",
                            "message": f"depends_on references unknown phase {dependency!r}",
                        }
                    )
                elif dependency == phase_id:
                    issues.append(
                        {"phase": phase_id, "code": "self_dependency", "message": "phase cannot depend on itself"}
                    )
                elif phase_ids.index(dependency) >= index:
                    issues.append(
                        {
                            "phase": phase_id,
                            "code": "dependency_order",
                            "message": f"dependency {dependency!r} must be declared before this phase",
                        }
                    )
        issues.extend(validate_phase_boundaries(self.search_phases))
        return {
            "schema_version": "advanced-literature-review/phase-validation/1",
            "status": "pass" if not issues else "fail",
            "phase_order": phase_ids,
            "issues": issues,
        }

    def _ensure_valid_phase_configuration(self) -> dict[str, Any]:
        """Return the phase validation report or fail before any search work."""
        report = self.validate_phase_configuration()
        if report["status"] != "pass":
            raise ValueError(f"Invalid phase configuration: {report['issues']}")
        return report

    def _write_phase_artifact_manifest(
        self,
        output_dir: Path,
        *,
        phase_ids: list[str],
        execution_mode: str,
    ) -> None:
        """Record which phases contributed to every phase-level artifact."""
        manifest = _build_phase_artifact_manifest(
            output_dir,
            phase_ids=phase_ids,
            execution_mode=execution_mode,
            phased_papers=self.all_phased_papers,
            schema_version=PHASE_ARTIFACT_MANIFEST_SCHEMA,
        )
        manifest_issues = validate_phase_artifact_manifest(manifest, artifact_root=output_dir)
        if manifest_issues:
            raise ValueError(f"Invalid phase artifact manifest: {manifest_issues}")
        (output_dir / "phase_artifact_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )

    def _live_phase_metadata(self) -> dict[str, dict[str, Any]]:
        """Include unresolved decisions only in the live phase that produced them."""
        phases = {pid: asdict(meta) for pid, meta in self.phase_metadata.items()}
        for phase_id, record in phases.items():
            if phase_id in self.llm_unclassified:
                record["llm_unclassified"] = self.llm_unclassified[phase_id]
        return phases

    def run(self, specific_phase: str | None = None) -> None:
        """Run the multi-phase search pipeline."""
        phase_validation = self._ensure_valid_phase_configuration()
        if specific_phase:
            if specific_phase not in self.search_phases:
                raise ValueError(f"Phase '{specific_phase}' not found in configuration")
            phases_to_run = [specific_phase]
        else:
            phases_to_run = list(self.search_phases.keys())

        self._reset_run()
        # Execute phases in order
        for phase_id in phases_to_run:
            phase_config = self.search_phases[phase_id]
            self.execute_phase(phase_id, phase_config)

        # Validate cross-phase relationships
        citation_validation = self.validate_cross_phase_citations()
        cross_phase_analysis = self.build_cross_phase_analysis(citation_validation)

        # Save phase-specific corpora
        output_dir = self.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)

        for phase_id in phases_to_run:
            phase_papers = [
                phased.paper for phased in self.all_phased_papers.values() if phase_id in phased.phases_found_in
            ]
            phase_corpus = Corpus(papers=phase_papers)
            phase_path = output_dir / f"{phase_id}_corpus.jsonl"
            phase_corpus.save(phase_path)
            logger.info(f"Saved {len(phase_papers)} papers to {phase_path}")

        # Save combined corpus
        all_paper_list = [phased.paper for phased in self.all_phased_papers.values()]
        combined_corpus = Corpus(papers=all_paper_list)
        combined_path = output_dir / "combined_corpus.jsonl"
        combined_corpus.save(combined_path)
        logger.info(f"Saved {len(all_paper_list)} total papers to {combined_path}")

        # Save phase metadata
        metadata_summary = {
            "phase_validation": phase_validation,
            "phases": self._live_phase_metadata(),
            "citation_validation": citation_validation,
            "conflict_validation": cross_phase_analysis["conflict_validation"],
            "total_papers": len(all_paper_list),
            "total_unique_papers": len(self.all_phased_papers),
            "phase_overlap": self._calculate_phase_overlap(),
        }

        metadata_path = output_dir / "phase_metadata.json"
        with open(metadata_path, "w") as f:
            json.dump(metadata_summary, f, indent=2)
        (output_dir / "phase_validation_report.json").write_text(
            json.dumps(phase_validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        (output_dir / "cross_phase_analysis.json").write_text(
            json.dumps(cross_phase_analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        self._write_phase_artifact_manifest(output_dir, phase_ids=phases_to_run, execution_mode="live")
        logger.info(f"Saved phase metadata to {metadata_path}")

        # Print summary
        print("\n=== Multi-Phase Search Summary ===")
        for phase_id, meta in self.phase_metadata.items():
            print(
                f"  {phase_id}: {meta.papers_discovered} discovered → "
                f"{meta.papers_after_deterministic_filters} after deterministic → "
                f"{meta.papers_final} final"
            )
        print(f"  Total unique papers: {len(all_paper_list)}")
        print(f"  Combined corpus: {combined_path}")

    def replay_fixture(self, corpus_path: Path, specific_phase: str | None = None) -> None:
        """Build phase artifacts from the committed corpus without network access.

        The public exemplar keeps a deterministic corpus snapshot so the normal
        pipeline can exercise phase-aware provenance without depending on live
        providers.  Phase one is the broad control set; later phases retain
        papers whose title or abstract contains at least one configured query
        term.  The replay intentionally records zeroed timing fields so the
        resulting artifacts are stable across runs.
        """
        phase_validation = self._ensure_valid_phase_configuration()
        corpus = Corpus.load(corpus_path)
        self._reset_run()

        if specific_phase is not None and specific_phase not in self.search_phases:
            raise ValueError(f"Phase '{specific_phase}' not found in configuration")
        phases = [
            (phase_id, phase_config)
            for phase_id, phase_config in self.search_phases.items()
            if specific_phase is None or phase_id == specific_phase
        ]
        for index, (phase_id, phase_config) in enumerate(phases):
            queries = [str(query) for query in phase_config.get("queries", [])]
            if index == 0:
                selected = list(corpus.papers)
            else:
                terms = _fixture_terms(queries)
                selected = [
                    paper
                    for paper in corpus.papers
                    if any(term in f"{paper.title} {paper.abstract}".lower() for term in terms)
                ]
                if not selected:
                    # An empty phase is valid, but keeping the phase metadata
                    # explicit makes downstream variable extraction complete.
                    selected = []

            filtered = self.apply_deterministic_filters(selected, phase_config.get("deterministic_filters", {}))
            self._record_phase_papers(filtered, phase_id)
            self.phase_metadata[phase_id] = PhaseMetadata(
                phase_id=phase_id,
                name=phase_config.get("name", phase_id),
                description=phase_config.get("description", ""),
                start_time=0.0,
                end_time=0.0,
                queries_executed=queries,
                papers_discovered=len(selected),
                papers_after_deterministic_filters=len(filtered),
                papers_after_llm_filters=len(filtered),
                papers_final=len(filtered),
                deterministic_filters_applied=phase_config.get("deterministic_filters", {}),
                llm_filter_status="skipped_fixture_replay",
                depends_on=phase_config.get("depends_on", []),
            )

        output_dir = self.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        phase_sets = {
            phase_id: [phased.paper for phased in self.all_phased_papers.values() if phase_id in phased.phases_found_in]
            for phase_id in self.phase_metadata
        }
        for phase_id, papers in phase_sets.items():
            Corpus(papers=papers).save(output_dir / f"{phase_id}_corpus.jsonl")

        combined = [phased.paper for phased in self.all_phased_papers.values()]
        Corpus(papers=combined).save(output_dir / "combined_corpus.jsonl")
        citation_validation = self.validate_cross_phase_citations()
        cross_phase_analysis = self.build_cross_phase_analysis(citation_validation)
        metadata_summary = {
            "replay_mode": "fixture",
            "source_corpus": corpus_path.name,
            "phase_validation": phase_validation,
            "phases": {phase_id: asdict(meta) for phase_id, meta in self.phase_metadata.items()},
            "citation_validation": citation_validation,
            "conflict_validation": cross_phase_analysis["conflict_validation"],
            "total_papers": len(combined),
            "total_unique_papers": len(self.all_phased_papers),
            "phase_overlap": self._calculate_phase_overlap(),
        }
        (output_dir / "phase_metadata.json").write_text(
            json.dumps(metadata_summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        (output_dir / "phase_validation_report.json").write_text(
            json.dumps(phase_validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        (output_dir / "cross_phase_analysis.json").write_text(
            json.dumps(cross_phase_analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        self._write_phase_artifact_manifest(output_dir, phase_ids=list(self.phase_metadata), execution_mode="fixture")


def _fixture_terms(queries: list[str]) -> list[str]:
    """Extract stable, meaningful terms from configured fixture queries."""
    stop_words = {
        "and",
        "or",
        "the",
        "with",
        "from",
        "into",
        "data",
        "study",
        "studies",
        "paper",
        "papers",
    }
    terms: set[str] = set()
    for query in queries:
        normalized = query.lower().replace('"', " ").replace("(", " ").replace(")", " ")
        for token in normalized.split():
            token = token.strip(".,:;[]{}")
            if len(token) >= 4 and token not in stop_words:
                terms.add(token)
    return sorted(terms)


def main() -> None:  # pragma: no cover - exercised through the thin CLI script
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Multi-phase literature search")
    parser.add_argument(
        "--config-path",
        type=Path,
        default=PROJECT_ROOT / "manuscript" / "config.yaml",
        help="Path to configuration file",
    )
    parser.add_argument("--phase", type=str, help="Run only a specific phase")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "output" / "data",
        help="Output directory for results",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Opt into live retrieval; the default replays the committed offline fixture",
    )
    parser.add_argument(
        "--fixture-corpus",
        type=Path,
        default=PROJECT_ROOT / "output" / "data" / "corpus.jsonl",
        help="Fixture corpus used by the offline default",
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    runner = MultiPhaseSearchRunner(args.config_path, output_dir=args.output_dir)
    if args.live:
        runner.run(specific_phase=args.phase)
    else:
        if not args.fixture_corpus.is_file():
            parser.error(f"offline fixture corpus not found: {args.fixture_corpus}")
        runner.replay_fixture(args.fixture_corpus, specific_phase=args.phase)


if __name__ == "__main__":
    main()
