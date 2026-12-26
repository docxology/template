# Reporting Package

Auxiliary original ZIP import uses the existing Source-native whole-transport
8 GiB ceiling separately from the unchanged 64 MiB compressed archive and
individual-file limits and the 10,000-member auxiliary census. It preflights
physical disk reserve, decodes one bounded member at a time, and verifies exact
copied bytes. Both the matrix collector and the distinct ARL readback use this
same importer, and the matrix accumulates actual decoded bytes and member counts
across its cells before the next import, retaining the whole 200,000-member ceiling. The shared graph collector preserves exact sized bindings,
Source exclusion, member and byte totals, and the original finite reader clock.
Byte transport grants no process, provider, model, aggregate or release authority;
the full consumer still validates every original and capability projection.

Artifact graphs nominate only the exact `path`/`sha256` binding, its `bytes`
variant, and the native raster variant with `width_px`, `height_px` and `variance`.
Additional fields describe owner-specific DATA rather than granting Root path
coordinates. Native candidate packing still includes the authenticated native
custodian's complete census and every readiness snapshot consumed by the same
passing reader. Its original absolute-in-Root and parent-relative `payload-*`
normalization remain unchanged. Graphs accept general JSON values, including
arrays, while rejecting duplicate fields at every depth. Semantic object readers
continue to require a JSON object.

`native_auxiliary_print_custody.py` separates the fixed audited live print
producer from completed originals. Tool events come directly from the actual
ToolAPI; only the genuine supervisor return or live same-run collector mints
an original. Keep `require_native_operation`, full-native classes, provider
guards, and all existing operation clocks unchanged.

## Purpose

Reporting converts pipeline, test, validation, evidence, and release-readiness
facts into human and machine-readable artifacts. Reports should summarize real
local evidence; they must not present missing, stale, or optional network state
as verified success.

## Map

| Area | Files | Role |
| --- | --- | --- |
| Pipeline reports | `pipeline_report_model.py`, `pipeline_io.py`, `pipeline_markdown.py`, `pipeline_html.py` | Structured per-run stage reports; validation JSON and Markdown share one `SOURCE_DATE_EPOCH`-aware timestamp. |
| Multi-project summaries | `multi_project_reporter.py`, `multi_project_report.py` | Original expected selections and matching typed outcomes drive terminal and runtime summaries; aggregate artifacts stay in ignored `output/multi_project_summary/`. |
| Executive reports | `_executive_models.py`, `_executive_collectors.py`, `_executive_analysis.py`, `_executive_health.py`, `_executive_renderers.py`, `_executive_report_formats.py`, `_dashboard_*`, `_csv_*` | Metrics, summaries, dashboard, CSV, HTML, image, and markdown report generation. |
| Receipt currency | `receipt_currency.py` | `collect` samples first-parent commits, materializes each commit's own tree in a scratch directory, and compares the committed `rendered_provenance.json` config digest against the digest that tree produces. A commit is `STALE` when the two differ; `SKIP`/`UNAVAILABLE` never reads as clean. The CLI stays in `scripts/audit/receipt_currency.py`. |
| Evidence classes | `evidence_class.py` | `class_binding` binds scope-owned requirements to their source, deliverable and shared stage digests; repository-spanning and unknown kinds retain the full repository fingerprint. An unavailable scope closure raises `ClassUnavailable` rather than widening admission. `hosted_required` identifies classes whose host observations cannot be regenerated locally. |
| Sharded cell selection | `native_cell_selection.py` | `cell_artifact_names` assigns one declared native cell its primary/shard artifact names. `cell_selection` admits exactly one public exemplar; only `union_selection` may assert that the joined cells cover the public roster exactly once, with no duplicate or extra scope. |
| Evidence/release | `evidence_graph.py`, `release_readiness.py` | Local evidence graph and no-network release-readiness dashboard. `evidence_graph.py` graphs this repo's own `pipeline.yaml` stage DAG (producer/consumer/validator/artifact/claim) — a structurally-similar-but-different-domain analog to `projects/templates/template_literature_meta_analysis/src/reproducibility/`'s paper-content workflow graphs; cross-reference only, the two are not merged. |
| Error/test helpers | `error_aggregator.py`, `suite_runner.py`, `pipeline_test_runner.py`, `project_verifier.py`, `pytest_output_parser.py` | Test orchestration and failure aggregation. `project_verifier.py` owns the nonce-bound receipt, confined argv, timeout, real-count, and independent coverage contract for explicitly declared single-project verifiers. |
| Coverage parsing | `coverage_json_parser.py` | `parse_coverage_json` reads pytest-cov `coverage.json` into per-file and overall coverage stats. |
| Coverage analysis | `coverage_analysis.py` | `format_coverage_status`, `analyze_coverage_gaps`, and `format_failure_suggestions` render coverage against thresholds and derive gap and failure hints. |
| Test summary builder | `report_builder.py` | `discover_active_projects` returns `ProjectInfo.qualified_name` (so `templates/<name>` does not collide with a flat sibling) and `generate_summary_report` aggregates infrastructure and project suite results into one weighted summary structure. |
| Test result loaders | `result_loaders.py` | `load_test_results` and `load_infrastructure_results` read runner JSON into the `InfraResults` shape. |
| Stage 01 reporting | `pipeline_test_reporting.py` | `report_results` and `report_infra_only_results` log the Stage 01 test-execution summary in human-readable form. |
| Executive output layout | `executive_outputs.py` | `organize_executive_summary` and `ExecutiveOutputOptions` sort `output/executive_summary` files by type via `OutputOrganizer`. |
| HTML templates | `html_templates.py` | `shared_css`, `get_base_html_template`, `render_summary_cards`, and `render_table` supply the shared design-token/dark-mode CSS and reusable report HTML. |
| Log summaries | `log_analysis.py` | `generate_log_summary` tallies log-level counts and error/warning samples into a human-readable log report. |
| Run lessons | `run_lessons.py` | `collect_run_lessons` and `write_run_lessons` capture per-run pipeline lessons (`RunLesson`) to JSONL, Markdown, and next-run context files. |
| Interactive dashboards | `interactive_dashboard.py`, `_interactive_models.py`, `_interactive_html.py` | `InteractiveDashboard` builder API, the `Panel`/`Control`/`Invariant` data types, and page assembly for self-contained Plotly dashboards. See [Interactive simulation dashboard](#interactive-simulation-dashboard-interactive_dashboardpy). |
| Output organization | `output_organizer.py`, `output_statistics.py`, `page_grid.py`, `page_rendering.py` | Final report file layout and page grids. `output_statistics.py` consumes the artifact layer's complete stable inventory rather than raw disk state. Public exemplars use `stable-shippable-output-v1`; explicitly resolved non-template projects may use `stable-local-output-v1`. Dynamic categories and root bundles are retained; Stage 5 declares `stage5-delivery-mirror` scope and writes byte-identical source/copy receipts. |

## Interactive simulation dashboard (`interactive_dashboard.py`)

Project-agnostic builder for a single self-contained HTML page with Plotly
panels, live controls, invariants, and reproducibility metadata. The package is
split three ways: `_interactive_models.py` holds the `Panel`, `Control`, and
`Invariant` dataclasses; `_interactive_html.py` assembles the page
(`render_interactive_dashboard_html`, `PLOTLY_CDN`); `interactive_dashboard.py`
exposes the `InteractiveDashboard` builder API.

- Construct with `InteractiveDashboard(title, subtitle, project_name, repo_root)`.
- Feed data with `set_payload`, `set_hyperparameters`, `set_meta`, `add_table`,
  `add_note`; the chained setters return `self`.
- Add views with `add_panel(Panel(...))` and controls with `add_slider`,
  `add_dropdown`, `add_toggle`, or the generic `add_control`.
- Declare checks with `add_invariant(Invariant(name, actual, expected, tol))`;
  `evaluate_invariants()` scores them and `render_invariants_text()` /
  `render_summary_text()` render the plaintext companions.
- `write(html_path, json_path=None, txt_path=None, invariants_path=None)`
  writes the artefacts and returns a dict of artefact name → resolved `Path`.
- HTML, JSON, and text use the shared build timestamp. Set
  `SOURCE_DATE_EPOCH` explicitly or enable deterministic mode to use the
  supplied repository’s Git commit. Ordinary live builds use UTC wall time.

Boundaries: the builder does not run a simulation — callers pass in already
computed payloads. Invariant results are recorded as evaluated, never forced to
pass. The page embeds its own payload plus git revision and dirty state, so the
HTML stays self-contained and the run is traceable.

## Boundaries

- Reports consume existing artifacts; they do not run project analysis.
- Local readiness is not publication readiness. Network deposits, DOI state, and
  public endpoints need explicit publishing checks.
- Avoid hard-coded project rosters; use public scope helpers or generated docs.
- Keep charts deterministic and compact. Put metric definitions in source data
  or report prose, not hidden code comments.
- When a report quotes counts or coverage, cite generated facts or fresh command
  output.

## Public Commands

```bash
uv run python -m infrastructure.reporting.evidence_graph build templates/template_code_project --json /tmp/evidence_graph.json
uv run python -m infrastructure.reporting.release_readiness --repo-root . --out output/release_readiness.md
uv run python scripts/runner/execute_multi_project.py --mode core --run-timeout 14400
```

The multi-project CLI uses local discovery, including deliberately configured
private active projects. Its reports are local runtime artifacts. Use the public
acceptance matrix commands in `RELEASE_READINESS.md` for the canonical public roster.

## Tests

```bash
uv run pytest tests/infra_tests/reporting -q
```

The streaming test runner includes source admission, guardian READY/ARM, child execution and mandatory cleanup in one original finite deadline. The shared startup phase allowance defaults to 60 seconds and cannot extend that deadline. Source-admission/READY timeouts return 124 before launch; ARM failures clean already launched children and preserve observed interruption. Successful child exit cannot authorize success after cleanup exhausts the deadline.

For changes that touch project test execution, also run the relevant
`scripts/pipeline/stage_01_test.py` mode because `pipeline_test_runner.py` controls the
project output lock used by pipeline stages.

The ordinary project path remains the generic pytest runner. A project may
opt into a stateful/chunked command with
`[tool.template].project_test_command`; the single-project lane accepts it only
when `project_verifier.py` validates a fresh run-bound receipt and independently
regenerates the project's CI-uploadable `coverage_project.json` from a new
coverage database at or above the unchanged project floor. The verifier uses the existing selected interpreter after an actual bounded
probe validates the workspace's exact runner dependency versions, and the receipt carries
real JUnit outcomes plus pytest-produced discovery and warning counts; absent
project-local coverage never falls back to a repository-level file from another
run. The all-project union runner uses the same independent admission for
source-declared verifiers and preserves their exact validated database bytes
through coverage combination and receipt finalization. Declared verifier lanes
run serially after the ordinary matrix under the existing 6,900-second verifier
budget. Their receipt records the source-owned command and actual concurrency;
generic pytest markers and xdist selections apply to ordinary lanes.

## Change Checklist

- Add tests for JSON/Markdown/HTML shape when public report schema changes.
- Keep release-readiness aggregation offline unless a command explicitly says it
  performs network validation.
- Regenerate downstream report fixtures only through their producer commands.
- Run `git diff --check`; report markdown tables are easy to break with trailing
  whitespace.

## See Also

- [`README.md`](README.md)
- [`../core/pipeline/AGENTS.md`](../core/pipeline/AGENTS.md)
- [`../validation/AGENTS.md`](../validation/AGENTS.md)

Candidate and published acceptance use the full source-owned public roster; see
[`RELEASE_READINESS.md`](RELEASE_READINESS.md) for required evidence and custody.

### Optional plotting imports

Package imports for pipeline reports, statistics, errors and the interactive
dashboard do not initialize Matplotlib. Requesting `DASHBOARD_AVAILABLE`, an
optional plotting export, or explicit package enumeration loads the original
plotting providers once. Their function identities and import-failure behavior
remain unchanged; the package retains its declared public exports. Import
observations alone do not establish complete execution or a universal speedup.

## Release acceptance modules

Linux document qualification requires real glibc-linked executables from the
Source-pinned GHC 9.12.2 recipe and complete dependency freeze, with project-wide
object determinism; static release binaries cannot emit `LD_AUDIT` callbacks.
Root recipe, freeze and both ordered compiler-patch inputs, upstream provenance
and resolved plan are independently bound. The standard Source-built compiler
orders both installed-unit cache roots and compiler preload units canonically.
Its provider-way patch omits only unused profiling/compiler-documentation work,
not normal/shared libraries, debug RTS, optimization or standard build phases.
No executable rewrite supplies determinism. Linux audit-library nominations use
held read-only descriptors
inherited only by the audited child, preserving live/inode custody under deep
paths. The original loader lifecycle authenticates the final consistency census
and every file-backed close before `DONE`. The kernel vDSO remains explicitly
resident until the same original process's signed OS exit; no glibc close is
invented for it. EOF, live Source/peer custody, complete map/memory/body checks
and the original finite deadline remain mandatory.
The Linux auditor permits up to 256 MiB of actual executable bytes per image
to cover the Source-pinned Pandoc image in full. The 512 MiB backing-file and
1 GiB backing-cohort ceilings and original observation deadline stay finite.

| Module | Role |
| --- | --- |
| `native_analysis_boundary_replay.py` | Reconstruct retained analysis boundaries under genuine native custody. |
| `multi_project_readback.py` | Validated per-project and shared-run readback for multi-project reporting, preserving requested project order. |
| `native_analysis_current.py` | Fresh Current analysis execution through the complete native core controller using admitted Source, held Git root and live producer scope. |
| `readiness_artifact_graph.py` | Walk bounded exact readiness artifact references from a snapshot, checking digest bindings and preserving strict public/native payload labels. |
| `native_analysis_read_replay.py` | Reconstruct every authenticated actual read/write event from held Source bytes. |
| `native_analysis_semantic_compare.py` | Compare complete authenticated analysis graphs across physical executions. |
| `native_analysis_stage_replay.py` | Bind an analysis leaf to the one genuinely authenticated fixed stage chain. |
| `native_analysis_write_replay.py` | Reconstruct completed Source writes and exact returned-read temporal edges. |
| `native_authenticated_original_launch.py` | Compose original native launches only from the genuine hosted collector. |
| `native_authenticated_original_pdfium.py` | Authenticated hosted original PDFium inputs, distinct from live execution. |
| `native_citation_process_custody.py` | Live original CitationRuntime facts, separate from transported process DATA. |
| `native_code_consumed_value_join.py` | Selected finite Code scalar meanings from genuine Original/Current graphs. |
| `native_code_contextual_compare.py` | Equality-only Code projection after both genuine complete per-run joins. |
| `native_code_figure_domains.py` | Independent finite plotted meanings for six selected Code PNG roles. |
| `native_code_figure_lineage.py` | One per-scope join of actual Code plot writes to selected Source assets. |
| `native_code_figure_registry.py` | Independent complete Code exemplar registry reconstruction from held Source. |
| `native_code_metadata_domains.py` | Per-run integrity of the eight Source-selected Code metadata roles. |
| `native_code_native_endpoints.py` | Selected Code endpoints in existing complete own-format native witnesses. |
| `native_code_native_locations.py` | One real own-format ordinal capture per selected Code artifact/phase. |
| `native_code_runtime.py` | Exact CPython executable-code compatibility, separate from host identity. |
| `native_code_scalar_domains.py` | Finite Code token meanings from checked CSV math and authored config DATA. |
| `native_code_stability_domain.py` | Selected Code SDK objective-stability meanings under the existing join. |
| `native_code_value_consumption.py` | Fixed Code numeric DATA reconstruction under genuine held Source custody. |
| `native_code_value_predicate.py` | Independent scalar quadratic facts, never native or Original authority. |
| `native_crossref_archive.py` | Source-pinned official/source-built provider archive and actual executable correspondence. |
| `native_crossref_closure.py` | One fixed crossref SDK role; serialized records cannot select another role. |
| `native_crossref_exit.py` | Observe an authenticated live Darwin filter's kernel exit status before replay. |
| `native_crossref_exit_dispatch.py` | Fixed Source-owned original-host roles for Linux and Darwin exit status. |
| `native_crossref_filter.py` | Source-owned live Pandoc/filter handshake; portable records remain DATA. |
| `native_crossref_linux_abi.py` | Fixed Linux 6.15 pidfd_info ABI and original-platform DATA decoding. |
| `native_crossref_linux_exit.py` | Genuine original Source custody of a live Linux filter's held pidfd status. |
| `native_crossref_pair.py` | Exactly two real filter children behind one immutable Source-selected launcher. |
| `native_crossref_pandoc.py` | Actual original/current Pandoc adapters for a Source-selected crossref child. |
| `native_crossref_protocol.py` | Finite kernel-identified filter IPC; messages never nominate a process PID. |
| `native_crossref_replay.py` | Typed portable replay of a genuine externally held Pandoc filter child. |
| `native_crossref_worker.py` | Actual Source-audited Pandoc filter child; stdout contains only filter JSON. |
| `native_current_artifact_join.py` | Observe the actual artifacts of the already executed fresh Current Core. |
| `native_current_epub_engine_data.py` | Retain each selected EPUBCheck bundle in the separate Current root. |
| `native_current_nomination_batch.py` | Fixed Current nomination batch with opening/middle/final Source observations and every member's original checks. |
| `native_current_reader_inputs.py` | Immutable Current execution nominations held by the actual native reader. |
| `native_dependency_preparation.py` | Finite official npm asset preparation, bound to exact source lock integrity. |
| `native_environment_custody.py` | Exact selected, bounded and audited Popen environment commitments. |
| `native_document_elf.py` | Bounded physical glibc ELF eligibility, never loaded-process acceptance. |
| `native_document_preparation.py` | Prepare immutable source-built Linux or exact official macOS providers and retain provenance. |
| `native_document_provider_archives.py` | Bounded complete provider archive/member DATA reconstruction, granting no authority. |
| `native_document_provider_contracts.py` | One strict Source-owned provider/source/compiler/dependency pin selection. |
| `native_epub_observer.py` | Real EPUBCheck and native reader conversion with exact byte custody. |
| `native_epub_preparation.py` | Prepare the pinned official EPUBCheck bundle in a fresh owned directory. |
| `native_epub_replay.py` | Portable replay of retained EPUB validator and reader execution custody. |
| `native_epub_source_spine.py` | Ordered EPUB reference parity subordinate to independent source survival. |
| `native_execution_lineage.py` | Join successful analysis and rendering commands to the exact bytes each manuscript consumed. |
| `native_failed_transport.py` | Bounded preservation of failed cold-launch evidence, without acceptance. |
| `native_figure_production.py` | Identify the writer and scientific inputs for each selected project figure. |
| `native_fixture_control.py` | Supervise PDF, Office, projection and EPUB fixtures and authenticate each child before replaying its tools. |
| `native_format_acceptance.py` | Supervised fresh native rendering; incomplete visual acceptance stays blocked. |
| `native_format_acceptance_checks.py` | Strict native byte parsers and actual bounded PDF tool observations. |
| `native_format_acceptance_contracts.py` | Source-owned native artifact obligations, separate from existing-file discovery. |
| `native_format_acceptance_control_validation.py` | Existing exact parser, PDF and Source-selected native control replay. |
| `native_format_acceptance_evidence.py` | Bound artifact evidence replay: file, process, tool, pipeline and raster observations. |
| `native_format_acceptance_results.py` | Final source identities and preservation of actual native failure outcomes. |
| `native_format_acceptance_validation.py` | Independent native conformance reconstruction and full-acceptance refusal. |
| `native_format_acceptance_worker.py` | Fresh core execution and native observers for one admitted public project. |
| `native_format_acceptance_worker_artifacts.py` | Deliverable observation phase: native artifact rows, whole-PDF, Pitch pairs and primary formats. |
| `native_format_acceptance_worker_closing.py` | Closing source, decoder, provider, host and interpreter custody after a worker run. |
| `native_format_browser_assets.py` | Confined source-owned HTML/CSS and declared MathJax dependency closure. |
| `native_format_browser_cdn.py` | Lock-integrity-authenticated offline responses for exact reviewed CDN URLs. |
| `native_format_browser_child.py` | Fixed basic/semantic browser children with genuine Source and native custody. |
| `native_format_browser_driver.py` | Finite loopback-only Chromium DevTools driver using the standard library. |
| `native_format_browser_figures.py` | Independent decoded source image and rendered image-region observations. |
| `native_format_browser_oracles.py` | Real isolated Chromium DOM, reflow and screenshot observations. |
| `native_format_browser_replay.py` | Independent portable browser source, DOM, pixel and supervised control replay. |
| `native_format_browser_runtime.py` | Bounded complete installed browser application byte inventory, standard library only. |
| `native_format_browser_semantic_controls.py` | Real supervised math, citation and source-figure native browser controls. |
| `native_format_browser_semantic_replay.py` | Independent source/producer/DOM/pixel replay of scientific browser controls. |
| `native_format_browser_structure.py` | Independent source-cell and source-note browser layout reconstruction. |
| `native_format_content_contracts.py` | Bounded, explicit text obligations from the exact consumed manuscript bytes. |
| `native_format_control_replay.py` | Independent source-owned control replay retaining original supervised exits. |
| `native_format_current_orchestration.py` | Serial Current-root custody through existing Source/Git/SDK owner factories. |
| `native_format_current_pandoc.py` | Fresh Source-owned Pandoc reader scope; transported receipts select no tools. |
| `native_format_html_admitted_source.py` | HTML source witnesses subordinate to original immutable source admission. |
| `native_format_html_browser_extensions.py` | Exact source-owned observer extensions for finite HTML fidelity evidence. |
| `native_format_html_child_custody.py` | Live parent admission of copied standalone HTML Python source execution. |
| `native_format_html_column_allocation.py` | Independent original-column allocation for a finite CSS fixed-table form. |
| `native_format_html_contextual_request.py` | Source-derived styled text segments for genuine physical font/shaper probes. |
| `native_format_html_darwin_image_custody.py` | Observe actual loaded Darwin framework code without inventing absent files. |
| `native_format_html_fidelity_components.py` | Observer/portable-reader adapters for original HTML fidelity components. |
| `native_format_html_fidelity_observer.py` | Actual HTML fidelity producer and independent portable component hooks. |
| `native_format_html_figure_controls.py` | Validate the link, focus, target and filename for each full-size figure. |
| `native_format_html_font_driver_adapter.py` | Exact source-helper byte binding for copied standalone browser drivers. |
| `native_format_html_font_provider.py` | Source-owned finite platform font providers, reconstructed by each reader. |
| `native_format_html_font_witness.py` | Current-reader font bytes and full contours from a genuine local probe. |
| `native_format_html_glyph_contours.py` | Original character occurrences and independent admitted-font glyph contours. |
| `native_format_html_glyph_reference.py` | Source-only glyph scenes and complete independently rendered ink comparison. |
| `native_format_html_image_alt.py` | Occurrence-complete original image alternatives and observed native alt. |
| `native_format_html_image_layout.py` | Resolve Pandoc image dimensions against the published stylesheet. |
| `native_format_html_image_order.py` | Match every visible image to its original position, role and description. |
| `native_format_html_integer_resampling.py` | Source-only exact nearest-neighbor kernel at integral pixelated placement. |
| `native_format_html_linux_font_probe.py` | Actual Linux Fontconfig face resolution and FreeType Unicode glyph mapping. |
| `native_format_html_local_paint.py` | Localized native character, math-leaf and complete unit-image paint checks. |
| `native_format_html_math_paint.py` | Typeset original TeX independently and compare equation glyphs and ink. |
| `native_format_html_metadata.py` | Config byte custody and literal HTML metadata placement witnesses. |
| `native_format_html_platform_font_dom.py` | Actual CDP platform-font usage, without candidate DOM mutation. |
| `native_format_html_platform_font_probe.py` | Actual Darwin/Linux font-file resolution and source-codepoint glyph observations. |
| `native_format_html_reference_lines.py` | Measure each word in its original line and reconcile the physical font count for the line. |
| `native_format_html_reference_runtime.py` | Fresh source-only glyph native launches and portable byte/command custody. |
| `native_format_html_resampling_witness.py` | Conditional source-declared figure kernel without candidate-derived pixels. |
| `native_format_html_responsive.py` | Repaint responsive original images independently at each viewport. |
| `native_format_html_shaped_scene.py` | Complete Source contextual runs rendered from exact physical font buffers. |
| `native_format_html_source_adapter.py` | Producer and portable reader adapters for body plus separate config metadata. |
| `native_format_html_source_metadata.py` | Separate, source-owned config custody for genuine HTML metadata observation. |
| `native_format_html_source_shaping.py` | Genuine bounded HarfBuzz shaping of exact independently admitted font bytes. |
| `native_format_html_source_styles.py` | Compile the actual Source web stylesheet and original AST text ancestry. |
| `native_format_html_style_calibration.py` | Actual independent Source writer/UA style expectations, never candidate px. |
| `native_format_html_table_witness.py` | Complete table attribute custody and finite alignment/caption witnesses. |
| `native_format_html_task_controls.py` | Verify task labels, checked state, disabled interaction and painted controls. |
| `native_format_html_text_edition.py` | Resolve heading numbers and navigation from the complete Pandoc edition. |
| `native_format_html_text_paint.py` | Detect the candidate browser's actual text paint mode from retained pixels. |
| `native_format_joint_source.py` | Live external native inputs and original launch custody, separate from JSON. |
| `native_format_math_anchors.py` | Exact source prose anchors for independently observed mathematical occurrences. |
| `native_format_observer_dispatch.py` | Actual native observer dispatch; unsupported source projections stay blocked. |
| `native_format_observer_outcome.py` | Preserve all native source findings and unsupported obligations at admission. |
| `native_format_observer_projection_replay.py` | Independent source-bound projected pages and EPUB native layout replay. |
| `native_format_observer_source_replay.py` | Independent current-reader semantic source and Office conversion replay. |
| `native_format_observer_validation.py` | Portable native observer replay entry points; producer paths remain labels. |
| `native_format_pdf_alpha_paint.py` | Independently decode original raster alpha and literal PDF soft-mask pixels. |
| `native_format_pdf_control_replay.py` | Existing literal PDF controls, with freshly checked complete return DATA. |
| `native_format_pdf_figure_positions.py` | Bind original caption identities and figure positions to source-only output. |
| `native_format_pdf_frontmatter.py` | Independent declared frontmatter text obligations from original YAML bytes. |
| `native_format_pdf_layout_roles.py` | Map print layout commands to independently located PDF content. |
| `native_format_pdf_math.py` | Independent source algebra and anchored native PDF equation observations. |
| `native_format_pdf_mermaid_source.py` | Bounded independent current Mermaid source semantics, never writer parity. |
| `native_format_pdf_note_paint.py` | Original literal Note bodies, source-only counters and actual anchor paint. |
| `native_format_pdf_oracles.py` | Actual PDF text, glyph geometry and localized raster observations. |
| `native_format_pdf_positioned_math.py` | Independent equation interpretation at complete-source XeTeX paint positions. |
| `native_format_pdf_positions.py` | Zero-glyph source math positions from the actual XeTeX shipout engine. |
| `native_format_pdf_projection.py` | Fresh source-only canonical PDF TeX projection, before native compilation. |
| `native_format_pdf_raw_natbib.py` | Bind fully understood standalone source natbib commands to genuine labels. |
| `native_format_pdf_raw_source.py` | Real original-Pandoc interpretation of bounded source TeX occurrences. |
| `native_format_pdf_reference_parity.py` | Every-page glyph, vector and pixel parity for an admitted source reference. |
| `native_format_pdf_semantic_plan.py` | Independent source occurrence and literal-text plans for scientific PDFs. |
| `native_format_pdf_source.py` | Source-only PDF manuscript reconstruction and real pre-citeproc AST custody. |
| `native_format_pdf_source_decode_bounds.py` | Reserve finite source image decoding before any RGBA/RGB allocation. |
| `native_format_pdf_source_labels.py` | Interpret literal labels in original source TeX and its source-only AUX. |
| `native_format_pdf_source_layout.py` | Independent source page-break commands against actual literal glyph anchors. |
| `native_format_pdf_source_replay.py` | Portable independent replay of actual PDF source witness predicates. |
| `native_format_pdf_source_witness.py` | Independent actual-PDF literal, table-cell and decoded-source figure witnesses. |
| `native_format_pdf_tex_policy.py` | Explicit original-LaTeX lexical policy; unknown forms remain obligations. |
| `native_format_pdf_whole_reference.py` | Callable bounded complete-source PDF reference and zero-glyph math custody. |
| `native_format_portable_custody.py` | Portable original observations; receipt hashes do not authenticate origin. |
| `native_format_portable_source.py` | Reconstruct original source labels while admitting current source bytes. |
| `native_format_process_custody.py` | Bind a native worker to its supervisor's actual original PID and host. |
| `native_format_scientific_math.py` | Source-engine mathematical references and native glyph/shape comparisons. |
| `native_format_scientific_pdf_observer.py` | Admitted scientific PDF occurrences and real portable source witness replay. |
| `native_format_scope_replay.py` | Bind one complete configured suite and one fresh Current scope per original. |
| `native_format_semantic_ast.py` | Bounded source-only Pandoc occurrence and scientific structure compilation. |
| `native_format_semantic_equations.py` | Prove the default numbered-display transformation of a complete HTML edition. |
| `native_format_semantic_original.py` | Retained pre-transform source semantics and independent survival obligations. |
| `native_format_semantic_print.py` | Identify print annotations and structural commands in the manuscript syntax tree. |
| `native_format_semantic_source.py` | Actual bounded source parsing for independent HTML semantic obligations. |
| `native_format_semantic_statement_projection.py` | Match statement positions and roles across the original and projected pages. |
| `native_format_semantic_statements.py` | Read the wording, markup and labels of supported TeX statements. |
| `native_format_tex_reference.py` | Bounded actual XeTeX references with explicit backend and dependency custody. |
| `native_format_worker_controls.py` | Existing worker parser/PDF controls under the original exact worker CLI role. |
| `native_full_worker_pdfium.py` | Source-owned PDFium preimport selection and held original/reader Code inputs. |
| `native_full_worker_pdfium_replay.py` | Authenticate the actual full-worker PDFium namespace/Code/image event. |
| `native_hosted_bindings.py` | Collect the consumed artifacts and original deliverables needed for independent replay. |
| `native_hosted_handoff.py` | Preserve supervised launch identities and deadlines while Current runs. |
| `native_hosted_original_custody.py` | Live exact-run authenticated collection of Source-owned native artifact bytes. |
| `native_hosted_original_producer.py` | Deterministic bounded transport of genuinely supervised native originals. |
| `native_hosted_publication.py` | Check the clean publication and authenticate every changed file in the native mirror. |
| `native_hosted_reader.py` | Cold installed Source reader with actual authenticated original custody. |
| `native_hosted_transport_archive.py` | Closed Source-native archive bounds and confined member decoding. |
| `native_html_crossref.py` | Bind each live parser comparison to its own authenticated original filter invocation. |
| `native_html_hydration_ordinals.py` | Own HTML hydration ordinals in genuine body and original-source parsers. |
| `native_html_math_ordinals.py` | Reconcile equation occurrences before and after cross-reference resolution. |
| `native_html_mermaid_ordinals.py` | Carry exact ordinal markers through a verified Web Mermaid substitution. |
| `native_html_metadata_ownership.py` | Assign projected metadata to the exact config, command and typed Crossref defaults. |
| `native_html_parse_cohort.py` | Bind the global body and config parses to one ordered set of manuscript and section observations. |
| `native_html_registry.py` | Compare labeled and decorative image occurrences with the held figure registry and native page. |
| `native_html_section_links.py` | Resolve split HTML fragments from typed source anchors and check the held edition. |
| `native_hydration_lineage.py` | Trace generated manuscript values to the original inputs and their locations. |
| `native_hydration_reconstruction.py` | Actual Source/SDK-bound hydration and combined-byte reconstruction. |
| `native_installed_custody_capture.py` | Observe the real cold installed SDK against its separately admitted wheel. |
| `native_installed_invocation.py` | Cold installed SDK capture/controller invocation under the original clock. |
| `native_installed_launcher.py` | Prepare a fresh Source-declared SDK wheel and supervise its cold native role. |
| `native_installed_preflight.py` | Bounded cold installed diagnostic across all providers and one real exemplar; its incomplete scope cannot authorize publication. |
| `native_installed_preparation.py` | Source-locked fresh wheel/runtime preparation for the genuine native launcher. |
| `native_original_progress.py` | Fixed public phase, PID and original remaining-time diagnostics; no execution or custody authority. |
| `native_worker_startup_diagnostics.py` | Source-owned inline startup and owner-scoped fixed execution setup boundaries through the same bounded sink; not active-callee stacks, execution acceptance or cleanup authority. |
| `native_linux_calibre_runtime.py` | Actual Source-selected Linux Calibre package/embedded-Qt observations. |
| `native_literature_inputs.py` | Match Literature variable reads to earlier analysis writes and committed offline data. |
| `native_loader_build.py` | Compile the one Source-owned Linux auditor through the actual native ToolAPI. |
| `native_loader_compilation_replay.py` | Exact compiler/header/body DATA reconstruction under enclosing Tool custody. |
| `native_loader_helper_memory.py` | Observe only the Source auditor's actual RX bytes in the consuming child. |
| `native_loader_maps.py` | Shared bounded kernel-map reconstruction; it supplies no native authority. |
| `native_loader_negative_control.py` | Actual positive/refusal control under existing genuine Source outer owners. |
| `native_loader_observation.py` | Actual consuming-process loader callbacks under the genuine Source ToolAPI. |
| `native_loader_protocol.py` | Fixed Linux callback wire format and actual consuming-process map/body reads. |
| `native_loader_qualification.py` | Actual paired native execution and separately authenticated current replay. |
| `native_loader_replay.py` | Independent loader DATA reconstruction under separately held original custody. |
| `native_mermaid_all_source_worker.py` | Thin installed-SDK entry point for the original complete28 Source component. |
| `native_mermaid_all_sources.py` | Actual complete Source fence observation and explicitly nominated fresh reader. |
| `native_mermaid_batch_all_sources.py` | Actual complete Source fence observation and explicitly nominated fresh reader. |
| `native_mermaid_batch_source_reference.py` | Genuine ordered Source122 artifacts and independently owned batch readers. |
| `native_mermaid_font_bodies.py` | Live independently nominated Source font bodies, separate from OS shaping. |
| `native_mermaid_glyph_enclosures.py` | Verify the position and bounds of painted diagram labels. |
| `native_mermaid_office_obligations.py` | Check Office diagram sources, producer runtimes and visibility in the document. |
| `native_mermaid_paint_runtime.py` | Check the Node and Chrome processes and the libraries they loaded for diagram rendering. |
| `native_mermaid_placement.py` | Match each Mermaid production to independently verified document placements. |
| `native_mermaid_production_output.py` | Compare the signed child output, request and font use to the actual published image. |
| `native_mermaid_production_roles.py` | Reconstruct which diagram writers ran and which source occurrences they consumed. |
| `native_mermaid_production_tool.py` | Retain actual Mermaid production launches inside the existing fixed stage. |
| `native_mermaid_runtime_custody.py` | Original Mermaid/Node runtime bytes and exact observed platform-font faces. |
| `native_mermaid_runtime_selection.py` | Source-pinned npm Mermaid selection under a genuine live Source owner. |
| `native_mermaid_source_census.py` | Exact current manuscript Mermaid fences, source positions and document order. |
| `native_mermaid_source_effect_ink.py` | Finite original rectangular clip, opaque mask and identity filter profiles. |
| `native_mermaid_source_glyph_layout.py` | Actual Source-only label layout, separate from physical font authority. |
| `native_mermaid_source_marker_ink.py` | Source-defined marker placement, viewport and conservative unclipped ink. |
| `native_mermaid_source_path_ink.py` | Finite Source path extrema and real segment directions for SVG markers. |
| `native_mermaid_source_reference.py` | Actual source-only Mermaid producer, independent SVG paint, portable replay. |
| `native_mermaid_svg_batch_paint.py` | One genuinely supervised original SVG-only browser, fresh ordered targets. |
| `native_mermaid_svg_control_plan.py` | Plan genuine source/SVG controls without inventing their process receipts. |
| `native_mermaid_svg_controls.py` | Source-owned controls mutating actual original Mermaid SVG output bytes. |
| `native_mermaid_svg_geometry.py` | Bounded independent SVG geometry for original Mermaid graph witnesses. |
| `native_mermaid_svg_ink_enclosures.py` | Independent finite original SVG primitive/stroke/marker enclosures. |
| `native_mermaid_svg_paint.py` | Fresh SVG-only Chromium paint and actual glyph/font/process observations. |
| `native_mermaid_svg_topology.py` | Independent original-source graph witnesses for all five Mermaid families. |
| `native_newspaper_graphics.py` | Match each configured newspaper image to the generated PNG and its PDF drawing operation. |
| `native_newspaper_source.py` | Configured newspaper print checks against source and actual native rasters. |
| `native_office_cache_structure.py` | Compare retained cache Code as bounded DATA, never construct cached Code. |
| `native_office_content_witness.py` | Independent source-to-native-package witnesses for complete Office bodies. |
| `native_office_control_custody.py` | Distinct original Office control custody; full native-worker 0/75 is unchanged. |
| `native_office_control_supervisor.py` | Actual installed-SDK original four Office cells and Textbook seven controls. |
| `native_office_diagram_binding.py` | Actual original Office Mermaid source admission for native visibility. |
| `native_office_diagram_census.py` | Complete Source-composed Office Mermaid applicability and native targets. |
| `native_office_diagram_cohort.py` | Complete Source-scoped Office diagram original/Current execution and replay. |
| `native_office_diagram_control_worker.py` | One actual Source-owned Office child, invoked only by its original supervisor. |
| `native_office_diagram_controls.py` | Real native PDF mutations for independent Office diagram visibility controls. |
| `native_office_diagram_geometry.py` | Independent source PNG/actual PDF occurrence, clip and paint geometry. |
| `native_office_diagram_pdfium.py` | Separate actual PDFium source/native crop paint and installed DLL custody. |
| `native_office_diagram_positive.py` | Genuine complete-Source native diagram positive, before any PDF mutation. |
| `native_office_diagram_runtime.py` | Live Source-admitted PDFium provider and original inline-process observations. |
| `native_office_diagram_source.py` | Actual complete Office Mermaid Source under its live original process owner. |
| `native_office_diagram_visibility.py` | Actual source-only PDF image stencils and independent native visible ink. |
| `native_office_full_observer.py` | Actual complete-source native Office observation with explicit source witnesses. |
| `native_office_full_replay.py` | Independent portable complete-source Office replay without producer tool paths. |
| `native_office_full_worker_context.py` | Explicit Office nominees and genuine original/current worker contexts. |
| `native_office_hydration_ordinals.py` | Exact generated-field anchors through the actual Office Source filter chain. |
| `native_office_image_ink.py` | Independent decoded source assets and actual native PDF image witnesses. |
| `native_office_math_semantics.py` | Finite independent TeX expression trees for actual native package readback. |
| `native_office_mermaid_binding.py` | Bind original Office diagram occurrences to genuine source-only graphics. |
| `native_office_mermaid_font_binding.py` | Bind genuinely observed Office font usage to held Source body/face bytes. |
| `native_office_mermaid_ink.py` | Genuine independent SVG decode and native diagram-image ink projection. |
| `native_office_mermaid_semantics.py` | Finite independent Mermaid source grammar and bounded SVG interpretation. |
| `native_office_mermaid_source.py` | Actual source-bound Mermaid producer adapter; diagram ink admission is separate. |
| `native_office_nested_custody.py` | Office child DATA admitted only through the externally held full Original. |
| `native_office_observer.py` | Bounded native Office conversion; package parsing never grants layout acceptance. |
| `native_office_ordered_blocks.py` | Complete ordered Office block correspondence, subordinate to native controls. |
| `native_office_pdfium_event_replay.py` | Portable inline PDFium DATA admission through actual external custody. |
| `native_office_pdfium_images.py` | Actual selected PDFium process image mapping observations; no memory grant. |
| `native_office_pdfium_provider.py` | Source-locked PDFium wheel and exact actual installed provider admission. |
| `native_office_raw_roles.py` | Independent finite source roles for native Office raw occurrences. |
| `native_office_reference.py` | Source-only Office references with unresolved scientific coverage retained. |
| `native_office_reference_visual.py` | Full native Office page comparison, subordinate to independent source coverage. |
| `native_office_scientific_controls.py` | Genuine bounded scientific native Office controls, including preserved-content ink mutants. |
| `native_office_scientific_replay.py` | Independent portable replay of genuine scientific Office control processes. |
| `native_office_scientific_suite.py` | Select and replay scientific Office controls beside basic native controls. |
| `native_office_scope_cohorts.py` | One Original and one Current Office roster, followed by genuine paired replay. |
| `native_office_semantic_source.py` | Source-owned combined manuscript reconstruction for native DOCX and EPUB. |
| `native_office_source_coverage.py` | Independent scientific occurrence accounting; inventory alone never admits layout. |
| `native_office_table_coverage.py` | Independent table-cell accounting without granting native layout admission. |
| `native_oracle_axis_facts.py` | Conjunctions of actual completed specialized native predicates. |
| `native_oracle_control_requirements.py` | Complete literal control declarations from their existing Source owners. |
| `native_oracle_dispatch.py` | Finite projection of fresh checked native DATA onto held Source requirements. |
| `native_oracle_dispatch_requirements.py` | Compile one held Source requirement graph and its literal target plans. |
| `native_oracle_obligation_compiler.py` | Compile complete Source requirements without observing or granting a pass. |
| `native_oracle_obligation_spec.py` | Source-owned native proof requirements; these types cannot grant admission. |
| `native_oracle_original_control_facts.py` | Retain completed Original controller returns without reader or owner fabrication. |
| `native_oracle_phase.py` | Purpose-specific Original/reader native DATA collection after real checks. |
| `native_oracle_phase_original.py` | Read completed Original stage/control facts under its genuine existing owner. |
| `native_oracle_phase_reader.py` | Purpose collection of actual independent reader/Current native results. |
| `native_oracle_phase_residuals.py` | Typed phase residual DATA after genuine Original/Current native checks. |
| `native_oracle_selected_lineage.py` | Classify actual selected lineage; universal coverage limits remain advisory. |
| `native_original_supervisor.py` | Actual Source-owned original native worker supervision and terminal custody. |
| `native_pdf_annotations.py` | Locate visible PDF links and compare the actual page actions and destinations. |
| `native_pdf_candidate_raster.py` | Reuse the actual complete candidate raster from the enclosing native run. |
| `native_pdf_citation_replay.py` | Current-reader citation regeneration and exact native glyph/ink observations. |
| `native_pdf_citation_runtime.py` | Finite real citation tools and observed TeX dependency custody. |
| `native_pdf_citations.py` | Independent source-only natbib/plainnat citation references for scientific PDFs. |
| `native_pdf_cmap_bounds.py` | Bound actual CMap range expansion before native font-map construction. |
| `native_pdf_crossref_roles.py` | Match resolved PDF cross-references to their printed labels and destinations. |
| `native_pdf_equation_ink.py` | Compare rigid equation components and independent printed ink on the original pixel grid. |
| `native_pdf_glossary_links.py` | Match glossary links to their printed headings, numbering, destinations and any wrapped link text. |
| `native_pdf_horizontal_rules.py` | Match each authored separator to a continuous printed line between adjacent content blocks. |
| `native_pdf_hydration_ordinals.py` | One annotated Source parser under the existing live Original/Current owner. |
| `native_pdf_index_bounds.py` | Admit exact classic or compressed PDF indexes before native decoding. |
| `native_pdf_literal_roles.py` | Exact Source Code/Link roles in existing complete PDF native observations. |
| `native_pdf_math_trace.py` | Verify the XeTeX shipout marker sequence and derive the position-only backend input. |
| `native_pdf_stream_bounds.py` | Bounded indexed-PDF admission before unbounded native stream parsing. |
| `native_pdf_stream_decode.py` | Finite supported PDF stream decoders used before native page parsing. |
| `native_pdf_whole_batches.py` | Group disjoint PDF mutations and retain the original process result for each batch. |
| `native_pdf_reference_cover.py` | Verify the title-page artwork selected by the project configuration and stage it for the independent TeX build. |
| `native_pdf_reference_figures.py` | Resolve the writer's ordered image operands and verify both reference compilers consumed the selected bytes. |
| `native_pdf_script_glyphs.py` | Locate superscripts, subscripts and footnote markers in the physical PDF. |
| `native_pdf_script_roles.py` | Bind script position, footnote markers and note bodies to their authored roles. |
| `native_pdf_whole_cohort.py` | Complete native PDF cohort observation and genuine current reproduction. |
| `native_pdf_whole_control_effect.py` | Actual native effects of complete Source-selected whole-PDF controls. |
| `native_pdf_whole_control_replay.py` | Independent whole-PDF control replay under genuine original Source custody. |
| `native_pdf_whole_control_run.py` | Real Source-bound whole-PDF control preparation and native predicates. |
| `native_pdf_whole_control_supervisor.py` | Genuine Source-owned complete PDF contract/control child supervision. |
| `native_pdf_whole_control_worker.py` | Fixed selected-SDK original whole-PDF page/occurrence control child. |
| `native_pdf_whole_controls.py` | Complete Source/page control requirements and actual native PDF mutations. |
| `native_pdf_whole_diagnostics.py` | Preserve complete whole-PDF diagnostic DATA without granting native authority. |
| `native_pdf_whole_reference_replay.py` | Original whole-PDF native custody and fresh current full-reference replay. |
| `native_pdf_whole_semantic_references.py` | Reuse genuine whole-reference custody for Source citation/math predicates. |
| `native_pdf_whole_source_witness.py` | Complete PDF Source occurrence predicates with actual whole-reference bytes. |
| `native_pdf_whole_worker.py` | Fixed original whole-PDF producer sequence under the existing live Source owner. |
| `native_pdfium_source_wheel.py` | Source-lock-authenticate nominated wheel bytes without importing its code. |
| `native_pdfium_provider_data.py`, `native_pdfium_runtime_data.py`, `native_pdfium_revalidation.py` | Reobserve held PDFium lock, wheel, installed file and runtime DATA without granting Source or executable authority. |
| `native_revalidation_progress.py` | Preserve original per-member and closing verification progress within existing deadlines. |
| `original_job_outcome.py` | Fail producing jobs on incomplete required original cells; diagnostic summaries cannot grant acceptance. |
| `native_pitch_control_custody.py` | One fixed Pitch child role in the existing Source control custodian. |
| `native_pitch_control_mutations.py` | Single-target valid native mutations of actual configured Pitch bytes. |
| `native_pitch_control_plan.py` | Complete Source-selected Pitch pair/page control targets, without admission. |
| `native_pitch_control_replay.py` | Authenticate full Original Pitch axes, then rerun each once in genuine Current. |
| `native_pitch_control_run.py` | Real configured Pitch controls under an existing Source/SDK native owner. |
| `native_pitch_control_supervisor.py` | Fixed complete Pitch axis children, using the existing genuine Source route. |
| `native_pitch_control_worker.py` | One fixed selected-SDK child for a complete configured Pitch control axis. |
| `native_pitch_source.py` | SDK-owned Pitch compiler consuming admitted source DATA without executing it. |
| `native_pitch_source_admission.py` | Explicit immutable source admission for a separate mutable native mirror. |
| `native_pitch_source_layout.py` | Complete current-source native Pitch package layout, theme and replay. |
| `native_pitch_source_native.py` | Actual complete source-only Pitch PDF layout/theme/ink and portable replay. |
| `native_pitch_source_parity.py` | Source-driven Pitch OOXML package and all-three native PDF/PPTX pair closure. |
| `native_preflight_budget.py` | Single bounded diagnostic budget for the cold preflight clock and its launch/worker retention reserves. |
| `native_preparation_resources.py` | Bounded owner-controlled installed preparation capacity; no cleanup authority. |
| `native_prepared_code_readback.py` | Read exact retained original Code from actual prepared installed invocations. |
| `native_prepared_pdfium.py` | Prepare exact Source-listed wheel DATA for the cold native provider factory. |
| `native_print_artifact_controls.py` | Actual subprocess controls over configured print outputs and source witnesses. |
| `native_print_artifact_observer.py` | Source print witnesses bound to configured pipeline outputs, never surrogates. |
| `native_print_artifact_replay.py` | Portable configured-print admission; producer font and tool paths are labels. |
| `native_print_child_custody.py` | Fixed Source-owned control child roles under a genuine enclosing native owner. |
| `native_print_control_replay.py` | Independent configured-print mutant reconstruction with original process exits. |
| `native_print_font_custody.py` | Observe actual print font resources without redistributing installed fonts. |
| `native_print_mutations.py` | Deterministic mutations of actual native print bytes for source-owned controls. |
| `native_print_source_loader.py` | Load only held current print-source Python; existing pyc cannot substitute. |
| `native_print_witness.py` | Original Darwin print witnesses with complete source, font and decoder custody. |
| `native_print_witness_validation.py` | Independent portable print witness admission without producer font access. |
| `native_project_domain.py` | Actual declared project suites inside the genuine native Source owner. |
| `native_projection_checks.py` | Actual per-page projected glyph checks, retaining unsupported visual gates. |
| `native_projection_contracts.py` | Ordered deck obligations compiled from a source-reconstructed deck model. |
| `native_projection_lineage.py` | Rebuild image inventories for slides, pitch decks and configured print editions. |
| `native_projection_source_dispatch.py` | Admitted manuscript projection and complete Pitch source companions. |
| `native_projection_source_replay.py` | Independent admitted manuscript and complete Pitch companion readback. |
| `native_qr_runtime.py` | Observe the actual linked QR core; portable receipts retain hashes, never binaries. |
| `native_readiness_input_copy.py` | Copy declared source and common evidence into the reader mirror. Keep the sandbox upload receipt and its single downloaded Root ZIP together for independent verification. |
| `native_renderer_section_roster.py` | Read complete Source-selected section rosters under actual paired Stage roles. |
| `native_renderer_source_call.py` | Retain the actual combined PDF/HTML Pandoc command under the fixed stage owner. |
| `native_renderer_stage_replay.py` | Read actual Original/Current combined renderers from one Core run each. |
| `native_scientific_reference_replay.py` | Independent portable reconstruction of retained source-only TeX references. |
| `native_scientific_reference_reproduction.py` | Fresh reader-local source compilation; original XDV never substitutes for ink. |
| `native_selected_manuscript_transforms.py` | Fixed Source manuscript transformations, never execution or native authority. |
| `native_sia_metrics.py` | Recompute the SIA manuscript table, sample counts and signed metric change from the run summary read by the variable writer. |
| `native_pdf_numeric_glyphs.py` | Check that rasterized numeric characters retain visible ink in their own glyph boxes. |
| `native_slide_assets.py` | Exact source-owned Beamer figure resolution and private reference inputs. |
| `native_slide_checks.py` | Actual every-occurrence slide ink and every-page native layout observations. |
| `native_slide_control_adapter.py` | Actual Source-owned slide children and independently authenticated readback. |
| `native_slide_controls.py` | Actual baseline/later-page generic slide source/font/clipping/pixel controls. |
| `native_slide_hydration_ordinals.py` | Locate each hydrated slide value in the resolved source and native page. |
| `native_slide_layout.py` | Compare the frame layout and graphics of the authored slide deck with its marked source probe. |
| `native_slide_links.py` | Resolve slide annotations to their actual target page, view, coordinates and visibility. |
| `native_slide_observer.py` | Source-aware complete manuscript projection adapter for native dispatch. |
| `native_slide_paint_probe.py` | Match slide objects in reading order without shifting the original page coordinates. |
| `native_slide_raw_source.py` | Finite exact lexical witnesses for the configured raw slide source forms. |
| `native_slide_reference.py` | Bounded actual source-only Beamer references with complete source custody. |
| `native_slide_replay.py` | Independent portable current-source manuscript slide reference readback. |
| `native_slide_source.py` | Complete manuscript slide occurrence contracts, independent of native output. |
| `native_slide_tex_runtime.py` | Actual source-only TeX discovery and fresh admitted slide compilation. |
| `native_slide_tex_source.py` | Closed source-only cross-deck numbers and portable Beamer writer reconstruction. |
| `native_source_control_targets.py` | Source target requirement bindings and finite checked-result DATA projection. |
| `native_source_external_admission.py` | External native source bindings and a real full-Git mirror correspondence. |
| `native_source_provider_bootstrap.py` | Explicit admitted SDK package loading without a SourceDATA import root. |
| `native_stage_child.py` | Prepare one fixed Source stage child only inside its actual native owner. |
| `native_stage_child_code_closure.py` | Fixed complete Source stage-child Code/cache closure, granting no authority. |
| `native_stage_child_contracts.py` | Fixed Source stage-child DATA shape; validation never constructs an owner. |
| `native_stage_child_custody.py` | Fixed nested stage role authenticated through its genuine parent ToolAPI. |
| `native_stage_child_scope.py` | Actual fixed child scope for Source renderer records; no directory authority. |
| `native_stage_child_worker.py` | One fixed child that independently admits Source before an existing stage. |
| `native_stage_crossref_archive_replay.py` | Provider archive readback through the genuine renderer→Crossref role. |
| `native_stage_loader_replay.py` | Loader readback through the actual fixed renderer/Stage role. |
| `native_stage_payloads.py` | Bounded lossless payload frames for one native stage child. |
| `native_storybook_source.py` | Source-bound raster storybook checks; producer summaries are never evidence. |
| `native_tex_section_reference.py` | Source-only standalone TeX compilation with genuine every-page references. |
| `native_tex_section_render.py` | Actual section compiler ToolAPI under the existing genuine native stage child. |
| `native_tex_section_replay.py` | Authenticate an Original TeX section and independently repeat its full writer. |
| `native_tex_section_source.py` | Exact Source-selected standalone TeX inputs in an owned reference tree. |
| `native_tex_stage_inputs.py` | Reconstruct the Source-selected section compiler packet as DATA. |
| `native_tool_process.py` | Original native tool process observations; no Python audit label for tools. |
| `native_tool_process_inputs.py` | Bounded native tool input/output observations shared by the real supervisor. |
| `native_tool_producer.py` | Process-local Source-admitted producer custody, separate from portable readback. |
| `native_validation_failure.py` | Record bounded diagnostics from the actual Stage 04 validation child, reject stale reports, and preserve the original exit status. |
| `native_tool_replay.py` | Portable native tool readback authenticated by live original launch custody. |
| `native_transmission_lineage.py` | Reconstruct the paired transmission pages from the original publication inputs. |
| `native_web_mermaid_comparison.py` | Hold and independently replay the authored comparison AST for Web Mermaid. |
| `native_web_mermaid_projection.py` | Independently reconstruct the exact declared Web writer bytes from held Stage data. |
| `native_web_mermaid_semantic_source.py` | Authenticate the projected Web operand for independent HTML observers. |
| `native_web_mermaid_source_call.py` | Hold the two fixed Web Mermaid Pandoc readers under native Stage custody. |
| `native_workflow_transport.py` | Validate bounded transport DATA for the Source-declared upload steps. |
| `native_writer_census.py` | Match configured print and pitch inputs to the pages each writer produced. |
| `readiness_receipts.py` | Source-bound acceptance profiles; receipts do not establish execution provenance. |
| `release_readiness_artifacts.py` | Native archive structure and exact public source/export parity. |
| `release_readiness_collectors.py` | Informational local snapshots; acceptance authority comes from the required profile. |
| `release_readiness_dependencies.py` | Bind runtime acceptance to current declared installed public providers. |
| `release_readiness_profile.py` | Source-owned platform candidate and release acceptance requirements. |
| `release_readiness_root_cases.py` | Source-owned Root v2 case cells and original selected-interpreter acceptance. |
| `release_readiness_runtime.py` | Independently validate complete source/spec/process-bound public pytest cells. |
| `release_readiness_snapshot.py` | Confined one-read snapshots shared by facts and their receipt hashes. |
| `release_readiness_types.py` | Typed fail-closed sections for local release readiness. |
| `release_readiness_validators.py` | Kind-specific acceptance oracles; structural receipts alone cannot pass. |
| `required_acceptance_aggregate.py` | Combine original required evidence; publish only independently passed candidates. |
| `required_candidate_collection.py` | Actually authenticate the exact completed candidate and every bounded shard. |
| `required_candidate_transport.py` | Source-owned bounded shards for the complete independently passed candidate. |
| `root_job_outcome.py` | Check original process exits, the complete case inventory and the required results for the current host and Python version. |
| `root_matrix_diagnostic.py` | Report the Root case, policy and coverage checks independently of scientific verification. |


## Native reference custody

TeX references bind canonical distribution leaves to the selected Kpathsea
installation. `TEXMFROOT` is a locator, never a broad input root. Producer and
portable replay share the same explicit leaf policy, including Debian's split
system distribution; ambient TeX routing, local/auxiliary trees and private
execution overlaps are refused. Browser children freeze bytecode writes only
after their executed Source audit closes; parents still verify the exact final
cache inventory and bytes. Unit replay DATA cannot grant original native launch
custody; post-admission tamper coverage remains a hosted native acceptance gate.

A stage child seals a private `payload-stage.bin` beside its `receipt.json`.
Each print, slide, browser, semantic browser, fixture, Office science, whole
PDF, Crossref or Pitch control seals a separate `closure/receipt.json`.
A control stores the compressed body under
`control-payload-<sha256>/payload-stage.bin` within its own group. A sibling
can reuse identical bytes only after checking them against its own records.
The reader derives that path from the signed receipt location and the digest.
It checks the exact contents of both directories and verifies the hook,
implementation, Source, Code and cache records in order. Every frame has an
exact compressed range, decoded length and SHA-256 digest. Both stored and
decoded totals include the receipt under the 64 MiB limit. The enclosing
worker and prepared SDK keep their separate formats.

`native_stage_child_completion.py` closes one actual fixed child after ToolAPI
return under a fresh synchronous Source boundary. Private DATA validators keep
every original Code/SDK/PID/request/process predicate. Complete Source/Git/SDK
closure and final physical factory/registry checks precede child publication.
No guard spans execution, accepts callbacks or yields reusable verification.
Public independent verification APIs remain fresh; clocks and original signed
failure outcomes retain authority.

Keep paired Crossref filter/compiler DATA in the enclosing fresh verification
interval. Private DATA helpers must not become reusable admission, wrap native
execution or bypass fresh public verification and live-callback custody.

The combined renderer's `html` surface names the canonical Pandoc `html5`
writer. `PANDOC_HTML_WRITER` owns that exact native filter token for both command
construction and live filter nomination. Do not widen the paired launcher's
exact argv check to accept aliases; all two-leg and live-original checks remain.

The current-mirror Source census always freshly walks the no-follow canonical
tree and reapplies public lexical policy. After that walk, immutable held file
bytes may be reused, but their digest must match the fresh census, both byte
ceilings still apply, and the final physical `SnapshotReader.unchanged()` guard
must close the census. Never cache a validation result or merge this check across
live tools or callbacks. The fast filesystem regression retains newly authored
files and rejects same-size overwrites with restored mtime, Source ABA and
symlink substitution. Local profiling is not native-format acceptance.


Loader callbacks read each original descriptor in full and retain each distinct
body chunk under its SHA-256 in `output/readiness/native-loader-bodies/`.
A shared path must match the actual bytes just read. Each cell independently
carries its ordered bindings, full byte accounting and original process
observations. The fixed stage worker uses a separate, fresh private bytecode
prefix for each child under `output/readiness/native-stage-bytecode/`. Its
authenticated closure retains the executed cache bytes. Incidental Python
cache files stay outside the stage packet tree.

Native hosted transport accepts one declared matrix scope or the complete ordered
public roster; each receipt must match that exact completed selection. Original
cell evidence and transport directories include the cell at creation, so distinct
original receipts never overwrite each other. The explicit `--native-cell-union`
reader/handoff mode authenticates every declared cell through its real collector
and holds each custodian under the same Source and deadline. It consumes every
original receipt and rejects conflicting shared bytes. DATA selection helpers in
`native_cell_selection.py` grant no native authority; the full union and complete
profile validators remain mandatory before candidate publication.


## Current Source Mermaid profile

The current Source-owned profile admits exact Mermaid CLI 12.2.0 with the
declared Root Node 24 engine and complete Source-pinned npm lock, installed
package manifests and dependency-body inventory. Keep the installed KaTeX
package version separate from independently inspected bundled ESM code;
neither an inventory nor a version label grants native or release authority.

Single and ordered Source 12.2 references retain the licensed Source fonts,
default theme, white background, 1400x900 viewport, scale 1 and disabled Mermaid
font embedding. Every original still requires actual Node 24 proof, live
before/after library observations, independent paint/font/topology checks,
finite pixel and storage budgets, process custody and the original clock.
The historical 11.16.0 and 12.0.0 render profiles remain distinct; the current
profile cannot enter the historical 12 path with weaker font obligations.
The historical Office CLI observer explicitly refuses 12.2 before creating
output evidence; current native consumers use the full Source-owned API.

The native manuscript census reports the canonical project and escaped
repository-relative path if an admitted input exceeds the original size limit
or differs from its original bytes. Use the reason and path in the same
original failure receipt when inspecting source and rendered input custody.
