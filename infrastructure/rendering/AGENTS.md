# Rendering Package

## Purpose

Rendering turns manuscript sources and project outputs into publication formats:
combined PDFs, slides, web HTML, DOCX, and EPUB. It coordinates format-specific
renderers without owning validation policy or project analysis.

Stable package exports resolve on first access, following the core/validation
facade convention. Discovery and bibliography leaf imports do not initialize
`RenderManager` or optional format providers; explicit public imports still
return their original provider objects.

WebRenderer pages share one `assets/source-web-fonts.js` per output directory,
containing one deterministic native LZMA-Alone stream for the unchanged twelve
Source font bodies and full OFL notice. Preserve the native unknown-size header
and end marker. The Source-pinned local LZMA-JS adaptation and full MIT notice
travel in the asset; no font fetch, worker or new browser compression API is
needed. Bound compressed input, output and dictionary before decoding. Require
the separate exact finite output budget, complete input and unsigned final range
state; refuse truncated, over-budget and trailing streams. Every reconstructed
face still passes its original length and SHA-256 checks before font
construction. Independent native controls use the current raw
inline font API; explicit per-face transport encodings are refused.
Copy
the complete web directory, including assets, for offline/file or HTTP reading;
an HTML file alone is no longer the complete font-bearing export. The inline
`source_web_font_script()` API remains available to independent native controls.
Generic slide typography is unchanged. Shared publication uses confined atomic
writes and never follows asset symlinks; browser font hashes remain observations,
not a claim of complete native-format acceptance.

## Map

| Area | Files | Role |
| --- | --- | --- |
| Facade | `__init__.py`, `core.py`, `config.py` | Lazy stable exports, `RenderManager` and rendering configuration. |
| Security profile | `security.py` | Trusted-local and isolated untrusted subprocess options, credential-free environments, and bounded output roots. |
| PDF pipeline | `pdf_renderer.py`, `_pdf_combined_*.py`, `_pdf_title_page.py`, `_pdf_latex_helpers.py` | Combined PDF assembly, title/publishing pages, LaTeX helpers. |
| Format renderers | `slides_renderer.py`, `_slides_accessibility_ast.py`, `_slides_accessibility_composition.py`, `_slides_accessibility_contracts.py`, `_slides_accessibility_figures.py`, `_slides_accessibility_image_io.py`, `_slides_accessibility_limits.py`, `_slides_presentation_variants.py`, `_slides_accessibility_tables.py`, `_slides_accessibility_text_geometry.py`, `_slides_accessibility_raw_tex.py`, `_slides_accessibility_reveal.py`, `_slides_accessibility_reveal_controls.py`, `_slides_math_header.py`, `_slides_tex_figures.py`, `_slides_tex_tables.py`, `_slides_beamer_geometry.py`, `_slides_codelisting.py`, `_slides_framebreaks.py`, `web_renderer.py`, `_web_markdown_preprocess.py`, `_web_postprocess.py`, `_web_figure_details.py`, `docx_renderer.py`, `epub_renderer.py`, `pptx_deck.py`, `slide_deck.py`, `_slide_draw.py`, `_slide_font_encoding.py`, `_slide_figure_layout.py`, `mermaid_figure.py` | Slides, opt-in semantic accessible-slide composition and fail-closed geometry, bounded Pandoc trees, confined local-raster inspection, figure allocation and intrinsic-raster checks, writer-specific formal-content fallback, Reveal navigation/zoom controls, Beamer math-header and figure/table safe-area helpers, rendered Beamer coordinate validation, profile-aware captioned listings and archive frame splitting, HTML orchestration, web-only Markdown preprocessing (citations/theorems), deterministic HTML post-processing and structured figure-detail association, dedicated DOCX and EPUB rendering, PPTX deck rendering, slide deck helpers, and Mermaid figure rendering. |
| Pandoc filters | `_pandoc_filters.py`, `_pandoc_args.py`, `formalism.lua`, `convert_latex_images.lua`, `_beamer_allowframebreaks.lua` | `_pandoc_filters.py` resolves the repo-shipped Lua filters for every writer; `formalism.lua` numbers Definition/Proposition/Theorem/Lemma/Corollary/Remark/Axiom/Claim/Example blocks and resolves `[@def:...]`; `_pandoc_filters.py` also holds the single registry of those kinds (`FORMALISM_KINDS`) and of every cross-reference label prefix the Python validators treat as not-a-bibliography-key. `_pandoc_args.combined_pandoc_args` assembles the shared combined-edition extra args (resource-path triple, formalism filter, crossref probe, citeproc+bibliography) for the DOCX/EPUB/ebook lanes. |
| Bibliographies | `_bibliography.py`, `_pdf_combined_bibliography.py` | Shared sorted `manuscript/*.bib` discovery, repeated/symlink-path deduplication, duplicate-key rejection, Pandoc arguments, and PDF bibliography injection. |
| Manuscript source | `manuscript_discovery.py`, `manuscript_injection.py`, `_manuscript_source.py`, `manuscript_composition.py`, `render_cache.py` | Section ordering, substitutions, resolved manuscript trees, render-boundary composition evidence (`manuscript_composition.py`), and modular section caching (`render_cache.py`). |
| LaTeX support | `latex_utils.py`, `latex_package_validator.py`, `preflight.py` | Compilation and package checks; required `fvextra` wraps literal and highlighted code without rewriting its bytes or reducing font sizes. |
| LaTeX checks | `latex_discovery.py`, `latex_validation.py`, `latex_log_quality.py`, `latex_texttt.py` | `kpsewhich`/per-package discovery, required/optional package `ValidationReport`, render-log findings for overfull/underfull boxes and undefined references, and rewriting long `\texttt{}` spans into a breakable monospace macro. |
| docxplus export (opt-in) | `docxplus_export.py`, `docxplus_stage.py` | Exports a project as a conforming `.docx` that also carries its own source tree in a signed manifest. The container format is imported from upstream ([docxology/docxplus](https://github.com/docxology/docxplus)), never vendored; both modules skip cleanly when the optional `docxplus` extra is absent. |
| Ebook formats | `ebook_bundle.py`, `ebook_stage.py`, `mobi_renderer.py` | `EbookBundleManager.generate_all` ties EPUB/MOBI/DOCX plus metadata together; `ebook_stage.py` is the opt-in ebook stage orchestrator; `mobi_renderer.py` renders MOBI via a pandoc EPUB intermediate and calibre `ebook-convert`. |
| Executable bundle | `dockerfile_gen.py`, `manifest.py` | Deterministic reproducible-build Dockerfile generation (pinned base image and `uv` version) and the Stage-10 `manifest.json` of pinned numerical claims, git metadata, and build environment. |
| CLI | `cli.py` | PDF, slides, web and all-format commands. |

## Internal rendering responsibilities

- `_slides_accessibility_ast.py` handles semantic blocks and prose splitting;
  `_slides_accessibility_figures.py` owns figure sizing and captions.
- `_slides_accessibility_table_structure.py` validates table rows and spans;
  `_slides_accessibility_table_cells.py` measures content;
  `_slides_accessibility_table_widths.py` solves column constraints;
  `_slides_accessibility_tables.py` composes whole-row excerpts.
- `_slides_beamer.py` prepares Pandoc arguments, applies ordered TeX transforms,
  and rejects overflow. `SlidesRenderer` retains execution and output lifecycle.
- Slide callers import policy from `_slides_accessibility_contracts.py`,
  composition from `_slides_accessibility_composition.py`, and Reveal checks
  from `_slides_accessibility_reveal.py`.
- `_web_assets.py` owns reader assets/styles, `_web_links.py` resolves and
  validates links, `_web_io.py` uses the shared confined atomic writer, and
  `_web_postprocess.py` owns HTML/figure transformations. Existing helper import
  surfaces remain available through explicit re-exports.

HTML rewrites preserve existing permissions and leave unchanged files alone.
HTML and Beamer TeX rewrites use exclusive temporary files in the destination
folder, so a planted predictable temporary symlink cannot redirect the write.
Unsupported URI schemes fail validation even when their URL path is empty.

Archive figure frames measure the active theme's actual wrapped title box,
reserve title/baseline space, and only shrink images. Mixed raw content retains
the conservative fallback. `_archive_figure_frames.lua` runs after Crossref;
`_table_header_breaks.lua` runs after archive table pagination and before
Crossref, including the combined PDF factory. Header breaks use primitive TeX
penalties, require no macros/packages, preserve fonts and body cells, and abstain
on nested/spanned header content. Literal examples are not a rewrite surface.

## Release acceptance modules

| Module | Role |
| --- | --- |
| `combined_native_commands.py` | Pure Source command construction shared by actual combined writers/readers. |
| `manuscript_hydration_replay.py` | Reconstruct exact shared hydration bytes and every lexical token occurrence. |
| `manuscript_ordinal_anchors.py` | Exact ordinal anchors in held bytes and a complete annotated Pandoc AST. |
| `native_render_custody.py` | Rendering-owned seam through which a live native owner supplies tool custody. |
| `office_diagram_layout.py` | Complete the already declared original-diagram DOCX 4.2-inch height cap. |
| `office_mermaid_projection.py` | Project successful source-owned Mermaid figures into native Office images. |
| `office_native_projection.py` | Source-owned native Office equation and bookend layout projection. |
| `output_validation.py` | Shared read-only output-format checks for rendering and publication gates, including combined HTML and expected slide artifacts. |

## Boundaries

- Project analysis outputs are inputs; rendering must not compute project
  results.
- Rendering may call narrow validation preflight leaves, but must not import
  broad validation orchestrators.
- Rendering never imports `infrastructure.reporting` or
  `infrastructure.publishing` (`RENDERING-LAYERING-1`, enforced by
  `tests/infra_tests/rendering/test_layering.py`). A live native producer
  owner supplies Pandoc, Mermaid and TeX section custody through
  `native_render_custody.py`; without one, a nominated native reference origin
  is refused instead of rendering on the ordinary path. Shared ZIP member
  admission lives in `infrastructure.core.files.archive_members`.
- Fix manuscript syntax or artifact producers upstream; do not patch generated
  LaTeX/PDF output by hand.
- `FIGURE_WIDTH_*` values must stay bare fractions, and figure alt-text comments
  belong before `\begin{figure}`.
- PDF metadata and publishing information come from
  `projects/{name}/manuscript/config.yaml`.
- The injected `output/manuscript/config.yaml` wins over the tracked source
  copy whenever it is project-resolved — it carries the generated-ordering or
  project-resolved marker, or the source is still a `{{TOKEN}}` template whose
  tokens the injected copy has substituted
  (`validation.content.manuscript_config.is_project_resolved`). A project generator's
  substitution is never overwritten by the source template.
- Whichever copy wins, `_manuscript_source.verify_config_tokens_resolved`
  rejects a surviving `{{UPPER_SNAKE}}` token in the `config.yaml` the render
  consumes, and the render stage exits non-zero — `config.yaml` feeds the title
  page, so an unresolved token would otherwise print verbatim on the cover. A
  token inside a backtick code span is prose documenting the syntax, not a
  hydration target, and never fails a render.
- Configured title-page artwork uses `paper.cover.image`/`paper.cover.alt` or
  the parallel `book.cover.*` fields. With `metadata.tagged_pdf: true`, the
  selected cover's `alt` must be a non-empty string; validation fails before a
  prior combined PDF is replaced. The renderer requests PDF 2.0 tagging and
  catalog language through LuaLaTeX while deliberately omitting a PDF/UA
  conformance identifier. Tagged structure is not PDF/UA certification.
- A combined PDF can use the same authored `.svg` cover and figures as HTML.
  Supply self-contained vector SVGs with local fragment references and install
  `rsvg-convert` alongside the PDF tools. The combined PDF renderer resolves
  the authored figure and its alt before making a PDF graphics derivative.
  Keep embedded raster images, filters, masks and linked external resources
  out of these SVGs. Projects own their graphic inputs and the shared renderer
  owns the format conversion.
- Combined EPUB uses the same selected cover/alt pair and rejects a cover with
  missing or blank alt text before Pandoc runs. After Pandoc emits its SVG
  cover, `_epub_cover_accessibility.py` names the SVG graphic from the source
  alt, hides the nested bitmap from duplicate announcement, and the bounded
  package validator verifies XHTML/SVG image references and accessible names
  before the renderer retains the EPUB.
- EPUB package identity and container metadata are deterministic. The renderer
  gives Pandoc a placeholder, validates archive bounds before payload reads,
  then derives UUIDv5 from canonical member names and uncompressed bytes with
  only the OPF/NCX identifier values normalized out. Bibliography, body-media,
  filter, metadata, and tool changes therefore affect identity when they affect
  the effective package; identifier overrides are rejected. OPF
  `dc:identifier` and NCX `dtb:uid` agree. A valid caller
  `SOURCE_DATE_EPOCH` controls `dcterms:modified` and therefore participates in
  identity; absent or invalid values use `1980-01-01T00:00:00Z`. Ambient Git and
  wall-clock state are not consulted. Pandoc writes a fresh temporary target,
  and the final atomic ZIP rewrite preserves order, compression, comments,
  permissions, and EPUB's first uncompressed `mimetype` member while
  normalizing member timestamps.
- Body-figure alternatives come from `output/figures/figure_registry.json`,
  using either top-level `alt_text` or `metadata.alt_text`. Combined and per-section
  HTML replace Pandoc's caption-derived image alternative only when the
  rendered label and figure path exactly match the registry; blank metadata or
  a present label/path disagreement fails the render. Non-empty authored alt
  remains valid for unregistered figures and is never overwritten from the
  visible caption. The same exact registry text replaces body-image `alt`
  options only on the opt-in `metadata.tagged_pdf: true` LuaLaTeX path.
  Untagged PDFs are unchanged, and neither tagged rendering nor metadata
  injection is a claim of PDF/UA certification.
- Rebase image sources only in emitted HTML, before exact web registry matching.
  Never apply HTML image rewriting to raw Markdown, where inline/fenced code
  may contain literal image tags and paths.
- Requested bibliography processing is blocking: a nonzero native BibTeX exit
  stops before final PDF promotion. Actual compiler auxiliary requests, including
  `nocite` and included aux files, determine whether processing is required;
  merely retaining an unused `.bib` file does not.
- Keep prior published PDFs on source/compilation failure. Remove stale staging
  PDFs before each compile and never accept an old final/staging PDF as a new
  producer result. Retain diagnostics; consuming projects need no second driver.
- Figure-registry 1.2 records may add a structured `long_description` and an
  `exact_value_fallback`. The renderer associates long descriptions through
  `aria-details`, validates the exact-value identifier inventory and its safe
  `output/figures` companion paths, and emits contextual links without merging
  the concise alt, visible caption, detailed description, or numerical table.
  Older label-keyed and project-versioned registry shapes remain supported.
- Publication HTML confines wide tables, code, and displayed mathematics to
  their own keyboard-scrollable regions. The document body cannot scroll
  horizontally at reflow zoom, and full-resolution figure links have
  contextual accessible names. This is an accessibility-enhanced reader
  contract, not a WCAG conformance claim.
- Local-audit-only figures may be authored under the sibling
  `output/audit_figures/` directory and referenced as `../audit_figures/...`
  from the hydrated manuscript. PDF path normalization preserves that
  directory instead of silently mapping the asset into public
  `output/figures/`; authored alternatives remain required for unregistered
  non-decorative audit figures. Audit assets are not added to the public
  figure registry or release bundle merely because they render successfully.
- Combined PDF and HTML, Beamer and Reveal.js slides, DOCX, EPUB, and the opt-in
  ebook stage consume the same filename-sorted union of top-level
  `manuscript/*.bib` files. Repeated or symlinked paths are passed once;
  duplicate and case-only variant citation keys within or across databases
  raise before BibTeX and citeproc can choose different definitions. Do not
  concatenate or rewrite manuscript bibliography sources during rendering.
  Section-level slide decks resolve
  inline citations but suppress repeated reference lists.
- `render.slides.profile: accessible` is opt-in; `archive` remains the default
  and retains the historical renderer. Accessible mode composes both Reveal.js
  and Beamer from one Pandoc JSON AST, splits only between semantic blocks,
  bounds prose at 80 words and displayed tables at eight body rows, reserves
  at least 70% of a figure-led frame for the figure, independently max-fits it
  within the measured 80% one-line-title safe envelope, and enforces native
  title/body/figure-label floors of 28/20/16 points on an explicit 16:9 Beamer
  projection canvas. A source block that cannot
  satisfy those bounds fails with a stable `slides.*` diagnostic instead of
  shrinking or character-count splitting. Dense tables retain a contiguous
  whole-row excerpt when geometry permits. Before line-height pricing, ordinary
  prose tokens receive wide-glyph-aware physical-column minima at real TeX
  whitespace/hyphen break points. Authored inline code and shell-command tokens
  stay indivisible; shell commands may reflow only at source whitespace. Overlapping
  contiguous spans are solved jointly. If those minima exceed the frame,
  `slides.density.indivisible-table-width` fails before LaTeX with the first
  offending token and exact required/available width units. When even one
  complete row cannot fit vertically, `slides.density.indivisible-table` stops
  the paired render with exact geometry instead of publishing a diagnostic
  frame, shrinking, clipping, or fragmenting a row. Persistent frame navigation
  links the complete table and caption in canonical HTML.
  The accessible parse resolves bibliography citations before geometry is
  priced, retains citation prefixes/suffixes, and leaves cross-reference
  citations intact; a resolved mixed citation substitutes each unresolved
  cross-reference placeholder once rather than appending a duplicate debit.
  Complete prose and title packing uses the same proportional glyph/space
  metric, including section dividers. Hard line breaks, rich
  list/definition/quote structure, code-block physical lines, and supported
  `aligned`/`substack` mathematical rows contribute to horizontal and vertical
  demand. Unknown layout-affecting math, projected
  footnotes, arbitrary raw TeX outside the theorem/reference allowlist, optional
  physical math-row spacing, or unmodelled rich table-cell blocks fail with
  stable diagnostics. Notes and geometry checks apply to headings as well as
  body blocks. Loose-list paragraphs and definition-entry block boundaries are
  priced explicitly; omitted complete-table footers never consume excerpt rows.
  Projected captioned listings retain an empty caption, counter, and label while
  canonical HTML retains the complete source caption. Width diagnostics prefer
  an individually impossible column over an unrelated active span, then report
  exact span provenance when the joint constraint is the cause.
  Generated recurring display literals and unresolved cross-deck reference
  tokens require an installed `seqsplit.sty` when they need `breakseq`; archive
  mode retains its historical long-code fallback. The 20-point accessible body
  floor applies to nested lists, quotes, code listings, and algorithm stand-ins,
  not only top-level prose.
  The Beamer footer owns one fixed 25-point reservation (a 19-point line plus
  six-point bottom skip), independent of caller-selected figure-label sizing.
  Rendered geometry establishes seven regular 24-point-leading body lines at
  the 20-point floor beneath a one-line title. Compact longtable rows/rules use
  a separately calibrated eight-unit table budget, and figure percentages use
  their own title-adjusted reference envelope; neither enlarges prose capacity.
  The public 80-word and eight-row values remain ceilings, not promises that
  unusually wide prose or wrapped table rows fit. Generated
  `longtable` column widths are evaluated against the pre-environment frame-body
  width and centered there; cell-local `\\linewidth` values remain column-local.
  After compilation, accessible mode uses the rendering extra's `pdfplumber` to
  reject visible glyphs or horizontal rules that enter the declared side or
  bottom safe area. Archive mode retains its historical footer, table, and
  post-compile behavior.
  Reveal.js is the keyboard-operable, long-description-bearing presentation
  reader. Its postprocessor emits one zoom-permitting viewport, keeps skip and
  companion-navigation lanes clear at 400-percent-equivalent reflow widths,
  and prevents Space on native or ARIA button controls from also advancing a
  slide. The rendered-output gate rejects non-divider title-only frames even
  when notes, hidden content, or empty figures are present. Allowlisted raw-TeX
  formal statements retain their original Beamer source and receive an
  HTML-only semantic fallback, so neither writer silently loses the statement.
  Dense captions and complete
  tables link to the canonical manuscript HTML. Beamer remains an explicitly
  labeled untagged presentation derivative. Neither a successful render nor
  these design constraints establish WCAG or PDF/UA conformance.
- Accessible and archive Beamer single-image figures may select a bounded, source-bound panel
  manifest through `data-slide-manifest`. `_slides_presentation_variants.py`
  owns unique-key schema validation, ordered panel expansion, and the final
  embedded PDF label-size gate; `_slides_accessibility_image_io.py` owns all
  confined resource reads. Canonical manuscript figures and archive Reveal retain
  their original sources. Archive Beamer keeps one conceptual figure through
  Crossref, isolates its ordered images, and emits its complete caption once
  on following word-boundary continuation frames. The actual combined AUX
  supplies caption and local-reference numbers in strict refreshes. Keep producer label measurements bound to exact
  raster hashes, require the 16-point minimum after embedding, and preserve
  accessible paired-output cleanup on a failed scale check. Archive removes
  its invalid PDF without claiming a paired reader contract. This proves declared integrity
  and scale, not semantic completeness or accessibility conformance.
- Canonical Stage 03 rendering emits one exact `*_slides.pdf` and
  `*_slides.html` pair per eligible source only in `accessible` mode. The pair
  is transactional: both derivatives consume the same composed AST, and a
  failure in either renderer removes both public outputs. `archive` mode keeps
  its historical Beamer-required, Reveal-optional behavior. Stage 03, Stage 04,
  and Stage 05 validation must carry the effective profile and enforce that
  distinction.
- `pptx_deck.render_pptx()` normalizes OOXML ZIP-member timestamps after
  `python-pptx` saves the package. Do not remove that pass: identical decks
  must remain byte-identical, not merely content-equivalent.
- PDF slide fonts retain the standard Helvetica metrics and use a private
  WinAnsi encoding that places U+2022 at byte 149. Keep its explicit duplicate
  differences so native readers retain bullet text and positive geometry.
- Generic PDF/PPTX decks share the exact ReportLab Helvetica title metric and
  one explicit content-line plan from `slide_deck.py`. Both renderers must
  validate fitted titles, unbreakable words, and the protected footer/QR band
  before creating or replacing a target; do not reintroduce format-local
  character-count or text-box-height estimates. Diagram figures likewise use
  one aspect-preserving fit inside the shared header/footer-safe content box;
  section-divider title and rule bands must remain structurally disjoint in
  both formats. Overlapping bands are invalid geometry and fail layout
  validation. Rendering also fails when title fit is missing or slide text enters
  the protected footer band, raising `RenderingError` before any deck is
  written. Overlapping divider bands are the known-wrong layout the slide
  layout tests assert neither format can emit.
- `formalism.lua` must be applied by **every** writer that applies
  `pandoc-crossref`, and always **before** it and before `--citeproc`: the
  combined PDF (`_pdf_combined_pandoc.py`), combined DOCX and EPUB
  (`_combined_exports.py`), combined HTML (`web_renderer.py`), and the opt-in
  ebook stage (`ebook_stage.py`). Numbering must be identical across editions,
  and the filter has to consume its `[@def:...]` citations before `--natbib`
  turns them into `\citep` and ships "[?]". Add it through
  `_pandoc_filters.formalism_filter_args()`, never by hand-writing the path;
  the combined DOCX/EPUB/ebook lanes get it through
  `_pandoc_args.combined_pandoc_args`, which also carries the shared
  resource-path triple and citeproc wiring. Validate the produced numbers,
  citation text, and real destinations rather than treating command-line
  presence as evidence of rendered correctness. The real consumer regressions
  in `tests/infra_tests/rendering/test_web_fragments.py` exercise forward/back
  references, grouped/narrative citations, global counters, and split/combined
  destination ownership; `test_formalism_filter.py` covers the filter semantics.
- `_pandoc_filters.py` holds the only list of cross-reference label prefixes
  (pandoc-crossref `sec/fig/tbl/eq/lst`, the formalism kinds, and the
  externally resolved `inv/conj/alg`). The pre-render citation validator, the
  prose citation extractor and the publication audit's placeholder scan all
  read it; never add a prefix list of their own. `formalism.lua` keeps its own
  `DEFAULT_KINDS` table because it is copied and hash-bound as a single file,
  so add a kind to both together: `test_formalism_kinds.py` parses the Lua
  table, compares it with `FORMALISM_KINDS`, and runs real pandoc over one block
  of every registered kind.
- `pandoc-crossref` is an optional external binary, so a missing one warns and
  continues. `formalism.lua` ships with the repo, so a missing one **raises**
  `FormalismFilterMissingError` — degrading to unnumbered output while exiting
  zero is the failure mode that policy exists to prevent. The error is
  deliberately a `RuntimeError` so the DOCX/EPUB warning handlers cannot
  swallow it.
- `render_cache.py` is a local acceleration cache, never publication evidence.
  Its entries use path-aware keys rather than basenames, require an exact list
  of regular-file outputs, and reject malformed or unwritable cache state with
  a `RenderCacheError`. Callers must regenerate a render when the cache is
  missing or invalid.
- `WebRenderer.render(source)` produces an isolated single-source preview.
  `render_combined(complete_sources, manuscript_dir, project_name)` resolves the
  whole manuscript once, creates or replaces the exact roster of split pages
  in that global context, and produces `index.html`. A preview call is not
  required. Finalized split pages share the combined edition's formalism,
  cross-reference, citation, and footnote numbers. Keep live local anchors
  local; route unique remote anchors to their actual produced pages and
  combined-only bibliography/footnote/contents destinations to `index.html`.
  Do not replace reference-looking strings in raw HTML, scripts, styles,
  comments, code examples, or inert templates.
- Raw-LaTeX theorem-like environments (`\begin{theorem|lemma|proposition|`
  `corollary|definition}`) render in the PDF via the manuscript preamble's
  `\newtheorem` definitions. Pandoc's HTML writer cannot, so `web_renderer.py`
  rewrites them **web-only** (`_html_theorem_blocks`) into numbered, shared-counter
  `.theorem-box` Divs styled by the embedded CSS; the PDF/slides paths are
  untouched. That path still works, but it numbers PDF and web independently and
  supports no `[@label]` resolution, so the portable `::: {.definition #def:x}`
  form handled by `formalism.lua` is the preferred authoring syntax — it is the
  only one whose numbering is identical across every edition.

## Public Commands

```bash
uv run python scripts/pipeline/stage_03_render.py --project templates/template_code_project
uv run python -m infrastructure.validation.cli prerender projects/templates/template_code_project/manuscript --repo-root .
uv run python -m infrastructure.rendering.latex_package_validator
uv run python -m infrastructure.rendering.cli pdf manuscript.tex
uv run python -m infrastructure.rendering.cli slides presentation.md --format beamer
uv run python -m infrastructure.rendering.cli web manuscript.md
```

## Tests

```bash
uv run pytest tests/infra_tests/rendering -q
uv run pytest tests/infra_tests/rendering/test_slides_beamer_accessibility.py -q -m slow
uv run pytest projects/templates/template_textbook/tests/test_mermaid.py -q
```

Use `-m 'not requires_latex'` only when verifying code paths that do not need a
local TeX engine. If rendering behavior changes, run at least one real
`scripts/pipeline/stage_03_render.py` command for a public exemplar.

## Failure Triage

- Missing `*.sty`: run package validator and install the named TeX package.
- Mermaid failures: check comment syntax, stadium node closing, and Chrome/mmdc
  availability before changing fallback behavior.
- Forward-reference or math errors: inspect the first LaTeX pass and keep
  multi-pass continuation behavior unless the output file is absent.
- Missing figures: fix artifact paths or analysis producers, then rerender.

## See Also

- [`README.md`](README.md)
- [`References/README.md`](References/README.md)
- [`../validation/AGENTS.md`](../validation/AGENTS.md)

Web preprocessing uses a private temporary directory for each section and the
confined atomic writer for combined Markdown. Predictable temporary
paths are never opened or removed; failures propagate without falling back to
unprocessed source. The real-Pandoc regression probes live in
`tests/infra_tests/rendering/test_web_renderer_core.py`.

The PDF and slide wrapping headers share the same conditional `seqsplit` loader
and an unconditional `providecommand` fallback. Do not nest parameterized macro
definitions inside `IfFileExists` arguments. Compiler nonzero exits remain
failures even when TeX writes a structurally valid PDF; no log signature grants
an error waiver. Real article/Beamer and erroneous-document controls live in
`tests/infra_tests/rendering/test_latex_texttt_native.py`.

Paper frontmatter is owned by `_paper_frontmatter.py` (strict layout and held-byte
composition) and `_paper_frontmatter_render.py` (measured PDF regions and HTML
structural placement). Carry the admitted `PaperLayout` through Stage03 and the
existing RenderManager combined methods. Keep one whole-document Pandoc pass,
exact-once source partitioning, full captions and registry alternatives; reject
missing/reordered boundaries and measured overflow. Preserve no-frontmatter
behavior and original composition algorithm meanings. See
[ordered paper frontmatter](README.md#ordered-paper-frontmatter) and the focused
real-file tests in `test_paper_frontmatter.py` and
`test_paper_frontmatter_reconstruction.py`. Final native/source-current and
independent acceptance remain separate from a development fixture.

Stage 3 prepares enabled native transmission assets before project hydration can seal their visualization evidence. It preserves explicit paper-frontmatter admission and repeats the bookend write after hydration restores the manuscript tree. Skipping hydration retains the existing final bookend path.


The current exact Mermaid CLI12.2 profile is owned by [`_mermaid_v122.py`](_mermaid_v122.py)
and its separate single/ordered SDK assets. It preserves the curated licensed
font constructor before layout, used-face embedding, explicit default theme,
1400×900 native viewport and scale one, with upstream font embedding disabled.
Historical11.16 and12.0 profiles remain exact separate adapters. The standalone
caller preserves custom rectangles/backgrounds through a distinct literal
request; those values cannot borrow native fixed-profile admission. Ordinary
current-profile caches bind the actual Source lock, Node body and consumed
adapter/request/font inputs; genuine native owners always execute their call.
Run `npm run test:katex-trust` for the output-only inherited-trust regression.
Component rendering and dependency audits do not grant native or release acceptance.
