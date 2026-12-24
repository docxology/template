# Complete-source PDF reference component

`observe_pdf_whole_reference` accepts current admitted `PDFSourceInputs`, the
original pre-filter Pandoc AST, a fresh private directory, environment, original
finite deadline and run identity. It re-parses its independently frozen Markdown
with the actual parser and requires exact AST bytes. The canonical source writer,
formalism filter, cross-reference filter, source preamble, title/layout helpers
and bibliography union produce a new reference TeX input before compilation.
A rendered producer PDF, TeX, auxiliary file or bibliography output is never the
expected source.

The component independently compiles uninstrumented and instrumented references.
Discovery and fresh final compilation each run XeTeX, BibTeX when requested,
two further XeTeX passes and the native backend. Actual dependency/font/style inputs and consumed
auxiliary/XDV bytes remain under the citation runtime's original custody.
Mathematical source fragments receive zero-glyph XeTeX shipout markers and native
marked-content IDs. Their original AST identities, contextual source offsets,
scaled-point positions and actual glyph/vector paints remain observable across
headings, repeated TOC headings, footnotes, tables and display equations. Every
page's glyphs, fonts, geometry, vectors and exact 150 dpi RGB pixels must match the
uninstrumented reference.

The math trace and the visual measurement use the same XeTeX output (XDV).
Inserting a PDF marked-content boundary can restart a text run and move
nearby glyphs by a fraction of a pixel. The first backend call keeps the
original marked output as `oracle.trace.pdf` to locate each equation. The
[XDV reader](../../infrastructure/reporting/native_pdf_math_trace.py) walks
instruction boundaries, checks each start and end against the auxiliary
shipout record and replaces just those instructions with equal-length DVI
no-ops for the visual backend. The page offsets and every other instruction
stay unchanged. The installed reader verifies the two consumed streams
in both compilation phases, checks the ordered glyph and vector correspondence
and rebuilds the retained position and paint records. A missing, changed
or extra marker fails verification.

The independent equation reader keeps each formula and both labels together
on one page. It reads each page once, checks the full label sequence and
compares the glyphs with their source occurrences. Inline justification can
stretch both spaces around a mathematical operator. Measure the two gaps
together, keep the vertical offsets and other runs rigid, and compare ink at
150 dpi without resizing. Candidate pages must still match every RGB pixel of
the complete uninstrumented reference.

TeX uses isolated private configuration/cache/library directories. Explicit
`declared_tex_dependencies` may stage bounded retained style inputs into that
private library. Each confined `tex/latex/.../*.sty` path has an exact source
artifact SHA; the aggregate is at most 8 MiB and 128 files. This is an admitted
package closure, not an installation or implicit read of a user library. Its
complete source/dependency authentication remains an enclosing obligation.

Cross-reference executable bytes are not redistributed. The source projection
retains actual original version and writer receipts plus executable SHA/size
before and after execution. Portable admission must authenticate those original
observations under complete source/SDK custody, reproduce using reader-local
admitted tools and avoid opening any original executable prefix. If that custody
cannot be established, the observation remains blocked. File and aggregate
release artifact caps remain unchanged.

This component always retains publication admission blockers for original raw
source semantic/layout identities, hydrated/domain/source provenance, figures,
complete SDK custody and portable original-process replay. A component pass is
not publication admission. Unknown transformed mathematical fragments remain
blocked rather than disappearing from the ledger. No dispatch or negative
control requirement is retired by this supplementary observer.

The bounded genuine fixture observed five original Math identities and six
native position/paint occurrences, including a repeated TOC/header identity.
Instrumented and uninstrumented three-page references matched every native
page. Original parser, writer, bibliography, compiler, backend and raster
processes exited zero. Earlier valid native table, footnote, raw-definition and
display-value mutations failed every-page glyph/pixel parity.

Preparse admission currently supports complete classic xrefs, finite indexed
streams and finite indexed Type3 glyph programs. Compressed xrefs/object streams,
incremental updates, executable Forms, patterns and unproved CMap ranges remain
unsupported. The source
component records a blocker before native page parsing or rasterization when
those structures occur; its original compiler custody is retained. The earlier
three-page witness predates this stricter parser admission and does not certify
the current complete-source path. Remaining bounded support and fresh source
proofs are required before this component can contribute to acceptance.
