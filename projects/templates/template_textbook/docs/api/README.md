# Textbook API

The scaffold is a project-local authoring interface for **separate drafts**. Its inputs are declarations in `manuscript/config.yaml` in the Template source project, exported as `docs/manuscript/config.yaml` in the publication mirror. The standalone project uses Python entry scripts and module imports. See the [standalone guide](../../STANDALONE.md) for runtime preparation.

## Draft scaffold and audit

| Entry point | Inputs | Output and exit status |
| --- | --- | --- |
| [`scripts/scaffold_chapter.py`](../../scripts/scaffold_chapter.py) | Optional `--part PART_ID` selects the matching unit ID. Optional `--force` replaces existing targets. | Prints written and skipped counts and returns 0 on completion. By default existing files are preserved. |
| [`scripts/audit_textbook_quality.py`](../../scripts/audit_textbook_quality.py) | Default structural audit. Use `--lenient` to allow missing declared files while drafting or `--require-complete` to require present, marker-free content. The modes are mutually exclusive. Add `--check-generated` to check the Mermaid inventory. | Prints a per-file table and totals. Returns 1 if the report has problems and 0 otherwise. Structural and orphan problems still fail in lenient mode. |

The scaffold and audit scripts expect `<project>/manuscript/config.yaml` in their execution layout. For a mirror checkout, prepare a scratch execution tree with the manuscript at `manuscript/` before running these entry points. The Python loader also accepts an explicit config path. The scaffold script creates declared unit introductions and enabled chapters, plus each chapter's lab at `manuscript/labs/<unit-id>/lab_<stem>.md` and question bank at `manuscript/questions/<unit-id>/q_<stem>.md`. These files contain draft material. Keep the authored canonical book separate. See the [authoring guide](../authoring_guide.md) for the content contract.

## Python scaffold API

Functions live in their named modules and take a configuration mapping or typed reference. The scaffold functions return Markdown strings. File writes are handled by the script entry point.

| Module | Interfaces | Contract |
| --- | --- | --- |
| [`textbook.config`](../../src/textbook/config.py) | `load_config(path=None)`, `validate_config(config)` | Pass a config filename or an existing manuscript directory. The default expects `<project>/manuscript/config.yaml`. Loading returns a YAML mapping and raises `FileNotFoundError` for an absent file or `ValueError` for a non-mapping root or the retired `parts` key. YAML parse errors propagate. Call `validate_config` for structural diagnostics before using custom declarations. An empty diagnostic list indicates a valid structure. |
| [`textbook.config`](../../src/textbook/config.py) | `iter_chapters(config, *, include_disabled=False)`, `iter_unit_intros(config)` | Return ordered lists of `ChapterRef` and `UnitIntroRef` respectively. Chapters marked disabled are excluded by default. References expose `stem` and `path(manuscript_dir)`. |
| [`textbook.content`](../../src/textbook/content.py) | `scaffold_chapter(chapter)`, `scaffold_lab(chapter)`, `scaffold_question_bank(chapter)`, `scaffold_unit_intro(intro, chapters)` | Pass a `ChapterRef` to each chapter-based function. Pass a `UnitIntroRef` and its `list[ChapterRef]` to the unit-introduction function. Each returns draft Markdown as `str`. |
| [`textbook.content`](../../src/textbook/content.py) | `validate_chapter(text)`, `validate_unit_intro(text)`, `count_words(text)`, `count_stub_markers(text)` | The validators return lists of structural problems. The counters return integers. |
| [`textbook.toc`](../../src/textbook/toc.py) | `build_toc(config)`, `chapter_number(config, part_id, file)` | Build an ordered `list[TocEntry]` from enabled chapters. Number lookup is one-based and raises `KeyError` when the chapter is absent. The same module provides section, lab, question, and unit-introduction labels. |
| [`textbook.audit`](../../src/textbook/audit.py) | `run_manuscript_audit(project_dir, config, *, require_present=True, require_complete=False)` | Reads the manuscript under `project_dir` and returns `AuditReport(problems, rows, total_words, total_stubs)`. Completion mode also requires presence and checks draft markers across audited sections and companions. |

The canonical structural key is `units`. The `part_id` Python field and `--part` script flag still identify a unit from that mapping.

## Internal build entry points

These are maintained for the book pipeline and test suite. Treat this table as a source map for internal callers.

| Entry point | Inputs and artifacts |
| --- | --- |
| [`scripts/analysis.py`](../../scripts/analysis.py) → [`textbook.analysis`](../../src/textbook/analysis.py) | Reads the instructional CSV at `manuscript/assets/data/sample_dataset.csv` in the execution tree. `build_worked_model_summary(dataset_path, *, source_label=None)` returns the summary mapping; the script writes `worked_model_summary.json` under `--output-dir` (default `output/data`). |
| [`scripts/generate_figures.py`](../../scripts/generate_figures.py) → [plots](../../src/visualization/plots.py), [gallery](../../src/visualization/gallery.py), [registry](../../src/visualization/registry.py) | Writes figures plus `figure_registry.json` under `--output-dir` (default `output/figures`). `--no-gallery` skips that run's gallery generation. |
| [`scripts/generate_diagrams.py`](../../scripts/generate_diagrams.py) → [diagram specs and builders](../../src/mermaid/diagrams.py), [renderer](../../src/mermaid/renderer.py) | `generate_all_diagrams(output_dir, specs_path=None)` returns `list[RenderResult]`. The script's default `--output-dir` is `output/figures/mermaid`. The renderer saves Mermaid source and reports whether a PNG was produced. The script returns 0 on completion, including when it reports source fallback. |
| [`textbook.contracts`](../../src/textbook/contracts.py), [`textbook.models`](../../src/textbook/models.py) | Config parity, numeric-fact and diagram inventory checks; worked-example computations used by analysis and visualization. |
| [`template_textbook` helpers](../../src/template_textbook) | Project-local I/O, path setup, logging, and visualization helpers used by scripts. |

Use the [visualization guide](../visualization_guide.md) and [testing guide](../testing_guide.md) for the generated artifact and acceptance contracts. See the [manuscript rendering guide](../manuscript_guide.md#rendering) for input requirements and the [canonical render and validation commands](../../README.md#publication-and-rendering) to check the rendered project.
