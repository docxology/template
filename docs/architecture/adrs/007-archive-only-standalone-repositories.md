# ADR 007 — Archive-only standalone repositories

## Status

Accepted

## Context

Some standalone `docxology/*` repositories reach a stable end state: the study
is closed, a dataset is frozen, or only a record of a released package needs
to remain. Archive-only does not mean empty or exempt from the standalone
conformance contract. Readers still need license rights, citation metadata,
documentation of what is present, and an honest account of optional surfaces
such as a manuscript or CI.

Without an explicit policy, maintainers can fabricate placeholder manuscripts
or empty CI workflows to satisfy checks, or suppress findings with broad
exemptions. Both choices hide what the archive actually contains. GitHub
archiving also makes the repository read-only, so it is an irreversible owner
action that cannot be treated as an ordinary documentation edit.

## Decision

Treat archive-only as a declared repository state inside the standalone
conformance contract, not as a separate standard.

1. **Preserve required rights and metadata.** Keep `LICENSE` (or an accepted
   `NOTICE.md`/`COPYING` equivalent), `CITATION.cff` for public repositories,
   `README.md`, `CHANGELOG.md`, `AGENTS.md`, `CONTRIBUTING.md`, docs, tests,
   and every present version source aligned exactly as for active
   repositories. Archiving never removes attribution or license obligations.
2. **Declare absent optional surfaces instead of inventing them.** When a
   repository has no manuscript, set `manuscript.not_planned: true` with a
   non-empty `not_planned_reason` in `compliance_profile.yaml`. When CI is
   intentionally absent—for example a data-only archive whose checks run
   manually—set `ci.local_only: true` with a non-empty `local_only_reason`.
   These fields produce explicit `skip` results with reasons rather than
   silent passes.
3. **Never claim generated outputs are shipped.** Documentation must not link
   to or describe `output/` artifacts as if they exist in a clean checkout.
   Record how outputs are regenerated, or state that they are intentionally
   not shipped. Do not commit placeholder figures to imply presence.
4. **GitHub archiving is an owner action.** Maintainers record the archive
   decision in the repository, and only a repository owner archives the
   GitHub repository. Agents and CI must not attempt to archive, and changes
   must not depend on archive state to pass.
5. **Record archive status and link this ADR.** State the archive-only status
   in `README.md`, add a dated entry to `CHANGELOG.md`, and link this ADR so
   readers can distinguish intentional absences from incomplete surfaces.

## Consequences

### Positive

- Readers and downstream reusers still receive license terms, citation data,
  and reproducible checks for archived repositories.
- Absent manuscripts and CI are visible as reasoned profile declarations
  rather than disguised stubs or blanket exemptions.
- Generated-output expectations stay honest, so documentation does not point
  at files a fresh clone does not contain.

### Negative

- An archive still needs metadata and version alignment maintenance when its
  documents are edited; stale versions remain conformance failures.
- `not_planned` and `local_only` declarations can hide real gaps if their
  reasons are vague, so reviewers must insist on concrete rationale.
- The archived state on GitHub is external to the repository, so the audit
  cannot prove it and relies on the README/CHANGELOG record and an owner
  performing the archive step.

## Alternatives Considered

| Option | Reason for rejection |
| --- | --- |
| Exempt archive repositories from standalone conformance | Drops the license, citation, and documentation contract and lets metadata drift unnoticed. Narrow declarations are enough. |
| Add placeholder manuscripts or empty CI workflows | Fabricates scientific artifacts and creates green checks that test nothing. |
| Archive on GitHub first and let metadata decay | Removes attribution and license clarity, and blocks later fixes while still a repository owner action. |
| Add a separate "archived" visibility or profile | Duplicates existing `manuscript.not_planned` and `ci.local_only` declarations and introduces a second convention. |

## References

- [`docs/reference/standalone-repo-checklist.md`](../../reference/standalone-repo-checklist.md)
- [`docs/guides/standalone-repo-conformance.md`](../../guides/standalone-repo-conformance.md)
- [`docs/reference/standalone-ci-template.yml`](../../reference/standalone-ci-template.yml)
- [`infrastructure/project/standalone_conformance/AGENTS.md`](../../../infrastructure/project/standalone_conformance/AGENTS.md)
- [ADR 004: Zero-Mock Testing Policy](004-zero-mock-testing-policy.md)
- [ADR 006: Independent publication verification](006-independent-publication-verification.md)
- [Architecture Decision Records index](README.md)
