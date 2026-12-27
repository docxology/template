# Migrating legacy repositories to standalone conformance

This guide is the phased rollout for bringing existing and legacy `docxology/*`
repositories (public and private) to the standalone conformance contract. The
contract itself is defined in
[`docs/reference/standalone-repo-checklist.md`](../reference/standalone-repo-checklist.md)
and implemented by
[`scripts/audit/check_standalone_conformance.py`](../../scripts/audit/check_standalone_conformance.py).

The recurring fleet gaps it targets are: missing `CHANGELOG.md`,
`CONTRIBUTING.md`, `codemeta.json`, `docs/api/` (or placeholder-only API docs),
`docs/guides/`, `docs/documentation-index.md`, `docs/repository-standard.md`,
`docs/verification.md`; missing or disabled CI workflows and unpinned Actions or
unlocked `uv`; version drift across `pyproject.toml`, `CITATION.cff`,
`codemeta.json`, `.zenodo.json`, `package.json`, `VERSION`, `CHANGELOG.md`, and
the manuscript config; legacy `manuscript/` paths; and broken relative links
(including links to uncommitted `output/` figures or monorepo-root paths).

## Phase 1 — Audit read-only and capture machine-readable evidence

Run the checker from a `docxology/template` checkout against one repository or a
fleet directory:

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo /Volumes/GitVault/Username/docxology/Public/<repo> --json --output output/conformance/<repo>.json
uv run python scripts/audit/check_standalone_conformance.py --fleet /Volumes/GitVault/Username/docxology/Public --json --output output/conformance/fleet-public.json
```

Use `--visibility private` (or `visibility: private` in the target's
`compliance_profile.yaml`) for private repositories; public `CITATION.cff`
requirements are skipped while docs, manuscript, tests, versioning, and CI
still apply. The default profile is inspectable with
`--print-default-profile` (JSON output is valid YAML).

The JSON report (`schema: docxology-standalone-conformance/v1`) lists every
check with `id`, `section`, `level`, `status` (`pass`/`fail`/`warn`/`skip`),
`detail`, and `remediation` for findings. Exit code `0` means every required
check passed; `1` means at least one required failure; `--strict` also fails on
recommended warnings. Fleet output
(`schema: docxology-standalone-conformance-fleet/v1`) includes per-repo
reports plus `passed`/`failed` counts and total failures/warnings.

## Phase 2 — Fix missing files and directories

Treat required `files.*`, `dirs.*`, and `docs.*` findings as the first batch:

1. Add `README.md` (mention `docs/`, tests, license, citation), `LICENSE`,
   `CITATION.cff`, `CHANGELOG.md`, `AGENTS.md`, `CONTRIBUTING.md`, and the
   package manifest.
2. Build the `docs/` tree: `README.md`, `documentation-index.md`,
   `repository-standard.md`, `verification.md`, at least two `docs/guides/*.md`
   guides, `docs/api/README.md`, `docs/releases/`, and the manuscript files
   under `docs/manuscript/`.
3. Replace placeholder API docs (`TODO`, `TBD`, `placeholder`, `coming soon`,
   lorem ipsum, or sub-40-character content) with real module/function
   documentation and a reproducible generated `docs/api/index.md`.
4. Remove shipped-path claims for ignored files: `docs.ignored-shipped-paths`
   (required) fails when tracked Markdown using ship/track/commit/bundle/
   distribute wording claims via inline code that a path is shipped while that
   path is gitignored and untracked. Either commit the artifact or stop
   claiming it is shipped.
5. Move legacy root `manuscript/` sources to `docs/manuscript/` and keep
   rendered output under ignored `output/`. If a repository genuinely has no
   manuscript, declare it in `compliance_profile.yaml`:

```yaml
manuscript:
  not_planned: true
  not_planned_reason: "Data-only repository with no manuscript"
```

## Phase 3 — Align versions and citation metadata

`versioning.*` findings are evaluated across every present source: primary
version from `pyproject.toml`/`package.json`/`VERSION`/manuscript config, then
package `__version__`, `CITATION.cff` `version`, `codemeta.json`,
`.zenodo.json`, manuscript `paper.version`, and the newest released
`CHANGELOG.md` heading. Fix drift by choosing one version and updating all
sources in the same change. For public repositories, populate all
`CITATION.cff` fields required by the checklist (`cff-version`, `title`,
`authors`, `license`, `repository-code`, `version`, `date-released`).

Also address the metadata and lockfile rules:

- `versioning.pyproject-metadata` (recommended) — when `[project]` exists,
  validate the license field and http(s) entries under `[project.urls]`.
- `versioning.repository-url` (required when comparable GitHub URLs exist) —
  `CITATION.cff` `repository-code` and `pyproject.toml` `Repository`/`Source`
  URLs must match the GitHub origin/profile `repository_url`; `Homepage` and
  `Upstream` are ignored.
- `versioning.uv-lock` (recommended) — a `pyproject.toml` with `[project]`
  warns when `uv.lock` is missing; when present, it is verified offline with
  `uv lock --check --offline`.

## Phase 4 — Repair docs links and manuscript sources

The checker resolves every relative Markdown link in tracked Markdown outside
code fences/inline code:

- **broken** — target does not exist; fix the path or add the document.
- **root-relative** — `/docs/...` style paths are not portable; use relative
  links from the current file.
- **escape** — link resolves outside the repository root (for example
  `../../../../docs/_generated`); replace with a repo-relative target.
- **placeholder** — `figures/filename.png`, `{{...}}`, `<<...>>`, or `<...>`
  placeholder targets must be replaced with real files or removed.
- **generated** — missing targets under configured `generated_prefixes`
  (default `output/`) are reported as a recommended warning; document the
  figure-generation order or commit a registry that exists in a clean checkout.

Manuscript sources listed in `docs/manuscript/config.yaml` `files:` must exist
inside `docs/manuscript/`, be non-empty, and contain no `{{TOKEN}}` or
`<<TOKEN>>` placeholders. `references.bib` must contain BibTeX entries (`@`).
Recommended config fields are `manuscript_dir`, `publication.release_status`,
and `docs/manuscript/figures/`. A non-empty `render.formats` mapping whose
values are all `false` fails `manuscript.render-formats` (required).

## Phase 5 — Harden CI and workflow metadata

Required: at least one `.github/workflows/*.yml` workflow that invokes the test
suite (Dependabot-only or tag-release-only is not enough). Use the published
[`standalone-ci-template.yml`](../reference/standalone-ci-template.yml) as the
starting workflow and copy it into the repository. Recommended and
`--strict`-enforced:

- SHA-pin third-party Actions (`actions/checkout@<40-hex-sha>`) instead of
  mutable tags; set `ci.require_pinned_actions: true` to make this blocking.
- Use `uv sync --locked`/`--frozen` and pin `uvx` tool versions.
- Add CI checks for version consistency, API docs freshness, manuscript
  validation, and the conformance audit itself.
- Re-enable disabled workflows (for example `disabled_manually`) and verify
  with `--check-gh`, which queries the GitHub Actions API through `gh`.

Additional required CI checks:

- `ci.inherited-workflows` — inherited auto-close-on-open issue workflows
  (issues opened trigger, `issues: write`, `issues.update` closing) fail; remove
  them after provenance review.
- `ci.actions-enabled` — with `--check-gh`, repository-level GitHub Actions
  permissions must report `enabled=true`; this check is skipped offline and for
  local-only repositories. Disabled workflow states remain
  `ci.workflow-enabled`.

Repositories with a documented local-only CI policy declare it rather than
failing:

```yaml
ci:
  local_only: true
  local_only_reason: "Data-only repository; checks run manually via docs/verification.md"
```

### No-CI / Actions enablement / branch-protection checklist

- Enable Actions at the repository level and confirm `ci.actions-enabled`
  reports `enabled=true` with `--check-gh`.
- Require SHA-pinned Actions for every third-party workflow step.
- Require status checks and pull-request review on the default branch; never
  grant admin bypass for routine changes.
- A `local_only` declaration requires a non-empty reason and documented
  verification commands in `docs/verification.md`.
- Actions budget blocks (spending limits or quota failures) must be reported
  explicitly, not hidden or silently converted to `local_only`.

### Archive-only repositories

Archived repositories follow
[`ADR 007 — archive-only standalone repositories`](../architecture/adrs/007-archive-only-standalone-repositories.md):
declare `ci.local_only: true` and `manuscript.not_planned: true`, each with a
non-empty reason, in `compliance_profile.yaml`; retain the required rights and
documentation metadata (`LICENSE`, `README.md`, citation/rights records); and
have the repository owner archive the repository on GitHub.

## Phase 6 — Generate non-destructive stubs and wire the gate

For legacy repositories missing many documentation surfaces, generate minimal
stubs without overwriting anything (`--write-stubs` is an alias of `--fix`):

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --write-stubs
```

The stub writer creates only missing `README.md`, `CITATION.cff`,
`CHANGELOG.md`, `AGENTS.md`, `CONTRIBUTING.md`, `compliance_profile.yaml`, and
documentation files under `docs/`; it never replaces existing content. It does
not fabricate `LICENSE`, tests, workflows, manuscript config/bibliography, or a
generated API index — those are listed as suggestions for human completion.
Generated stubs contain explicit `TODO` markers so the audit keeps reporting
work until they are completed.

Then add the checker to the repository's own docs/CI gate (for example a step
in `.github/workflows/ci.yml`):

```yaml
steps:
  - uses: actions/checkout@<40-hex-sha>
  - name: Repository conformance
    run: uv run python scripts/audit/check_standalone_conformance.py --repo . --strict --json --output output/conformance/report.json
```

The template's own CI runs the checker contract tests
(`tests/infra_tests/project/test_standalone_conformance.py`,
`tests/infra_tests/project/test_standalone_conformance_runtime.py`,
`tests/infra_tests/project/test_standalone_conformance_repository.py`, and
`tests/infra_tests/audit/test_check_standalone_conformance_cli.py`) so the
profile, rule engine, links/CI/repository checks, and CLI cannot regress
silently.

## Phase 7 — Declare justified exceptions and verify

Record any justified exception in the target's `compliance_profile.yaml` with a
non-empty reason and optional expiry:

```yaml
exemptions:
  - id: files.required.LICENSE
    reason: "License documented in NOTICE.md"
    expires: "2027-01-01"
```

Run the final verification and record the commands/results in
`docs/verification.md`:

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo . --strict --json
uv run pytest -q
```

## Fleet batch workflow

1. Run `--fleet <base> --json --output ...` to produce one aggregate audit.
2. File or update one issue per repository with the failing check IDs from its
   `checks` array, grouped by section (files/docs, versioning, manuscript, CI,
   links).
3. Apply Phases 2–7 per repository, preferring small focused PRs; use batch
   clusters for mechanical docs/CI additions and separate PRs for version
   alignment and content migrations.
4. Re-run the fleet audit after merges and track `passed`/`failed` and
   `required_failures` counts; `--strict` additionally tracks warning burn-down.

## See Also

- [`docs/reference/standalone-repo-checklist.md`](../reference/standalone-repo-checklist.md) — rule and profile reference
- [`scripts/audit/README.md`](../../scripts/audit/README.md) — audit CLI inventory
- [`infrastructure/project/standalone_conformance/AGENTS.md`](../../infrastructure/project/standalone_conformance/AGENTS.md) — implementation module map
- [`docs/reference/standalone-ci-template.yml`](../reference/standalone-ci-template.yml) — published CI workflow template
- [`docs/architecture/adrs/007-archive-only-standalone-repositories.md`](../architecture/adrs/007-archive-only-standalone-repositories.md) — archive-only repository policy
- [`docs/guides/publishing-guide.md`](publishing-guide.md) — release and publication workflow
