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
