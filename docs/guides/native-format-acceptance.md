# Fresh native-format evidence

Native acceptance requires an explicitly admitted installed SDK and independently
prepared runtime, tools and providers. The [required acceptance workflow](../../.github/workflows/platform-required-acceptance.yml)
runs `infrastructure.reporting.native_installed_launcher` in three stages.
Each `native-original-cell` produces one project's evidence. A fresh
`native-reader-cell` independently checks that project. The `complete` job
reopens all Originals and reader proofs before it can admit a candidate.

The [installed-wheel guide](../development/installed-wheel-matrix.md#separate-rendering-and-native-format-evidence)
lists every required launcher and lower-level producer flag, including exact SDK
implementation/hash, host, Mermaid and PDFium selections, provider wheels, fonts
and paired EPUB inputs. A bare checkout `scripts/gates/native_formats.py`
invocation cannot supply that admission context. Preparation is separate from
execution, which remains offline core mode and performs no publication. The
lower-level `--project templates/template_code_project` selection is diagnostic;
`--timeout` retains the admission, execution and observer budget.

For a hosted reproduction, choose the target branch and `full` profile in
[Platform required acceptance](../../.github/workflows/platform-required-acceptance.yml).
Set `diagnostic` to the public exemplar basename, for example
`template_template`. The planner validates the name against the Source roster.
The selected project still runs the installed producer with all its formats
and variants. A single project cannot supply the complete union. For the
other selections, see [Root diagnostics](../maintenance/root-required-acceptance.md#reproduce-a-failure).

The producer executes the complete current core plan with cleanup and shared
infrastructure tests explicitly omitted. Cleanup omission preserves frozen
publication inputs; the root infrastructure acceptance gate owns shared tests.
Resume and incremental reuse are disabled. Canonical analysis, rendering and
validation targets must execute in order, with every selected stage freshly
succeeded. Missing tools are blocked; actual failures and timeouts remain failed.

The Linux combined LaTeX and HTML5 Pandoc/Crossref pairs share up to 1,800
seconds each, capped by the original render-stage deadline.
In [hosted run 46986616094](https://github.com/docxology/template/actions/runs/46986616094),
the Data Descriptor and Experiment Tree LaTeX baselines took 376.8 and 380.5
seconds. Their audited legs had 151.7 and 147.3 seconds remaining on the shared
600-second clock at launch. Both reached that clock, as did both audited HTML5
legs. In [hosted run 47091992552](https://github.com/docxology/template/actions/runs/47091992552),
the Experiment Tree LaTeX and HTML5 baselines took 630.1 and 627.8 seconds.
Both audited legs reached the shared 1,200-second deadline, with more than
3,500 seconds left on the enclosing stage clock. The pair allowance covers
both genuine runs, loader and filter
observations, and closing custody. This allowance also covers the source PDF
projection and the paired JSON body, metadata and hydration ordinal checks
that use the same two filter runs. The pre-Crossref parser and individual
tool calls keep the standard 600-second ceiling. The installed Original
reserves the last 30 seconds of its four-hour budget for closure and receipts.

The manual `platform-native-preflight.yml` diagnostic is bounded at 12000
seconds, still below the unchanged 14,400-second whole-operation budget. Two
hosted 900-second cold runs first measured an older bound below the lifecycle's
cost: 406-564 seconds elapsed before the supervised worker started, and neither
worker had a complete outcome when the clock expired. The 1,800-second bound is
likewise measured below the cost: the hosted required-acceptance native
inventory spent 10,264.8 seconds on its first exemplar without completing it, so
any bound below roughly 10,300 seconds ends before one exemplar can finish. The
preflight reserves 30 seconds at the launch boundary and 15 seconds at the
supervised-worker boundary so the inner owner can return, reap its worker and
retain process/cleanup/guardian receipts before the outer watcher ends. The
diagnostic remains incomplete, is not a release receipt, and never authorizes
publication. The release path's 14,400-second whole-operation budget is
unchanged.

Both native lanes run the strict rendered publication-evidence audit first
(`infrastructure.validation.cli publication-audit --rendered --strict
--require-figure-accessibility`) in the same submodule-initialized checkout, over
the scope the lane itself prepares: the preflight's representative exemplar
(`PREFLIGHT_SCOPE`) and the complete public roster for `--mode original`. The
supervised worker applies that predicate to its reference root before any stage
executes, so a stale or incomplete rendered receipt fails in seconds instead of
after the bounded native lifecycle. The gate adds no admission and skips or
weakens no native check; the lane still owns every native observation.

POSIX main-thread admission and finalization use the original real-time deadline;
the deadline exception bypasses ordinary observer error capture. Unsupported
thread/platform callers or an active caller-owned real-time timer remain blocked.
Prior signal state is restored. Post-launch evidence-write failures retain the
actual attempts in memory with exit precedence 130, 124, then 1; they cannot
become invocation exit 2. Private evidence leaves are created with held no-follow
directory descriptors and permissions 0700.

Pure public source/configuration/lock identity is frozen independently of mutable
deliverables. After regeneration settles, a separate final readiness fingerprint
binds stable deliverables. The producer emits a fresh partial receipt below
`output/readiness/`; it does not merge or rebind existing acceptance records.
Other required lanes remain unknown until their own producers supply evidence.

The versioned native execution record binds the actual installed interpreter,
worker process, complete plan and child attempts, exact source-owned artifacts,
native byte observations, tool executable bytes, version probes and real parser
and malformed-PDF negative controls. Every PDF page is freshly rasterized at
150 dpi and inspected for valid dimensions and nonuniform pixels. Raster and
font tools consume a private copy of the exact admitted PDF bytes; their command
receipts bind that input. The strict reader reconstructs all manuscript sections,
slide/reveal pairs and pitch-deck short/medium/long PDF/PPTX variants from source.
Inventory-only `validated: true` records cannot pass.

Original native stdout/stderr observations use
`template-native-tool-stream-observation-v1`: their absolute producer `path` is a
historical label, never an artifact edge or a reader-side filesystem nomination.
The ToolAPI wrapper separately binds the retained public stream bytes with exact
repository-relative `path`/`sha256`/`bytes` objects. Portable readback checks those
bytes against the versioned original hash, size, basename and decoded text after
the producer is gone. Strict closure still rejects absolute/traversal artifact
bindings and retains every wrapper, process and stream; neither transport nor
versioned observation DATA grants original execution custody.

Linux consuming-loader qualification uses an inherited read-only descriptor for
the exact held compiler output: `LD_AUDIT=/proc/self/fd/<fd>`. This avoids
[glibc's bounded audit-name buffer](https://github.com/bminor/glibc/blob/glibc-2.40/elf/dl-main.h),
which silently omits names of 255 bytes or more, including real nested stage
paths. Only the audited child inherits the descriptor; ordinary children and its
guardian do not. The v5 native process and loader lifecycle bind the descriptor
to the original compiler inode. Independent readback still requires complete
callbacks, mapped helper/body equality, the terminal roster and signed OS exit;
a short path, environment commitment or serialized descriptor alone grants no
acceptance. The descriptor closes with owned observation cleanup, without
changing the executable, compiler output, callbacks or existing clocks.

Native Mermaid keeps the caller's original timeout, capped at 120 seconds and
the real Source owner's remaining deadline. Custody, live observation, callbacks,
retention and cleanup consume that same clock; the shared observation ceiling
does not create a longer tool budget. Inline rendering requires the actual render
stage, while standalone diagram production requires its exact analysis leaf.

The finite PDF-text component compiles ordered content obligations from
the frozen, currently validated consumed manuscript bytes. Its deliberately
limited projection supports plain paragraphs, ATX headings and plain list items.
Unicode NFC, whitespace boundaries and named presentation ligatures are its
only text normalizations; numeric values, signs, units, punctuation and duplicate
occurrences remain significant. Math, citations, other markup and deck/print/book
projections remain explicit blockers. A zero supported-text collection is blocked.
The reader reconstructs the source hashes, order and policy rather than accepting
producer-supplied text obligations.

For supported PDF text, independent pdfplumber glyph observations must find each
token sequence in order. Mapped glyphs must remain inside the crop box and use at
least 9-point type. Their localized word regions in the actual 150-dpi raster
must contain visible ink under the versioned pixel policy. Rotated pages and
nonzero page origins remain unsupported geometry. Actual parser/library versions,
PDF/raster bytes, source contract and policy digests bind these narrower checks.
The strict reader reparses the PDF and recomputes the observations from admitted
pixels. This does not establish full scientific projection, heading placement,
figure fidelity, complete glyph visibility or typography quality.

Every PDF attempt requires a supervised valid-PDF positive baseline followed by
four actual valid mutants: changed numeric text, clipped text, tiny body type and
an opaque overlay over required text. A control counts only when parsing and real
raster/font tools succeed and the intended semantic, geometry or localized pixel
diagnostic appears with its original exit code. A setup exception, launch refusal,
timeout, forged observation or missing baseline cannot substitute for that result.

The basic PDF, DOCX, PPTX, projection and EPUB suites share the child runner in
[`native_fixture_control.py`](../../infrastructure/reporting/native_fixture_control.py).
Each format supplies its own ordered baseline and mutations. The parent retains
the specification, original process result, executed SDK files and observation
for each child. Replay checks the child that actually launched each converter,
parser or rasterizer. If a result fails, start with the affected
`<format>-control-<ordinal>/control-observation.json` and compare the process
result and the closure receipt in that directory. Standalone fixture runs can
reproduce a diagnostic but cannot establish the original launch identity.

## Complete Source-owned oracle requirements

The full boundary is the typed `NativeOracleSpecification` produced by
`compile_native_oracle_obligations`, not a static list saying controls are
unimplemented. It reconstructs the exact source/configuration, artifact roster,
diagram occurrences, whole control suites and required witness axes from held
Source. The strict reader requires equality with that freshly compiled graph.
The specification deliberately has no pass, fulfilled or release-authority field.

| Applicable Source artifacts | Required control families |
| --- | --- |
| Every selected PDF | `pdf`, including the declared complete scientific-source/control/replay obligation |
| Browser HTML | `html` and `html_semantic` |
| DOCX | `docx`, `docx_scientific`, and `docx_diagrams` when Source contains diagrams |
| EPUB | `epub`, `epub_scientific`, and `epub_diagrams` when Source contains diagrams |
| Manuscript slides and Reveal companions | `projection`, `pptx`, `manuscript_slides`, with the declared Reveal-specific obligations |
| Pitch short/medium/long PDF and PPTX companions | `projection`, `pptx`, `configured_pitch`; all three pairs are mandatory |
| Configured newspaper editions and storybook pages/contact sheet | `configured_print` over the complete Source-selected roster |

Original analysis/domain/hydration-to-consumed-byte lineage and portable replay
remain explicit requirements. A matching package readback, narrow text/raster
component, observed adapter status or decoded receipt cannot discharge the full
graph. Actual positive originals, every complete selected control suite, all
source-survival/layout/visual witnesses and independent Current readback must
satisfy their source-owned predicates. Unknown roles, missing axes, failed
controls, custody refusals and unsupported projections remain failures or
blockers; they cannot disappear through status adaptation.

### How the installed reader combines examples

The original supervisor retains the completed launches before closing. The
reader reopens the same mirror under a fresh run ID with its own PDFium
providers before any in-process import. Current analysis runs on a separate
mirror with a third run ID. All three share the original deadline. Only a passing
receipt for those launches can produce the hosted archive. The worker must finish
inside its shorter deadline, leaving time for the supervisor to retain the
result under the original clock.

For a diagnostic, select a single project using the workflow's diagnostic
input. This runs the original worker including its local readback. It cannot
produce a complete candidate.

In a full run the independent readers start after the original jobs pass.
Each reader calls `--mode reader --reader-cell <project-name>` with the
complete installed provider roster and an independent 14,400 second limit.
It downloads its exact Original, executes the full scientific check on a
fresh mirror, and checks the controls and both residual graphs. Only cells
with EPUB enabled forward Java and EPUBCheck into their installed workers.
The launcher verifies the child's reported digest, process exit and installed
code before uploading `reader.json`.

The final installed reader calls `--native-cell-union`. It authenticates every
producer, upload and archive against the same workflow, commit, run and
attempt. It reconstructs each ordered format contract from Source and checks
the original artifacts against the reader's independently recorded hashes.
Image occurrences and decoded pixels share one aggregate limit. The candidate
archive must contain the exact proof for every project. Handoff collects all
proofs again from the successful workflow before comparing the archive.
A local copy of a proof cannot authorize acceptance.

Each job names the same published checkout. Runtime, coverage and Root checks
use its unchanged deliverables. The reader assembles regenerated files in a
separate mirror and checks each format against that example’s actual output
fingerprint. Inspect the original worker’s inventory and the corresponding
archive member if the two disagree. A tracked report can be replaced only
when the mirror still holds the original publication bytes. Authored changes,
staged edits and files outside the authenticated output set fail the check.

Each worker records the ordered manuscript inputs for its own example, even
when none contains a Mermaid diagram. The independent reader reopens the
original inputs and scans the regenerated inputs separately. It checks each
diagram's position, order and source bytes against the matching run. The 25
workers together cover the public roster. The standalone census still scans
all 25 examples in one invocation.

Code and Textbook each run both Office capability checks on their own DOCX
and EPUB packages. Each original worker and each independent reader uses
its own Java and EPUBCheck selection. A frozen EPUBCheck bundle belongs to
the tree containing the package under observation. The full run checks all
four combinations without copying another example's published package into
a regenerated cell.

For analysis reads that span a rewrite, follow the retained content digest for
each observation. The last version on disk cannot explain an earlier read.
The reader checks the per-example EPUBCheck selection and reruns the live
suites with the same pinned model and sandbox image.

This guide describes the acceptance contract. Each run must qualify separately.
Release acceptance remains pending until the exact Source has genuine complete
workflow evidence and independently admitted reader custody. No existing receipt
is rewritten or promoted by this guidance.

### Checking counts and repeated images

Template counts each infrastructure module separately. Its reader rebuilds
the module names, package markers, file counts and total from the held source
inventory. Adding a module or Python file requires refreshing the example and
its dependents. Updating only the provenance reports leaves the counts stale.

The newspaper reader follows the page order in the edition and the image
order in each page. It compares the generated PNGs with the independently
rendered sources and checks the decoded PDF image at every placement, even
when two pages reuse the same photograph. The omission control removes one
real drawing operation. Run these focused checks from the checkout.

```bash
uv run pytest --no-cov -q .github/actions/check-browser/figure_inputs.py -k template_inventory
uv run pytest --no-cov -q .github/actions/check-browser/pdf_scripts.py -k newspaper_photos
```

## Extending a native check

Set `diagnostic` to `office` with the full profile to isolate Linux Writer and
Impress. This runs all 13 DOCX and PPTX fixtures against the packaged readers
and verifies the recorded installation before and after conversion. It also
compares Calibre and Qt package discovery with individual queries against
the same installation. A missing library, stale receipt or unexpected
diagnostic fails this job.

For a quick check of Chrome on a long page, dispatch the full profile with
`diagnostic` set to `browser`. Linux and macOS both run the native controls
for text, images, mathematics, tables and links in the installed Chrome
application. The quick check tests citation keys in the Pandoc syntax tree.
Full acceptance also mutates rendered citation identities.
Both jobs use the pinned Pandoc and math archives. The Linux job
also checks both CSS viewport widths, per-node font use, inline word
boundaries and signed text in the screenshot. Separate
inline and display probes measure the writer's math styles. An independent
page typesets the original TeX with pinned local MathJax and NewCM assets.
The reader checks the ordered glyphs, their positions and the visible ink.
For one-pixel MathJax fraction bars, each column of the snapped stroke
must contrast with the pixels immediately above and below. The browser
control also verifies that erasing only the fraction bar fails.
The diagnostic changes a minus to a plus in both prose and math. It also
exercises the pinned Mermaid adapter on a standalone diagram and the PDF,
web and portable editions of an inline diagram. Each writer must reject an
altered PNG. The job publishes no acceptance artifacts. A single-example
diagnostic still requires a current, strictly validated publication.

When Chrome reports a word offset, inspect the
[reference line](../../infrastructure/reporting/native_format_html_reference_lines.py)
first. Splitting every word into a separate text node changes kerning and
rounding. The reader groups adjacent words with the same authored style
on one physical line. It measures a separate range for each word, verifies
the physical font and total glyph count for the node, and compares each
outline against the actual screenshot. An image has a separate
[occurrence check](../../infrastructure/reporting/native_format_html_image_order.py).
Repeated files must occupy the right positions and retain their descriptions
and roles, including decorative uses.

Check [plot inputs](../../.github/actions/check-browser/figure_inputs.py)
separately from the final PNG. The Literature citation plots need both
the graph edges and the summary metrics. Confirm the original corpus
read before analysis, then follow the GML and JSON writes to the reads
in the plotting process. The Textbook case study needs the measurements
and error bars from its CSV. A matching configuration alone cannot
establish which measurements were plotted.

For a diagram, start with the [writer roster](../../infrastructure/reporting/native_mermaid_production_roles.py).
Match the raw diagram, normalized input, request and returned PNG to one
successful child process. Inspect the Node and Chrome observations before
checking [where the image appears](../../infrastructure/reporting/native_mermaid_placement.py).
The web and print readers must find the image in their own editions. Office
uses a separate reference directory, so compare its ordered diagram sources
and decoded pixels. A pitch deck can use the same image on several pages.
Each page must still agree with the configured figure.

Keep generated measurements in searchable text next to a Mermaid diagram.
The [grammar example](../../projects/templates/template_autopoiesis/manuscript/00_abstract.md)
shows how the choices combine and prints both measured counts below the
diagram. The reader can then verify each value at its own position, including
repeated values. An image match establishes which diagram was placed. It
cannot certify individual generated digits inside a rasterized label.

For a missing PDF superscript or note, run the
[printed footnote check](../../.github/actions/check-browser/pdf_scripts.py).
It measures glyph baselines, the link from the marker to the note and the
actual note text. Inspect both generated PDFs and the affected raster crops
when diagnosing a mismatch. A font subset prefix can change between two
builds of the same document. The family, size, glyph positions and painted
pixels must still match.

For a PDF equation, start with the occurrence in the Pandoc source tree.
Two copies of the same formula can occupy different lines. The
[position reader](../../infrastructure/reporting/native_format_pdf_positions.py)
matches each occurrence to its page and coordinates in the compiler's
auxiliary file. Check that file against the compiler record before comparing
the original positions with a fresh run.

XeTeX produces an XDV file with markers that identify the equation glyphs.
Those markers can change how the PDF backend rounds positions. The
[trace reader](../../infrastructure/reporting/native_pdf_math_trace.py)
checks their order and replaces just those instructions with equal-length
no-ops for a second pass through the PDF backend. This reuses the same
XeTeX layout. Keep both outputs. The marked PDF identifies each equation.
The visual PDF must match the unmarked reference and the manuscript at
every pixel on every page at 150 dpi.

The [equation reader](../../infrastructure/reporting/native_format_pdf_positioned_math.py)
also compares the glyphs, geometry and ink with an independent rendering
of each expression. For a wrapped equation, inspect the operator at the
line break and the baseline on each side. To exercise this path locally
with Pandoc, XeLaTeX and Poppler installed, run

```bash
uv run pytest --no-cov -q --timeout=120 tests/infra_tests/reporting/test_native_math_*.py
```

For a [glossary link](../../infrastructure/reporting/native_pdf_glossary_links.py),
check the Markdown term, the TeX link text, the numbered heading in the
auxiliary file and the actual PDF destination. When the term spans two
lines, both annotations must lead to the same heading.

The [slide check](../../.github/actions/check-browser/slides.py) compares
the unmarked output with an instrumented copy of the source. Position
markers can change the spacing between letters. Use that copy to identify
the source of each object. Measure positions and pixels on the original
pages and require every candidate page to match them.

Each HTML manuscript and its split sections use one complete Pandoc body
parse and one metadata parse per observer. Original, fresh Current and the
independent reader run separate pairs. A section must match the manuscript's
inputs, argv, filter executions and AST bytes. Each section still has its own
original source, projection, links and browser observations. A missing,
reordered or changed page invalidates the sequence.

The HTML reader compares original obligations to the independently resolved
Pandoc edition before attributing painted letters. This preserves the source
citation keys alongside the expanded citation, the global section numbers
and the index-only table of contents. The reader verifies local file links
against the original file bytes and the repository in `CITATION.cff`.
The off-screen skip link has its own keyboard and destination checks.

For PDF artwork, compare each manuscript image with the file selected by the
PDF writer. A project can store different images with the same name under
`manuscript/figures` and `output/figures`. Check the configured cover
separately. The independent TeX compilations must consume those exact files.
For manuscripts with a bibliography, inspect the parsed citation requests
and the auxiliary files from the first TeX pass. A document containing only
section and figure references can legitimately have no BibTeX invocation.

For an analysis figure, start with the
[project writer and its inputs](../../infrastructure/reporting/native_figure_production.py).
The [execution reader](../../infrastructure/reporting/native_execution_lineage.py)
checks successful process exits, the order of reads and completed writes,
and the retained bytes. For example, the Storybook contact sheet must consume
each rendered page in the order declared by the story. Literature charts
use the committed corpus and the offline knowledge files. A run using those
files cannot claim to have performed a fresh knowledge extraction.
The [selection check](../../infrastructure/reporting/native_oracle_selected_lineage.py)
then joins the exact output to each occurrence in the selected native format.

Code records the clock readings immediately before and after producing the
build timestamp. The reader verifies both readings in each run. When comparing
the two runs it sets aside only those clock readings, keeping the build epoch,
returned timestamp, runtime, read order and consumed manuscript bytes exact.

When adding a new writer, follow these steps.

1. Derive each expected artifact, occurrence and negative control from admitted
   source inputs in the oracle specification. Keep ordering and multiplicity.
2. Capture the original command result, source identity and output bytes. Keep
   the format-specific observations separate from the decision about coverage.
3. Rebuild the expected observations in the installed reader. For a browser
   figure, the independent page must use the original image bytes. Candidate
   pixels can never serve as the reference. Bind the actual image and geometry
   to the same occurrence before comparing local pixels.
4. Exercise an intact original, a changed value or pixel, an omitted occurrence
   and a substituted input. Verify that the complete reader rejects each change
   even when a producer reports success. Repeat on both native viewports for
   HTML, then run the unfiltered profile on the reviewed revision.

## Next steps

Use the existing [Release boundary](../maintenance/release-boundary.md) for root
promotion through exact-revision acceptance, hosted handoff, tag/release and
retrieved-asset verification. Standalone project publishing follows the
[Publication runbook](publication-runbook.md); its versions and provider outcomes
remain separate from root acceptance.
