```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-0-start-->
```

# Abstract {#sec:abstract}

Research groups routinely need to pitch their work — to funders, partners, or
collaborators — yet pitch decks are almost never treated as reproducible
research artifacts: they are hand-assembled in proprietary slide tools,
contain unverifiable claims, and cannot be regenerated when the underlying
facts change. `template_pitch_deck` closes that gap. It generates six
artifacts from one token-resolved content source — short, medium, and long
decks, each in both PDF and PPTX — with every numeric claim traced back to a
live introspection of the repository it describes, every `{{TOKEN}}`
substitution verified to have actually landed, and every sentence checked
against a denylist of pitch-deck clichés.

The flagship content pitches [`template_template`](../../template_template/), this
monorepo's own autopoietic meta-project, to a meta-science and
science-integrity audience — the kind of pitch an organization like the
Active Inference Institute or COGSEC would actually hand to a funder. The
rendering engine itself is new, reusable infrastructure:
`infrastructure/rendering/slide_deck.py` (ReportLab, PDF) and
`infrastructure/rendering/pptx_deck.py` (python-pptx) both consume the same
`DeckContent` model, so a PDF and a PPTX built from identical content carry
identical slide counts and identical text — verified by direct read-back of
both file formats, not by inspection.

**Keywords:** pitch deck, slide generation, reproducible research
communication, meta-science infrastructure, token validation, PPTX, PDF
rendering.

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-0-end-->
```



---



```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-1-start-->
```

# Introduction {#sec:introduction}

Every other public exemplar in this monorepo renders a manuscript: prose,
figures, citations, a combined PDF. None of them render a *pitch* — a
short-form, persuasion-oriented artifact whose job is not to document a
method but to move an audience to a decision. Pitch decks live outside the
repository's reproducibility guarantees entirely: built by hand in
proprietary tools, their claims untethered from any generator, their content
unchecked for the boilerplate language ("synergy," "disruptive," "10x") that
makes a real pitch land badly with a sophisticated audience.

`template_pitch_deck` treats a pitch deck the same way this repository treats
a manuscript: as a build artifact with a single source of truth, a validation
gate (unresolved tokens or clichéd phrasing fail the audit before any render,
never warn), and a reproducibility guarantee. Three properties make that
possible, and each gate carries proof-of-detection tests: for example,
`tests/test_cliche_lint.py::test_lint_text_detects_known_cliche` fires the
cliché gate on a deliberately generic phrase.

**One content source, six artifacts.** `manuscript/deck_content_{short,medium,long}.yaml`
define the slide-by-slide narrative at three lengths; the live token builder (`src/template_pitch_deck/deck_tokens.py`)
supplies the facts. `scripts/20_render_decks.py` resolves tokens once and calls
both renderers — `infrastructure.rendering.slide_deck.render_pdf` and
`infrastructure.rendering.pptx_deck.render_pptx` — against the identical
resolved content, so PDF and PPTX cannot drift from each other.

**Facts, not fabrication.** Every numeric claim produced by `src/template_pitch_deck/deck_tokens.py` about the
pitch subject (`template_template`) is generated from a live read of that
project's own `README.md`/`AGENTS.md` or the repository's public exemplar
roster — never hand-typed, never a plausible-sounding invented metric.
`src/template_pitch_deck/token_resolution.py` raises loudly if any `{{TOKEN}}` in the content
source has no corresponding resolved value, and a rendered artifact's
extracted text is checked to contain zero leftover `{{` literals.

**Cliché is a lint, not a vibe.** `src/template_pitch_deck/cliche_lint.py` runs a word-boundary
denylist of pitch-deck stock phrases over every resolved slide before
render. A pitch that reads as generic — regardless of how factually accurate
it is — fails the same way an uncovered line of code fails a coverage gate.
Negative control: `test_lint_text_word_boundary_avoids_false_positive_on_substring`
proves the word-boundary rule fires only on real hits, not substrings.

The remainder of this manuscript covers the deck-rendering architecture
([@sec:architecture]), the validation model ([@sec:validation]), and the
reproducibility guarantees ([@sec:reproducibility]) that let
`uv run python projects/templates/template_pitch_deck/scripts/20_render_decks.py`
produce the same six files, byte-for-byte, on any machine with this repo
checked out.

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-1-end-->
```



---



```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-2-start-->
```

# Deck Rendering Architecture {#sec:architecture}

## Content model

`infrastructure/rendering/slide_deck.py` defines the format-agnostic content
model shared by both renderers:

- `Slide` holds a title and bullets, with optional speaker notes and a
  local figure path. Its `kind` selects one of six layouts.
  - `title` opens or closes the deck.
  - `section` introduces a section.
  - `content` shows the title and bullets by default.
  - `stat` highlights a single number with a label.
  - `quote` pairs a quotation with its attribution.
  - `diagram` shows a title and a large figure, such as a Mermaid diagram.
- `DeckContent` — a deck title/subtitle plus an ordered tuple of `Slide`.
- `SlideBudget` — the three published maximum lengths (`SHORT` ≤ 11 slides,
  `MEDIUM` ≤ 38, `LONG` ≤ 58) and `filter_deck_for_budget`, a pure function
  that truncates a deck to a budget without mutating slide order or content.

## Two renderers, one model

`infrastructure/rendering/slide_deck.render_pdf` draws each slide directly
with ReportLab's canvas API onto a 16:9 page — no LaTeX/pandoc dependency,
following the same "project needs pixel-level layout control" reasoning that
led `template_newspaper` to a hand-written ReportLab engine, but implemented
as a generic, project-agnostic *format* renderer (like
`infrastructure/rendering/docx_renderer.py` or `epub_renderer.py`) rather than
a project-owned layout engine, because a slide deck — unlike a newspaper's
column geometry — is a reusable output shape any future project can consume.

`infrastructure/rendering/pptx_deck.render_pptx` builds the identical slide
sequence with `python-pptx` (an opt-in dependency:
`uv sync --group rendering-pptx`), matching title/section/content slide
handling 1:1 with the PDF path. Both paths consume one exact Helvetica
glyph-width fitter and one precomputed content-line layout from
`slide_deck.py`; neither independently estimates title width or body wrapping.
The shared preflight rejects an unfit title or content entering the protected
QR/source-footer band before an existing artifact is replaced. Both renderers
are exercised by
`tests/infra_tests/rendering/test_slide_deck.py` and
`test_pptx_deck.py`, including a direct parity test that renders the same
`DeckContent` through both paths and asserts matching PDF/PPTX title sizes,
body line breaks, and slide counts.

## Project-side content

`projects/templates/template_pitch_deck/src/` holds only pitch-deck-domain
code — loading `manuscript/deck_content_*.yaml` into `DeckContent` objects,
resolving `{{TOKEN}}` values, and linting for cliché — never layout/drawing
code. `scripts/20_render_decks.py` is the thin orchestrator that ties content
loading, token resolution, cliché linting, and the two infra renderers
together into the six published artifacts under
`output/{pdf,pptx}/`.

Medium and long split the public roster into one source-cited names-only slide
and one identically cited contract slide. The split preserves every live name
and all three original claims without shrinking presentation body text;
executable tests derive the exact roster dynamically and bind each authored
deck to its declared budget.

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-2-end-->
```



---



```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-3-start-->
```

# Content and Validation {#sec:validation}

## The flagship pitch

The shipped content pitches [`template_template`](../../template_template/) — this
monorepo's autopoietic meta-project, which introspects the repository's own
architecture and regenerates its manuscript from live counts — to a
meta-science and science-integrity audience. Every length follows the same
arc: the problem (research communication and reproducibility are
under-tooled), the solution (a two-layer, thin-orchestrator monorepo with a
90%/60% coverage floor, no-mocks testing, and multi-platform publication),
proof (real, currently-measured facts: exemplar count, coverage floors, the
publishing surface `template_template` itself already reaches), and an ask.
Medium and long variants add landscape, architecture, and roadmap detail;
long adds a full governance/confidentiality walkthrough and an appendix. In
both variants, the complete live public roster occupies its own cited slide and
the two original concrete-instance/uniform-contract claims occupy the next
slide with the same citation. Executable tests derive the exact names from
`PUBLIC_PROJECT_NAMES` and bind each authored deck to its declared budget.

The infrastructure subpackage donut also treats percentage contrast as a
validated content property. `src/template_pitch_deck/chart_rendering.py` composites each real
wedge artist over the white canvas, chooses theme-black or theme-white by WCAG
relative luminance, compares the result with the executable method constant
`4.5:1`, and fails closed below that threshold. Outside slice labels remain
black on the white background.

## Token resolution

`src/template_pitch_deck/token_resolution.py` implements the same `{{TOKEN}}` convention used by
`infrastructure/rendering/manuscript_injection.py`
(`\{\{[A-Z][A-Z0-9_]*\}\}`), scoped to `manuscript/deck_content_*.yaml`
instead of `manuscript/*.md`. `resolve_tokens` raises if any token in the
content has no matching key in the live token set from `src/template_pitch_deck/deck_tokens.py` — mirroring
`template_madlib`'s `test_all_manuscript_tokens_are_generated` pre-substitution
coverage check, adapted to deck content. `scripts/10_audit_deck_content.py`
runs this check plus the cliché lint in one pass and exits non-zero on either
class of failure; both failure modes are proven to actually fire (a
deliberately-broken fixture triggers each) before the real content is
checked clean.

## Cliché lint

The audit checks every resolved slide in all three decks before rendering.
The denylist in `src/template_pitch_deck/cliche_lint.py` includes these examples.

- synergy
- disrupt
- 10x
- game-changing
- rocket ship
- paradigm shift

The check ignores case and requires whole words. A hyphen creates a word
boundary, so a phrase like “disruptive-looking” matches “disruptive”.
The tests check that the lint catches several banned terms in one sentence
and leaves unrelated words alone.

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-3-end-->
```



---



```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-4-start-->
```

# Reproducibility {#sec:reproducibility}

`scripts/20_render_decks.py` is deterministic: given the same repository state
(`manuscript/deck_content_*.yaml`, the live tokens from `src/template_pitch_deck/deck_tokens.py`, and the
live facts `src/template_pitch_deck/deck_tokens.py` reads from `template_template`'s own files
and the public exemplar roster), two consecutive runs produce byte-identical
PDF and PPTX output. No wall-clock timestamps appear in slide content; the
only place a generation time is recorded is deck metadata, following the
`STEGANOGRAPHY_DETERMINISTIC`-style convention already used elsewhere in this
repository for reproducible builds.

```bash
uv run python projects/templates/template_pitch_deck/scripts/20_render_decks.py
# → output/pdf/template_template_pitch_{short,medium,long}.pdf
# → output/pptx/template_template_pitch_{short,medium,long}.pptx

uv run pytest projects/templates/template_pitch_deck/tests/ \
  --cov=projects/templates/template_pitch_deck/src --cov-fail-under=90

uv run python scripts/audit/check_template_drift.py --project templates/template_pitch_deck --strict
```

This project participates in the standard multi-project pipeline like any
other public exemplar (`./run.sh --project templates/template_pitch_deck --pipeline --mode core`)
and requires no LLM/Ollama stage — deck content is authored and
token-resolved, not generated at render time by a model call, which keeps
the artifact deterministic and the core pipeline Ollama-optional.

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-4-end-->
```



---



```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-5-start-->
```

# Methodology {#sec:methodology}

The deck is generated deterministically from a structured content model rather
than authored slide-by-slide.

## Deck construction

`manuscript/deck_content_{short,medium,long}.yaml` are the single source of
truth for slide content across three lengths. `src/template_pitch_deck/deck_tokens.py` resolves
live repository facts (`{{TOKEN}}` placeholders) from `template_template`'s own
`manuscript/config.yaml` and the public exemplar roster — never hand-typed
literals. `src/template_pitch_deck/render_orchestration.py` then renders the resolved model into
PDF (via reportlab) and PPTX (via python-pptx) through `scripts/20_render_decks.py`,
with both renderers consuming one shared content model.

## Validation

Three offline audits run as real gates before the deck ships:

| Check | Tool | Failure mode |
| --- | --- | --- |
| Token resolution | `src/template_pitch_deck/token_resolution.py` | any unresolved `{{TOKEN}}` fails the run |
| Cliché lint | `src/template_pitch_deck/cliche_lint.py` | any stock pitch phrase fails the run |
| Diligence citations | `src/template_pitch_deck/diligence_audit.py` | any fact-bearing slide lacking a source fails |

`scripts/10_audit_deck_content.py` runs the token and cliché checks in one pass;
`scripts/30_audit_diligence.py` enforces 100% fact-citation coverage across all
three lengths. PowerPoint/PDF slide-count parity is verified for every render.

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-5-end-->
```



---



```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-6-start-->
```

# References {#sec:references}

Across all three deck lengths, the diligence audit checks slides that use
live repository facts. Each such slide must cite its source. Title slides
are exempt. The manuscript uses a separate bibliography for cited works.

::: {#refs}
:::

```{=html}
<!--template-web-source-b20968b52501d29779c2c1172af93e2be6f7b78c1cc53529ff4bbd203a71fa45-6-end-->
```
