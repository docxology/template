# infrastructure/validation/content/ - Content Validation Documentation

## Purpose

Validators for content artifacts (PDFs, markdown sources, figures) that travel
through the rendering pipeline. These are pre-render checks; they fail fast
on classes of issues that would otherwise surface only as silent
LaTeX/pandoc warnings.

## Files

- `pdf_validator.py` - PDF text and structure validation
- `pdf_page_bounds.py` - bounded visible-page-bounds validation (`check_pdf_page_bounds`, `format_page_bounds_findings`) for painted text glyphs and equation destinations against `CropBox ∩ MediaBox`
- `markdown_validator.py` - markdown structure validation, including
  Pandoc-pitfall and citation-key checks
- `manuscript_config.py` - provider-free project-owned config markers and
  hydration-token inspection shared by rendering and validation
- `figure_validator.py` - figure-registry validation plus the selected
  paper/book cover-alt contract used by tagged-PDF rendering and publication
  audit
- `ai_writing.py` - advisory AI-writing fingerprint detector (em-dash density, burstiness, stock phrases); **not** a hard pipeline gate
- `diagnostic_codes.py` - stable, dotted IDs (`MarkdownCode`, `BibtexCode`)
  attached to every `DiagnosticEvent` emitted by `markdown_validator`
- `markdown_strip.py` - shared code/math stripping helpers (`strip_fences`,
  `strip_inline_code`, `strip_math`, `strip_markdown_code_regions`,
  `strip_code_and_math`) used by the validators before scanning prose
- `symbols.py` - shared symbol collection and cross-reference resolution
  (`collect_symbols`, `collect_latex_labels`, `collect_latex_references`,
  `resolve_cross_reference_integrity`) over manuscript markdown
- `validator_images.py` - `validate_images`: referenced images resolve on disk
  (ERROR, `MARKDOWN.IMG_MISSING`)
- `validator_refs.py` - `validate_refs`: `\eqref`/`(#anchor)` resolution plus
  bare-URL and non-informative link-text checks; exports
  `text_without_fenced_code`
- `validator_math.py` - `validate_math`: display-math delimiter, `\[ \]`, and
  equation-label checks
- `validator_pitfalls.py` - `validate_pandoc_pitfalls`: bare `|word|` and
  escaped table-cell `\|` patterns Pandoc turns into `\mid`; defines
  `NON_RENDERED_MANUSCRIPT_FILES`
- `formalism_labels.py` - collect exact numbered Div targets across chapters for
  citation validation and the evidence registry, including classes declared in
  YAML `formalism_kinds`. The collector requires `pandoc` on PATH to parse the
  Markdown syntax tree. If parsing is unavailable or fails, the collector
  supplies no targets for the affected input. Only numbered manuscript Divs
  contribute targets.
- `validator_citations.py` - `validate_citations`: every `[@key]` resolves in
  the manuscript `*.bib` union (ERROR, `BIBTEX.UNDEFINED_KEY`); keys carrying a
  cross-reference prefix from `infrastructure/rendering/_pandoc_filters.py`
  (`[@rem:x]`, `[@fig:x]`, ...) are left to the resolvers that own them;
  `formalism.lua` reports an undeclared label when the document declares another
  block with the same prefix
- `prerender.py` - `prevalidate_for_render`:
  hard-gates a combined-PDF render by raising `RenderingError` when pitfall or
  citation blockers are found before Pandoc/xelatex runs

## `ai_writing.py` — advisory prose quality

| Symbol | Role |
| --- | --- |
| `analyze_prose(text)` | Deterministic report over stripped prose (no LLM, no network) |
| `ProseQualityReport` | Word/sentence counts, em-dash per 1k words, AI-term hits, burstiness |
| `ProseQualityThresholds` | Optional caller thresholds for flagging |

CLI entry (advisory by default):

```bash
uv run python -m infrastructure.validation.cli prose-quality projects/templates/template_prose_project/manuscript
uv run python -m infrastructure.validation.cli prose-quality path/to/file.md --json
```

Relationship to `markdown_validator`: prose-quality scans writing-style fingerprints;
markdown validation checks structure, citations, and Pandoc pitfalls. Neither
replaces the other.

## `markdown_validator.py` — public API

| Function | Severity returned | Purpose |
|---|---|---|
| `discover_markdown_files(root, scope=...)` | `tree` / `repo` / `link_audit` | Sorted markdown paths (canonical discovery API). |
| `collect_symbols(paths)` | — | Equation labels and Pandoc ID tokens, before or after classes/key-value attributes; quoted hash text is not an ID. |
| `validate_images(paths, root)` | ERROR | Referenced images resolve on disk. |
| `validate_refs(paths, root, labels, anchors)` | ERROR / WARNING | `\eqref` and `(#anchor)` resolve; bare URLs / non-informative link text. |
| `validate_math(paths, root)` | WARNING / ERROR | Allows isolated Pandoc `$$` display blocks; flags inline/unbalanced `$$`, raw `\[`/`\]`, and equation-label issues. |
| `validate_pandoc_pitfalls(paths, root, *, include_documentation=False)` | WARNING | Bare `\|word\|` in prose and `\|` inside Markdown table cells (Pandoc converts both to `\mid`). |
| `validate_citations(paths, root, bib_file=None, *, include_documentation=False)` | ERROR | Every `[@key]` resolves across the manuscript ``*.bib`` union (or explicit ``bib_file`` list). |
| `validate_markdown(dir, root, strict=False, *, manuscript_files=None, extra_search_dirs=None)` | aggregate | Explicit regular-file rosters are confined to `dir`, use its root bibliography and include consumed documentation-named files; optional image roots supply project context. `None` retains authored discovery. |

Ordinary calls skip `AGENTS.md`, `README.md` and `preamble.md` in the Pandoc and
citation checks. An explicit consumed roster overrides those basename exclusions;
selected files are rendered inputs regardless of their names.

## Diagnostic codes

Every `DiagnosticEvent` emitted by `markdown_validator` carries a stable
`code` field (in addition to its free-form `message` and the coarse
`category` grouping). Codes are defined in
[`diagnostic_codes.py`](diagnostic_codes.py) and survive JSON round-trips
in `diagnostics.json`, so downstream tooling can filter or suppress
specific findings without parsing prose.

| Code                                  | Severity | Emitted by                         | What it means                                              |
|---------------------------------------|----------|------------------------------------|------------------------------------------------------------|
| `MARKDOWN.IMG_MISSING`                | ERROR    | `validate_images`                  | `![alt](path)` target not found on disk                    |
| `MARKDOWN.REF_EQUATION_MISSING`       | ERROR    | `validate_refs`                    | `\eqref{label}` has no matching `\label{}`                 |
| `MARKDOWN.LINK_ANCHOR_MISSING`        | ERROR    | `validate_refs`                    | `(#anchor)` has no matching heading or label               |
| `MARKDOWN.LINK_BARE_URL`              | WARNING  | `validate_refs`                    | Bare URL outside a Markdown link                           |
| `MARKDOWN.LINK_BAD_TEXT`              | WARNING  | `validate_refs`                    | Link text is the URL itself or otherwise non-informative   |
| `MARKDOWN.MATH_DOLLAR_DISPLAY`        | WARNING  | `validate_math`                    | Inline, nested, or unbalanced `$$`; display math must be isolated on its own line(s) |
| `MARKDOWN.MATH_BRACKET_DISPLAY`       | WARNING  | `validate_math`                    | `\[ ... \]` display math; Pandoc emits literal brackets in HTML |
| `MARKDOWN.MATH_LABEL_MISSING`         | WARNING  | `validate_math`                    | `equation` block without `\label{}`                        |
| `MARKDOWN.MATH_LABEL_DUPLICATE`       | ERROR    | `validate_math`                    | Same `\label{}` used twice                                 |
| `MARKDOWN.PANDOC_BARE_PIPE`           | WARNING  | `validate_pandoc_pitfalls`         | Bare `\|word\|` in prose -> Pandoc `\mid`                  |
| `MARKDOWN.PANDOC_TABLE_ESCAPED_PIPE`  | WARNING  | `validate_pandoc_pitfalls`         | `\|` in a Markdown table cell -> Pandoc `\mid`             |
| `BIBTEX.UNDEFINED_KEY`                | ERROR    | `validate_citations`               | `[@key]` not present in any loaded `.bib`                        |

Filter examples:

```bash
# All bare-pipe pitfalls across every project's diagnostics report
rg 'MARKDOWN\.PANDOC_BARE_PIPE' projects/*/output/reports/

# Just the unresolved citations, JSON-flavoured
jq '.events[] | select(.code=="BIBTEX.UNDEFINED_KEY")' \
    projects/*/output/reports/diagnostics.json
```

Adding a new code is non-breaking; **changing** an existing code is a
breaking change for downstream filters and must be released with notice.

## Why the pitfall / citation checks exist

* `Bare |word|` and `\|` inside table cells become `\mid` after Pandoc
  conversion. Without an explicit math font, `\mid` falls back through
  the lmroman text font (no U+2223) and produces *Missing character*
  warnings + `U+FFFD` glyphs in the PDF. The lint catches the source
  pattern; the renderer fix-up (`infrastructure/rendering/_pdf_unicode_remap.py`
  and `ensure_setmathfont`) handles glyphs that escape the lint.
* Undefined `[@key]` citations only surface as *Citation undefined*
  warnings during the natbib pass at the end of a 60-second LaTeX
  compile. The audit catches them in milliseconds against the manuscript
  ``*.bib`` union before any LaTeX runs.

## See Also

- [`README.md`](README.md)
- [`../AGENTS.md`](../AGENTS.md)
- [`../../rendering/AGENTS.md`](../../rendering/AGENTS.md) — `ensure_setmathfont`
  and `remap_prose_unicode` partner with these checks.

## Release acceptance modules

| Module | Role |
| --- | --- |
| `pdf_discovery.py` | Explicit combined-PDF discovery for canonical project names. |
| `pdf_reporting.py` | Human-readable PDF diagnostics for the canonical validation CLI. |
