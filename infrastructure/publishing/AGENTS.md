# Publishing Module

The coordinated publication refresh v4 plan regenerates all 25 canonical public
projects. For Pitch, Autoresearch, Code, Search and Template it first runs canonical Stage 02
in the same prepared provider wave. A failed analysis stops that project's
refresh. Source-bound input and producer hashes preserve custody. Generated
ownership comes from tracked output and sheaf paths and verified artifact
manifest transitions. Rebind-only routes all 25 projects through strict
unchanged-output revalidation without analysis or rendering.

The hosted controller runs plan, locked preparation, generation, candidate,
strict verification and capture in one `run` payload under the existing fresh
unprivileged Linux execution account. Its original Git preflight precedes the phase
chain and is not repeated after the disposable candidate commit. The strict
same-owner process census, guardian, deadlines and exit predicates are unchanged.
Generation permits exactly one worker because concurrent producers under the
same execution account interfere with each other's final process census. Both
`run` and `generate` reject other worker counts before any phase or producer;
the CLI and hosted workflow default to `1`. Provider ordering is unchanged.
Evidence is created in the account's existing caller-readable artifact directory
outside Source; only the final successful payload admits a review upload.
Original diagnostics remain available after a failed phase. Inputs are explicit
CLI arguments; the account's runtime environment allowlist is unchanged.

## Purpose

The Publishing module provides tools for academic publishing workflows. It enables DOI management, citation generation in multiple formats, publication metadata extraction, and automated publishing to major academic platforms (Zenodo, arXiv, GitHub) as well as package distribution (PyPI), static-site hosting, and long-horizon multi-target archival.

## Architecture

### Core components (package root)

| Module | Role |
| --- | --- |
| `metadata/` (package; flat `_metadata_*.py` helpers remain) | Publication metadata pipeline and direct package exports from extraction/reporting implementations |
| `models.py` | `PublicationMetadata`, `AuthorRecord`, `CitationStyle` |
| `citations.py` | Citation helpers: BibTeX CLI target plus APA/MLA library helpers |
| `package.py` | Publication package creation and included-file hashes; checklist, announcement, and readiness functions live in their named modules |
| `metadata/metadata_from_config.py` | `publication_metadata_from_config`, `load_publication_release_context` — single-parse metadata + deposit context + prior DOI from `config.yaml` |
| `abstract_plaintext.py` | Plaintext abstract + cross-link footer for Zenodo/GitHub (`build_deposit_description`, `build_github_release_body`) |
| `config_doi.py` | `update_publication_doi`, `read_publication_doi`, `update_publication_after_zenodo_deposit` — comment-preserving DOI write-back (concept DOI preserved when `version_doi` is declared) |
| `release/release_workflow.py` | Unified GitHub + Zenodo + DOI + re-render orchestration |
| `release/release_workflow_zenodo.py` | Reserve-first DOI phase + `publish_zenodo_for_release` (leaf of release workflow) |
| `root_release_contract.py` | Fail-closed root tag/package/changelog identity gate; exemplar releases stay on standalone repositories |
| `publication_refresh.py`, `publication_refresh_custody.py`, `release_provider_graph.py` | Exact-Source artifact-only publication-copy refresh, current provider scheduling, confined disposable candidate and both original strict committed-tree gates; see [operator guide](https://github.com/docxology/template/blob/main/docs/maintenance/publication-refresh.md). |
| `release_plan.py`, `release_plan_transaction.py` | Exact-input coordinated Root patch, minor or calendar plan, locked SDK/manuscript bindings and retained compensating rollback; stale inputs or foreign edits refuse application. Planning and application grant no publication authority. |
| `release_acceptance.py` | Root 4+ hosted handoff admission: exact same-repository run/revision, bounded public evidence archive, aggregate receipt hash, and complete source-owned candidate profile |
| `composed_receipt.py` | `validate_composed_receipt` reads a bounded per-class acceptance receipt, requires the complete current profile at the actual Git revision, and checks each producer declaration, artifact hash and class closure. Hosted-only classes require authenticated origin-read capability; origin state distinguishes `observed` from unresolved `declared` metadata, and a resolved failed, incomplete or wrong-revision run refuses. Admission rechecks source/artifact currency and performs no publication. |
| `deposit_filename.py` | `build_deposit_filename`, `DepositPublishContext`, `deposit_context_from_config` — metadata-driven Zenodo/GitHub upload basename |
| `publication_ledger.py` | Append-only release ledger for transmission bookends |
| `release/release_pairing.py` | Structural GitHub ↔ Zenodo pairing validation |
| `transmission_bookends.py` | Generated begin/end transmission manuscript pages |
| `transmission_barcode_strip.py` | Dual-row 7-QR + Code128 strip PNG; writes `transmission_manifest.json` |
| `transmission_models.py` | Dependency-light shared transmission context model; keeps bookend/barcode modules acyclic |
| `transmission_figure.py` | Matplotlib pairing-flow diagram for bookends |
| `transmission_page_check.py` | PDF page-span gate (BEGIN page 1, END last page only) |
| `zenodo_urls.py` | `zenodo_record_url_from_doi` (no rendering import cycle) |
| `announcement.py`, `checklist.py`, `readiness.py` | Pre-publication helpers. `readiness.py`'s `completeness_score` is manuscript PUBLICATION readiness (heading/PDF/citation/figure presence), distinct from `projects/templates/template_literature_meta_analysis/src/reproducibility/`'s paper CONTENT reproducibility score — cross-reference only. |
| `executable_bundle.py` | Stage 14 executable bundle with public-roster, path, lock, and deterministic-manifest gates |
| `preflight.py` | Publication payload and credential/path preflight |
| `release/release_receipts.py` | Versioned command, release-authority, coverage-gap, and clean-checkout receipts |
| `rehearsal.py` | Offline-by-default two-run clean-checkout release rehearsal |
| `registry.py` | `PLATFORM_REGISTRY`, `list_platforms()`, `get_platform()`, `PublishingTier` — central adapter registry |
| `status_report.py` | `compile_publishing_status`, `render_status_markdown`, `render_status_block`, `update_readme_block`, `status_report_is_current` — registry + `config.yaml` → regenerable README publishing-status block |
| `reachability.py` | Opt-in live repository/DOI reachability probes used by publishing-status diagnostics; ordinary CI remains offline |
| `credential_check.py` | `PROBES`, `run_probe`, `check_all`, `format_results` — read-only, non-destructive verification that publishing credentials authenticate |
| `upload_runner.py` | `UploadTargets`, `CORE_UPLOADERS`, `OPTIONAL_UPLOADERS`, `select_jobs`, `run_uploads` — reusable multi-platform upload dispatch (dry-run by default; per-platform failure never aborts the batch) |
| `metadata/metadata_export.py` | `build_citation_cff`, `build_codemeta` / `build_codemeta_json`, `build_zenodo` / `build_zenodo_json`, `write_metadata_files`, `write_metadata_for_config_path` — generate `CITATION.cff`, `codemeta.json`, and `.zenodo.json` from a parsed `manuscript/config.yaml`, with `paper` fields taking precedence and a complete `book`-schema fallback (optional `released_date` for byte-stable output) |
| `standalone_mirror.py` | `sync_exemplar`, `populate_mirror_tree` — mirror a roster-admitted public exemplar with retained publication evidence and explicit reviewed source removals; tracked public project/resource providers are materialized through confined reads. Source/provider admission (`clean_source_revision`, `declared_repository`, `tracked_relative_paths`, committed-inventory verification) is `_standalone_mirror_source.py`; committed-export/receipt parity (`_assert_source_current`, `validate_publication_commit`) is `_standalone_mirror_verify.py` |
| `standalone_install_projection.py`, `standalone_install_lock.py` | Opt-in versioned standalone installation projection and independent reconstruction: exact schema-2 originals stay separate from Git-pinned installation fields; see [`standalone-install-projection.md`](https://github.com/docxology/template/blob/main/docs/guides/standalone-install-projection.md) |
| `publication_tree.py` | Destination-bound ownership, exact reviewed removal plans, retained quarantine and no-clobber rollback. Managed export parity is separate from preserved publication evidence and whole-tree parity; see [`publication-removals.md`](https://github.com/docxology/template/blob/main/docs/guides/publication-removals.md) |
| `metadata/metadata_export_cli.py` | `main` — `metadata-export` CLI writing the citation/archival metadata files for a project (`python -m infrastructure.publishing.metadata.metadata_export_cli metadata-export --project <name>`) |
| `infrastructure/metadata/metadata_package.py` | Shared metadata package builder; publishing consumers import this canonical rendering-safe leaf directly |
| `metadata/metadata_stage.py` | `run_metadata_package` — thin stage orchestrator: resolve project, load config, build ebook metadata, write the package into `output/metadata/` |
| `export_bundle.py` | `export_for_publishing`, `main` — bundle a project's `output/` PDFs / ebooks / metadata into a timestamped import package with `manifest.json` and a `latest` symlink for the `docxology/publishing` repo |
| `repro_bundle.py` | `build_repro_bundle`, `build_public_repro_bundles`, `verify_repro_bundle`, `collect_entries`, `build_manifest_dict`, `BundleEntry`, `VerifyReport` — hermetic reproduction-bundle builder/verifier emitting a deterministic `repro_manifest.json`; bundle construction first validates the source artifact manifest against its lifecycle-authorized stable inventory, and verification fails closed on any missing or changed file. `verify_repro_bundle` is implemented in `_repro_bundle_verify.py` (`collect_schema_findings`, `collect_expected_kinds`, `collect_entry_findings`, `collect_cardinality_findings`) and re-exported from `repro_bundle`. This is artifact-hash byte-reproducibility (a build/CI concept), distinct from `projects/templates/template_literature_meta_analysis/src/reproducibility/`'s methodological/workflow completeness scoring (a paper-content concept) — cross-reference only. |
| `http_constants.py` | `REQUEST_TIMEOUT` — shared default outbound HTTP timeout (30s) for publishing platform clients |
| `cli.py`, `publish_cli.py`, `archival_cli.py` | CLI entry points |

### Local publishing exports

`export_for_publishing()` accepts bare or qualified project names and preserves
managed project leaf links. Project-name traversal, intermediate directory
escapes, and output/config/artifact links outside the selected project are
rejected. Confined source reads use held directory descriptors and no-follow
opens, including during copying, so a source symlink swap cannot redirect the
read. This requires OS support for no-follow descriptor-relative opens and fails
closed when unavailable.

Each export allocates a fresh bundle even when timestamps collide. Manifest
hashes and sizes describe the copied bytes, and `latest` is replaced atomically
only after a complete bundle exists. The caller selects a trusted destination;
this contract does not sandbox hostile concurrent mutation of destination
ancestors. No remote publication occurs through this export helper.

### Platform subpackages

| Subpackage | Role |
| --- | --- |
| [`zenodo/`](zenodo/) | [Zenodo REST Deposit API](https://developers.zenodo.org/) — `ZenodoClient`, `publish_to_zenodo` |
| [`github/`](github/) | GitHub Releases API — `create_github_release` |
| [`arxiv/`](arxiv/) | Local arXiv tarball preparation — `prepare_arxiv_submission` |
| [`pypi/`](pypi/) | PyPI / TestPyPI distribution — `PyPIAdapter` |
| [`static_site/`](static_site/) | Static-site hosting adapters — `GitHubPagesAdapter`, `CloudflarePagesAdapter`, `NetlifyAdapter`, `get_adapter()` |
| [`archival/`](archival/) | Multi-target long-horizon archival providers — `ZenodoProvider`, `IPFSPinataProvider`, `IPFSWeb3StorageProvider`, `SoftwareHeritageProvider` (proper subpackage; the flat `archival.py` shim was removed once it became the sole source of truth) |

### pypi/ — PyPI / TestPyPI publishing

`infrastructure.publishing.pypi` is a build then check then upload pipeline for Python package distribution.

| Symbol | Module | Role |
| --- | --- | --- |
| `PyPIAdapter` | `pypi/adapter.py` | Canonical prepared platform preview or exact TestPyPI transfer/retrieval/installed smoke |
| `run_pypi_release` | `pypi/adapter.py` | Canonical platform admission preview or exact TestPyPI transfer/retrieval/installed smoke |
| `verify_candidate_wheel` | `pypi_release.py` | Explicit original SHA-bound wheel with source-owned offline locks and real installed functional smoke |
| `PyPIConfig` | `pypi/models.py` | `token`, `test`, `repository_url`, `timeout` |
| `PyPIResult` | `pypi/models.py` | `status`, `package_name`, `version`, `url`, `wheel_files`, `sdist_files`, `error`, `timestamp_utc` |

**Environment variables:**

- `PYPI_TOKEN` — production PyPI API token (username `__token__`).
- `TEST_PYPI_API_TOKEN` — canonical TestPyPI token; `TESTPYPI_TOKEN` remains supported by the adapter.

Both are resolved automatically from `os.environ` when `config.token` is `None`. Pass `env=` to `PyPIAdapter` for hermetic tests without real env vars.

**Usage:**

```python
from infrastructure.publishing.pypi import PyPIAdapter, PyPIConfig

adapter = PyPIAdapter(PyPIConfig(test=True))  # reads TESTPYPI_TOKEN
result = adapter.publish(Path("."), dry_run=False)  # real upload
print(result.url)  # https://test.pypi.org/project/.../

# Equivalent canonical sandbox one-liner
from infrastructure.publishing.pypi import run_pypi_release

result = run_pypi_release(Path("."), test=True, dry_run=False)
```

`pypi_release.py` owns the canonical source-bound `run_test_pypi_release` sandbox workflow consumed by the operating adapter. `verify_candidate_wheel` verifies an explicit original wheel hash offline. A transfer or installed-smoke receipt does not establish full program readiness. Production adapter promotion stays blocked pending its separately reviewed release contract. The obsolete destructive build and unbound upload/index verification routes are retired.

### static_site/ — Static-site hosting adapters

`infrastructure.publishing.static_site` provides a uniform `deploy(dry_run=True)` interface for three hosting platforms, selected via `SiteHosting` enum and the `get_adapter()` factory.

| Class | Module | Mechanism | Credentials |
| --- | --- | --- | --- |
| `GitHubPagesAdapter` | `static_site/github_pages.py` | Ordinary `git push` to a validated Pages branch; update-only content preserves prior published files | Explicit token supplied through a temporary scoped askpass helper; token-free HTTPS remote |
| `CloudflarePagesAdapter` | `static_site/cloudflare_pages.py` | `wrangler pages deploy` CLI | `CLOUDFLARE_API_TOKEN` |
| `NetlifyAdapter` | `static_site/netlify.py` | `netlify deploy` CLI | `NETLIFY_AUTH_TOKEN` |

**Factory:**

```python
from infrastructure.publishing.static_site import SiteDeployConfig, SiteHosting, get_adapter

config = SiteDeployConfig(
    hosting=SiteHosting.GITHUB_PAGES,
    site_dir="output/docs",
    repo="owner/repo",
    branch="gh-pages",
)
adapter = get_adapter(config)  # returns GitHubPagesAdapter
result = adapter.deploy(dry_run=True)
print(result.status, result.url)
```

`STATIC_SITE_ADAPTERS` is a `dict[SiteHosting, type]` mapping all three entries; import directly from `infrastructure.publishing.static_site` when iterating the registry. Every adapter's `deploy()` returns `SiteDeployResult(hosting, status, url, error, timestamp_utc)` and never raises on deployment failure.

### archival/ — Multi-target archival subpackage

`infrastructure.publishing.archival` is now a proper subpackage (previously a single flat file). The flat `archival.py` shim at the package root has been removed; `import infrastructure.publishing.archival` resolves directly to the package.

| Symbol | Module | Role |
| --- | --- | --- |
| `archive_publication` | `archival/orchestrate.py` | Top-level multi-provider runner |
| `ZenodoProvider` | `archival/providers.py` | Zenodo archival mirror (empty-metadata deposition) |
| `IPFSPinataProvider` | `archival/providers.py` | Content-addressed IPFS via Pinata |
| `IPFSWeb3StorageProvider` | `archival/providers.py` | Content-addressed IPFS via Web3.Storage |
| `SoftwareHeritageProvider` | `archival/providers.py` | Software Heritage save-code-now |
| `ArchivalReceipt` | `archival/models.py` | Per-provider deposit result |
| `ArchivalRun` | `archival/models.py` | Aggregate run (`all_ok`, `failed`, `to_dict()`) |
| `load_credentials` | `archival/orchestrate.py` | Env-var credential loader |

Prefer importing from the subpackage (`infrastructure.publishing.archival`) for new code. See [`archival/README.md`](archival/README.md) and [`archival/AGENTS.md`](archival/AGENTS.md) for the full provider reference.

### registry.py — Platform registry

`infrastructure.publishing.registry` is the single source of truth for every publishing platform adapter.

| Symbol | Role |
| --- | --- |
| `PLATFORM_REGISTRY` | Immutable tuple of all `PlatformInfo` entries, in definition order |
| `list_platforms(tier=, tag=)` | Filter-aware registry query |
| `get_platform(name)` | Lookup by name; raises `KeyError` if unknown |
| `first_class_platforms()` | Convenience: `FIRST_CLASS` tier only |
| `documented_platforms()` | Convenience: `DOCUMENTED` tier only |
| `PublishingTier` | `str` enum — `FIRST_CLASS` (implemented, tested) vs `DOCUMENTED` (future) |
| `PlatformInfo` | Frozen dataclass: `name`, `tier`, `description`, `adapter_module`, `adapter_class`, `env_vars`, `requires_network`, `supports_dry_run`, `tags` |

**Current registry contents (13 first-class):**

| Name | Tier | Adapter class | Tags |
| --- | --- | --- | --- |
| `zenodo` | first_class | `ZenodoProvider` | archival, doi, academic |
| `github` | first_class | — | release, software |
| `arxiv` | first_class | — | academic, preprint |
| `pypi` | first_class | `PyPIAdapter` | package, software |
| `ipfs_pinata` | first_class | `IPFSPinataProvider` | archival, ipfs, decentralized |
| `ipfs_web3storage` | first_class | `IPFSWeb3StorageProvider` | archival, ipfs, decentralized |
| `software_heritage` | first_class | `SoftwareHeritageProvider` | archival, source-code |
| `github_pages` | first_class | `GitHubPagesAdapter` | static_site, docs |
| `cloudflare_pages` | first_class | `CloudflarePagesAdapter` | static_site, hosting |
| `netlify` | first_class | `NetlifyAdapter` | static_site, hosting |
| `huggingface_hub` | first_class | `HuggingFaceHubAdapter` | ml, dataset |
| `osf` | first_class | `OSFAdapter` | academic, open-science |
| `alphaxiv` | first_class | `AlphaXivAdapter` | academic, preprint, ai-track |

```python
from infrastructure.publishing.registry import get_platform, list_platforms, PublishingTier

info = get_platform("pypi")
print(info.env_vars)  # ('PYPI_TOKEN', 'TESTPYPI_TOKEN')

static = list_platforms(tag="static_site")
print([p.name for p in static])  # ['github_pages', 'cloudflare_pages', 'netlify']

first_class = list_platforms(tier=PublishingTier.FIRST_CLASS)
```

### status_report.py — README publishing-status block

`infrastructure.publishing.status_report` turns the platform registry (which platforms exist) plus a project's `manuscript/config.yaml` (what has been published) into a compact, regenerable Markdown block for the project README. The committed block encodes only **durable** publication state — DOIs, repository, and release identifiers from config — never machine-specific credential presence (that is `credential_check.py`'s job). The block is delimited by stable HTML-comment markers so it can be rewritten without disturbing surrounding prose.

Every `projects/templates/*` exemplar carries this block under a `## Publication and rendering` heading (rolled out 2026-06-30). It is **enforced, not just conventional**: `infrastructure.project.drift.checks_exemplar.check_publishing_status_block_current` runs `status_report_is_current()` for every exemplar inside `scripts/audit/check_template_drift.py`, which CI and the pre-push hook run with `--strict` — a missing or stale block fails the gate.

| Symbol | Role |
| --- | --- |
| `compile_publishing_status(project_root, *, config_path=None, published=None)` | Build a `PublishingStatusReport` from `config.yaml` + the registry; `published` is a `{platform: url}` map that upgrades rows to PUBLISHED (it only ever upgrades) |
| `render_status_markdown(report)` | Render the inner Markdown (no markers) |
| `render_status_block(report)` | Render the full marker-wrapped block |
| `update_readme_block(readme_text, report, *, init_after_heading=None)` | Replace the block in README text → `(new_text, changed)`; inserts after `init_after_heading` when markers are absent (raises if neither present) |
| `status_report_is_current(readme_text, report)` | True when the README block matches the compiled report |
| `PublishingStatusReport`, `PlatformStatus` | Frozen result dataclasses; `report.published_count` counts PUBLISHED rows |
| `PublicationState` | `str` enum — `PUBLISHED` (durable identifier exists) / `AVAILABLE` (adapter implemented + locally verifiable) / `PLANNED` (documented intent only) |

Markers (do not hand-edit text between them):

```text
<!-- PUBLISHING-STATUS:START (generated by infrastructure.publishing.status_report) -->
...generated table...
<!-- PUBLISHING-STATUS:END -->
```

```bash
# Print the block to stdout
uv run python -m infrastructure.publishing.status_report --project projects/templates/template_gold_refinement

# Write it into the README (insert after a heading on first write)
uv run python -m infrastructure.publishing.status_report --project <path> --write \
  --init-after "## Publication and rendering"

# CI gate: exit non-zero if the README block is missing or stale
uv run python -m infrastructure.publishing.status_report --project <path> --check

# Mark extra platforms published from an upload receipt
uv run python -m infrastructure.publishing.status_report --project <path> --write \
  --published ipfs_pinata=https://gateway/ipfs/Qm... huggingface_hub=https://huggingface.co/datasets/...
```

CLI flags: `--project` (required), `--config`, `--readme`, `--write`, `--check`, `--init-after`, `--published name=url ...`.

### credential_check.py — read-only credential verification

`infrastructure.publishing.credential_check` answers *can we actually publish?* reproducibly. For each platform that exposes a read-only identity endpoint it sends a single GET with the configured token and reports whether the credential authenticates. It never writes, uploads, or mutates anything, and never prints token values — only HTTP status and public identity fields (login, account name).

| Symbol | Role |
| --- | --- |
| `PROBES` | Probe catalogue (`PlatformProbe` tuple): github, huggingface_hub, osf, ipfs_pinata, zenodo, netlify, cloudflare_pages, gumroad, leanpub, stripe, plus pypi (no endpoint) |
| `run_probe(probe, env, *, override_base=None)` | Probe one platform → `ProbeResult`; `override_base` redirects scheme+host for tests |
| `check_all(env=None, *, only=None, override_base=None)` | Probe every catalogued platform with credentials present; `env` defaults to `os.environ` |
| `format_results(results)` | Human-readable summary table |
| `ProbeResult` | `name`, `status`, `http_status`, `identity`, `env_var`, `detail`; `.ok` is True when `status == "pass"` |

`ProbeResult.status` is one of `pass` / `fail` / `skipped` (no credential present) / `no-endpoint` (pypi — token is validated only at upload time). The first present env var in each probe's tuple wins.

```bash
# Probe every platform whose credential is present (reads os.environ)
uv run python -m infrastructure.publishing.credential_check

# Restrict to a few platforms, loading KEY=VALUE lines from a file first
uv run python -m infrastructure.publishing.credential_check --only github zenodo --env-file .env
```

The CLI exits 1 if any *present* credential fails (a missing credential is `skipped`, not a failure).

### upload_runner.py — multi-platform upload dispatch

`infrastructure.publishing.upload_runner` houses the per-platform upload helpers and batch orchestrator extracted from `scripts/publish/upload_gold_refinement.py` (now a thin CLI). Every uploader is dry-run by default and returns a plain `dict` receipt; a failure in one platform is captured, never raised, so a batch always completes.

| Symbol | Role |
| --- | --- |
| `UploadTargets` | Frozen inputs shared across uploaders: `project_root`, `pdf`, `web_dir`, `hf_repo_id`, `github_repo`, `osf_title`, `site_id="project-site"` |
| `CORE_UPLOADERS` | Run by default: `pinata`, `huggingface`, `osf`, `testpypi` |
| `OPTIONAL_UPLOADERS` | Opt-in (real release / CLI deps): `github`, `netlify`, `cloudflare` |
| `select_jobs(*, only=None, include_github=False, include_static=False)` | Resolve the ordered uploader set for a run |
| `run_uploads(targets, *, jobs, commit, env=None)` | Run each uploader, capturing per-platform errors → `UploadRun` |
| `UploadRun` | `mode` (`"DRY-RUN"` / `"REAL UPLOAD"`), `results` (`{name: receipt}`); `.ok` is True when no receipt has `status == "error"` |

`commit=False` (the default through every uploader) keeps the batch in dry-run; pass `commit=True` for real uploads. Credentials are read from the supplied `env` mapping (default `os.environ`).

```python
from pathlib import Path
from infrastructure.publishing.upload_runner import UploadTargets, run_uploads, select_jobs

targets = UploadTargets(
    project_root=Path("projects/templates/template_gold_refinement"),
    pdf=Path("output/templates/template_gold_refinement/pdf/template_gold_refinement_combined.pdf"),
    web_dir=Path("output/templates/template_gold_refinement/web"),
    hf_repo_id="ActiveInference/template_gold_refinement",
    github_repo="owner/template_gold_refinement",
    osf_title="Gold Refinement",
)
run = run_uploads(targets, jobs=select_jobs(), commit=False)  # dry-run core uploaders
print(run.mode, run.ok, run.results)
```

### Canonical imports

Import publishing clients and adapters from `zenodo/`, `github/`, `arxiv/`,
`pypi/`, `static_site/`, `huggingface/`, `osf/`, and `archival/` directly.
The package root exports its declared public API from these implementation homes.
The removed `api.py` and `platforms.py` modules do not resolve; migrate their
imports to the appropriate subpackage. Platform discovery belongs in `registry.py`.

## Public API index

| Module | Symbols | Env / credentials |
| --- | --- | --- |
| `zenodo/` | `ZenodoClient`, `ZenodoConfig`, `DepositionResult`, `PublishResult`, `publish_to_zenodo`, `publish_new_version_to_zenodo` | caller-provided token; `sandbox=True` default |
| `github/` | `create_github_release` | `GITHUB_TOKEN` |
| `arxiv/` | `prepare_arxiv_submission` | — (local tarball only) |
| `pypi/` | `PyPIAdapter`, `PyPIConfig`, `PyPIResult`, `run_pypi_release` | `PYPI_TOKEN` (prod), `TESTPYPI_TOKEN` (test) |
| `static_site/` | `GitHubPagesAdapter`, `CloudflarePagesAdapter`, `NetlifyAdapter`, `get_adapter`, `SiteDeployConfig`, `SiteDeployResult`, `SiteHosting` | `GITHUB_TOKEN`, `CLOUDFLARE_API_TOKEN`, `NETLIFY_AUTH_TOKEN` |
| `huggingface/` | `HuggingFaceHubAdapter`, `HuggingFaceConfig`, `HuggingFaceResult`, `HFRepoType` | `HUGGINGFACE_TOKEN` / `HF_TOKEN` |
| `osf/` | `OSFAdapter`, `OSFConfig`, `OSFResult` | `OSF_TOKEN` |
| `alphaxiv/` | `AlphaXivAdapter`, `AlphaXivConfig`, `AlphaXivClient`, `AlphaXivResult`, `AlphaXivError`, `validate_ai_disclosure`, `parse_upload_instructions` | `ALPHAXIV_API_KEY` / `ALPHAXIV_TOKEN`; config `publication.alphaxiv.ai_disclosure` |
| `config_alphaxiv.py` | `read_alphaxiv_config`, `alphaxiv_new_version_of`, `build_alphaxiv_config`, `update_alphaxiv_state` | — |
| `archival/` | `archive_publication`, `load_credentials`, `ZenodoProvider`, `IPFSPinataProvider`, `IPFSWeb3StorageProvider`, `SoftwareHeritageProvider` | `ZENODO_API_TOKEN`, `PINATA_JWT`, `WEB3_STORAGE_TOKEN` |
| `registry.py` | `PLATFORM_REGISTRY`, `list_platforms`, `get_platform`, `first_class_platforms`, `documented_platforms`, `PublishingTier`, `PlatformInfo` | — |
| `status_report.py` | `compile_publishing_status`, `render_status_markdown`, `render_status_block`, `update_readme_block`, `status_report_is_current`, `PublishingStatusReport`, `PlatformStatus`, `PublicationState` | — (reads `manuscript/config.yaml`) |
| `credential_check.py` | `PROBES`, `run_probe`, `check_all`, `format_results`, `PlatformProbe`, `ProbeResult` | per-platform tokens (read-only probes) |
| `upload_runner.py` | `UploadTargets`, `UploadRun`, `CORE_UPLOADERS`, `OPTIONAL_UPLOADERS`, `select_jobs`, `run_uploads`, `upload_alphaxiv` | `PINATA_JWT`, `HUGGINGFACE_TOKEN`/`HF_TOKEN`, `OSF_TOKEN`, `TESTPYPI_TOKEN`, `GITHUB_TOKEN`, `NETLIFY_AUTH_TOKEN`, `CLOUDFLARE_API_TOKEN`, `ALPHAXIV_API_KEY`/`ALPHAXIV_TOKEN` |
| `executable_bundle.py` | `bundle_project` | — |
| `preflight.py` | `publishing_preflight` | — |
| `release/release_receipts.py` | `ReleaseMetadataReceipt`, `CommandReceipt`, `CleanCheckoutReceipt`, `CoverageGapSnapshot`, `SubprocessPolicyReceipt` | — |
| `rehearsal.py` | `build_clean_checkout_plan`, `run_clean_checkout_rehearsal` | — |
| `cli.py` | `main`, `publish_zenodo_command`, `extract_metadata_command`, ... | `--token`, `ZENODO_SANDBOX_TOKEN` or `ZENODO_PROD_TOKEN`, then `ZENODO_TOKEN` |
| `publish_cli.py` | `main` | `--token`, `--repo`, `--tag`, `--name` |
| `scripts/publish/publish_project_release.py` | `run_release_workflow` (via thin script) | `--project`, `--tag`, `--repo`, GitHub + Zenodo tokens; optional `--alphaxiv` + `ALPHAXIV_API_KEY` |
| `archival_cli.py` | `main`, `_build_providers` | `--commit` for real deposits |
| `citations.py` | `generate_citation_*`, `format_authors_apa`, `format_authors_mla` | — |
| `pypi_release.py` | `run_test_pypi_release` (manual TestPyPI build/upload/install implementation; not pytest) | `TEST_PYPI_API_TOKEN` via `scripts/publish/test_pypi.py` |

Archival Zenodo deposits use empty deposition metadata (bundle mirror). Rich metadata paths: `publish_to_zenodo` and `cli.publish_zenodo_command`.

## Import ownership

Publishing clients and adapters have one implementation home. Do not restore
removed flat import modules or add aliases for renamed APIs. Update callers,
tests, and current documentation together when an API moves.

The prefix-family modules live in `metadata/` and `release/`; transmission
modules live in `infrastructure.transmission`. TestPyPI workflow helpers remain
implemented in `pypi_release.py`. Release history records previous locations
and removal dates without making those locations current APIs.

## Future (deferred)

- Metadata subpackage consolidation
- HuggingFace Hub: Git-LFS path for files above the inline commit ceiling; structured model/dataset cards
- OSF: nested folder uploads, registration + DOI minting, child components
- alphaXiv: Human-written Track submission path, private-paper save, metadata edit, withdrawal/takedown (currently only AI Track publish, upload, and versioning via MCP are wired)

## Key features

### Metadata extraction

```python
from infrastructure.publishing import extract_publication_metadata

metadata = extract_publication_metadata([Path("manuscript.md")])
```

### Citation generation

```python
from infrastructure.publishing import (
    generate_citation_bibtex,
    generate_citation_apa,
    generate_citation_mla,
)

bibtex = generate_citation_bibtex(metadata)
```

### Publishing to platforms

```python
from infrastructure.publishing import (
    publish_to_zenodo,
    prepare_arxiv_submission,
    create_github_release,
)

result = publish_to_zenodo(metadata, files, access_token)
assert isinstance(result.doi, str)
arxiv_package = prepare_arxiv_submission(Path("output/"))
url = create_github_release("v1.0", "Release 1.0", "Notes", files, token, "owner/repo")
```

### PyPI / TestPyPI publishing

```python
from infrastructure.publishing.pypi import PyPIAdapter, PyPIConfig

adapter = PyPIAdapter(PyPIConfig(test=True))  # reads TESTPYPI_TOKEN
result = adapter.publish(Path("."), dry_run=False)  # real TestPyPI upload
print(result.url)

# Canonical sandbox one-liner
from infrastructure.publishing.pypi import run_pypi_release

result = run_pypi_release(Path("."), test=True, dry_run=False)
```

### Static-site deployment

```python
from infrastructure.publishing.static_site import (
    SiteDeployConfig,
    SiteHosting,
    get_adapter,
)

config = SiteDeployConfig(
    hosting=SiteHosting.CLOUDFLARE_PAGES,
    site_dir="output/docs",
    site_id="my-docs",  # Cloudflare project name / Netlify site ID
)
result = get_adapter(config).deploy(dry_run=False)
print(result.url)
```

### Unified release (GitHub + Zenodo + DOI to render)

```python
from pathlib import Path

from infrastructure.publishing.release.release_workflow import ReleaseRequest, run_release_workflow

result = run_release_workflow(
    ReleaseRequest(
        repo_root=Path("."),
        project_name="template_code_project",
        tag="v2.0.0",
        github_repo="owner/template",
        github_token="ghp_...",
        zenodo_token="...",
        sandbox=True,
    )
)
print(result.doi, result.receipt_path, result.pdf_sha256)
```

### Transmission bookends

```python
from pathlib import Path

from infrastructure.transmission.transmission_bookends import write_transmission_bookends

paths = write_transmission_bookends(
    Path("projects/templates/template_prose_project"),
    "template_prose_project",
    repo_root=Path("."),
)
# None when publication.transmission_bookends.enabled is false
```

When enabled, [`PDFRenderer.render_combined`](../rendering/pdf_renderer.py) passes `skip_title_page=True` and `before_end_transmission=True` into [`inject_latex_preamble`](../rendering/_pdf_combined_preamble.py) and [`inject_bibliography`](../rendering/_pdf_combined_bibliography.py) so BEGIN is page 1 and END is the last page. Bookends embed `output/figures/transmission_integrity_strip.png` from `write_transmission_barcode_strip` and write `output/data/transmission_manifest.json`. End bookend dedupes metadata; prior rows capped at `min(max_prior_releases, 3)`.

```python
from pathlib import Path

from infrastructure.transmission.transmission_page_check import check_transmission_bookend_pages

result = check_transmission_bookend_pages(
    Path("projects/templates/template_code_project/output/pdf/template_code_project_combined.pdf")
)
assert result.valid, result.issues
```

Stage 04 (`infrastructure.validation.output.pipeline.validate_transmission_bookends`) calls the same check when bookends are enabled.

### Deposit upload filename

Local renders keep `{project}_combined.pdf`. `prepare_release_bundle` copies the combined PDF into `output/{project}/release_bundle/` under a metadata-driven name for Zenodo and GitHub uploads:

```python
from infrastructure.publishing.deposit_filename import build_deposit_filename
from infrastructure.publishing.metadata.metadata_from_config import publication_metadata_from_config

metadata = publication_metadata_from_config(Path("projects/templates/template_code_project/manuscript/config.yaml"))
name = build_deposit_filename(
    metadata=metadata,
    pdf_sha256="b591a0ce...",
    project_name="template_code_project",
    release_tag="v2.0.0",
    deposit_filename_config={"enabled": True},
)
# Author_2026_Convergence_b591a0ce.pdf
```

Pattern: `{Author}_{Year}_{Topic}_{Hash8}.pdf` (PascalCase author/topic segments; lowercase hash prefix). Config: `publication.deposit_filename.enabled` (default true), `publication.deposit_filename.topic` (optional override). Set `enabled: false` to restore `{project}_combined.pdf`. Manifest/receipt fields: `deposit_filename`, `source_pdf_name`.

### Plaintext deposit metadata

```python
from pathlib import Path

from infrastructure.publishing.abstract_plaintext import (
    DepositCrossLinks,
    build_deposit_description,
    build_github_release_body,
    render_abstract_plaintext,
)

cross_links = DepositCrossLinks(
    project="template_prose_project",
    tag="v1.0.0",
    github_repo="owner/repo",
    pdf_sha256="abc123...",
    doi="10.5281/zenodo.12345",
)
description = build_deposit_description(
    abstract_source=Path("projects/templates/template_prose_project/manuscript/00_abstract.md"),
    variables_path=Path("output/templates/template_prose_project/data/manuscript_variables.json"),
    cross_links=cross_links,
    override_text=None,  # or publication.zenodo_description from config
)
github_body = build_github_release_body(
    project_name="template_prose_project",
    tag="v1.0.0",
    abstract_plaintext=render_abstract_plaintext(Path(".../00_abstract.md")),
    doi="10.5281/zenodo.12345",
    pdf_sha256="abc123...",
)
```

Thin orchestrator (opt-in; not part of the default pipeline DAG):

```bash
uv run python scripts/publish/publish_project_release.py \
  --project template_code_project \
  --tag v2.0.0 \
  --repo owner/template \
  --dry-run

# Production Zenodo after render pipeline:
uv run python scripts/publish/publish_project_release.py \
  --project template_code_project \
  --tag v2.0.0 \
  --repo owner/template \
  --production
```

Environment: `GITHUB_TOKEN`, `GITHUB_REPO`, `ZENODO_SANDBOX_TOKEN` (sandbox) or `ZENODO_PROD_TOKEN` / `ZENODO_TOKEN` (production). Metadata is read from `projects/{name}/manuscript/config.yaml` and `00_abstract.md`. The default workflow publishes to **Zenodo first**, patches the live deposition description with the minted DOI (best-effort via `patch_deposition_description`), then creates the GitHub release (body includes DOI, Zenodo URL, GitHub URL, version, and PDF hash), writes `publication.doi`, and re-renders locally. With `--reserve-doi-first`, the workflow creates a Zenodo draft, reserves the version DOI, writes the concept DOI to `publication.doi` and the version DOI to `publication.version_doi`, re-renders first, uploads the DOI-bearing PDF to that draft, publishes, and only then creates the GitHub release. Deposit descriptions use plaintext normalization (`abstract_plaintext.py`); see [`docs/guides/publishing-guide.md`](https://github.com/docxology/template/blob/main/docs/guides/publishing-guide.md).

`publish_to_zenodo` and `publish_new_version_to_zenodo` return `PublishResult(doi, deposition_id)` from `infrastructure.publishing.zenodo.models`.

Or import from subpackages directly:

```python
from infrastructure.publishing.zenodo import ZenodoClient, ZenodoConfig
```

## Testing

Run these tests from the root of a Template checkout.

```bash
uv run pytest tests/infra_tests/publishing/
```

## Configuration

### `publication.published_artifacts` (config.yaml)

`status_report.py` reads `publication.published_artifacts` from `projects/{name}/manuscript/config.yaml` — a map of platform name → durable reference URL — to mark platforms beyond Zenodo/GitHub as published in the generated README block. Zenodo (via `publication.doi`) and GitHub (via `publication.github_repository`) are detected automatically; this map records the rest (IPFS CID gateway URL, HuggingFace dataset URL, OSF node URL, TestPyPI project, Software Heritage save URL, etc.). Keys must match registry platform names. `publication.alphaxiv.paper_url` (written by the alphaXiv adapter/release workflow) is also recognized as the durable `alphaxiv` reference automatically. A `compile_publishing_status(..., published=...)` argument or the CLI `--published name=url` flag overrides/extends the config map at render time.

```yaml
publication:
  doi: "10.5281/zenodo.20931955"          # concept DOI → marks zenodo published
  version_doi: "10.5281/zenodo.20938523"
  github_repository: "owner/template_gold_refinement"   # marks github published
  published_artifacts:
    ipfs_pinata: "https://gateway.pinata.cloud/ipfs/QmQBXK5qoGv5NSWC8mzcx22AgkHeqBJL8z8HrCgEy7nzio"
    huggingface_hub: "https://huggingface.co/datasets/ActiveInference/template_gold_refinement"
    osf: "https://osf.io/u485p/"
    software_heritage: "https://archive.softwareheritage.org/..."
```

Only durable identifiers belong here — never credential presence, which is volatile and machine-specific (use `credential_check.py` for that, out of band).

Environment variables:

- `ZENODO_PROD_TOKEN` — production token for the CLI and release workflow
- `ZENODO_SANDBOX_TOKEN` — sandbox token for the CLI and release workflow
- `ZENODO_TOKEN` — fallback for the selected environment
- `ZENODO_API_TOKEN` — archival Zenodo provider
- `GITHUB_TOKEN` — GitHub releases and GitHub Pages deployment
- `PYPI_TOKEN` — PyPI production upload (`pypi/` subpackage; `__token__` username)
- `TESTPYPI_TOKEN` — TestPyPI upload (`PyPIConfig(test=True)`)
- `CLOUDFLARE_API_TOKEN` — Cloudflare Pages deployment via Wrangler CLI
- `NETLIFY_AUTH_TOKEN` — Netlify deployment via netlify CLI
- `PINATA_JWT` — IPFS archival via Pinata
- `WEB3_STORAGE_TOKEN` — IPFS archival via Web3.Storage

## Troubleshooting

### Zenodo upload fails

- Verify token matches sandbox vs production (`sandbox=True` default).
- Uploads must use the bucket URL from `create_deposition`, not the deposition id.
- Check file sizes and API rate limits.

### GitHub release creation fails

- Token needs `repo` scope; tag must not already exist.

### arXiv package issues

- Ensure `manuscript/` sibling of `output/` contains `.tex` / `.bib` sources.

### PyPI upload fails

- Check that `PYPI_TOKEN` / `TESTPYPI_TOKEN` is set and valid.
- `dry_run=True` is the default; pass `dry_run=False` explicitly for real uploads.
- `PyPIResult.status == "error"` and `PyPIResult.error` contain the failure reason without raising.

### Static-site deployment fails

- GitHub Pages: token needs `repo` scope; `gh-pages` branch is created automatically on first push.
- Cloudflare Pages: ensure `wrangler` CLI is installed (`npm i -g wrangler`) and `CLOUDFLARE_API_TOKEN` has Pages edit permission.
- Netlify: ensure `netlify` CLI is installed (`npm i -g netlify-cli`) and `NETLIFY_AUTH_TOKEN` is set.
- All adapters return `SiteDeployResult` and never raise; inspect `result.status` and `result.error`.

### HuggingFace upload 400s on large PDFs

- The shipped `HuggingFaceHubAdapter` base64-inlines blobs into a commit, which 400s on large binary PDFs (they need Git-LFS, above the inline commit ceiling). For real PDF uploads use the official `huggingface_hub` `HfApi.upload_file`, which routes large files through LFS automatically.
- The repo namespace must match the token's account: a no-org token cannot create a repo under another namespace (e.g. an org you do not belong to).

### TestPyPI upload fails

- `twine` must be installed in the venv — `run_pypi_release(..., test=True)` shells out to `twine upload`; install it before a real upload.
- Each version is one-shot on TestPyPI: `0.1.0` cannot be re-uploaded once published; bump the version to retry.
- Confirm a successful publish via the `/simple/` index (`https://test.pypi.org/simple/<name>/`), not the `/pypi/<name>/json` endpoint, which can lag.

## See also

- [README.md](README.md)
- [`zenodo/AGENTS.md`](zenodo/AGENTS.md) · [`github/AGENTS.md`](github/AGENTS.md) · [`arxiv/AGENTS.md`](arxiv/AGENTS.md) · [`archival/AGENTS.md`](archival/AGENTS.md) · [`pypi/AGENTS.md`](pypi/AGENTS.md) · [`static_site/AGENTS.md`](static_site/AGENTS.md)
- [`../core/`](../core/) · [`../validation/`](../validation/)

## Release acceptance modules

| Module | Role |
| --- | --- |
| `root_release_artifacts.py` | Bind root release assets to the exact admitted installed wheel and source. |
