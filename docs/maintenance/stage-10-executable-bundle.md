# Executable Bundle (opt-in stage)

> Created 2026-05-20. Design document for an opt-in long-horizon artifact path. The stage contract is declared in `pipeline.yaml` for traceability, but `PipelineExecutor` filters `opt_in_tags` (including `bundle` / `archival`) out of default runs; invoke `scripts/runner/bundle_executable.py` directly when intentionally producing this artifact. Addresses World-Threat-Model findings at the 5-15-year horizon where PDF-as-primary-deliverable becomes legacy and executable-artifact-as-primary becomes the norm.
>
> **Naming note:** this guide's filename (`stage-10-executable-bundle.md`) is a historical URL. Use the generated `STAGE_TABLE` in `CLAUDE.md` for live YAML indices; refer to this stage by the name **Executable Bundle**.

## Why this stage exists

The World Threat Model run identified that:

- At 5-year horizon (~2031): PDF transitions from primary to archival; the working medium is an executable bundle
- At 10-year horizon (~2036): static PDF is a compatibility output, not the primary deliverable
- At 15+ year horizon: PDF is the citation fossil; the unit-of-research is a container + code + data + claim graph

The default core pipeline ends with output validation and copy-output delivery. There is no default stage that produces a **container + lockfile + agent-runnable manifest** as a parallel artifact. This is the gap Executable Bundle fills when invoked explicitly.

## What Executable Bundle produces

For each project, a single `output/<project>/executable_bundle/` directory containing:

```
executable_bundle/
├── Dockerfile                       # Reproducible build environment definition
├── docker-compose.yml               # One-command run definitions
├── lockfile/                         # Root dependency/config copies
│   ├── uv.lock
│   └── pyproject.toml
├── uv.lock                           # Convenience copy used by bundle tooling
├── pyproject.toml                    # Convenience copy used by bundle tooling
├── manifest.json                     # Agent-runnable claim and entry-point manifest
├── source/                           # source snapshot; local caches/build metadata excluded
├── artifacts/pdf/                    # Optional pre-rendered combined PDF
├── README.md                         # Reproduction guidance
└── bundle_receipt.json               # Immutable payload paths, sizes, and SHA-256s
```

The current implementation does not silently invent a data snapshot,
OS-package lock, LaTeX lock, or provenance file. External data records must be
provided as source-bound manifest inputs, and unavailable artifacts are
omitted with an explicit README note. The receipt is verified immediately
after assembly and can be rechecked with `verify_bundle_receipt()` before a
publication provider receives the payload.

## Manifest schema

```json
{
  "schema_version": "1.0",
  "project_name": "template_code_project",
  "commit_hash": "abc123...",
  "rendered_at": "2026-05-20T12:00:00Z",
  "renderer": "template/v1.0.0",
  "entry_points": {
    "reproduce_all": "docker compose run reproduce",
    "tests": "docker compose run tests",
    "render_pdf": "docker compose run render",
    "verify_claims": "docker compose run verify"
  },
  "claims": [
    {
      "id": "figure_03_panel_b",
      "manuscript_section": "03_results.md / Figure 3 panel (b)",
      "value": 0.4271,
      "tolerance": 0.0003,
      "verifier_function": "projects.template_code_project.src.analysis.compute_convergence_rate",
      "verifier_args": {"n_trials": 1000, "seed": 42}
    }
  ],
  "external_data": [
    {
      "url": "https://example.org/dataset.csv",
      "sha256": "...",
      "size_bytes": 12345
    }
  ],
  "archival_receipts": {
    "zenodo_doi": "10.5281/zenodo.19139090",
    "software_heritage_swhid": "swh:1:dir:...",
    "ipfs_cid_primary": "Qm...",
    "ipfs_cid_redundant": "Qm..."
  }
}
```

The manifest is **the contract** between this template and any future agentic verifier. An agent in 2036 reading this manifest can:

1. Reconstitute the build environment from the Dockerfile + lockfiles
2. Re-execute each claim's verifier function
3. Compare against the pinned value within tolerance
4. Report PASS/FAIL per claim

## Relationship to existing stages

| Stage | Produces | Status |
| --- | --- | --- |
| Stage 0: Clean | empty output | existing |
| Stage 1: Env setup | dependency check | existing |
| Stage 2: Infra tests | 60% coverage signal | existing |
| Stage 3: Project tests | 90% coverage signal | existing |
| Stage 4: Analysis | figures + data | existing |
| Stage 5: Connector search | scientific-database search records | opt-in (`science` tag) |
| Stage 6: Provenance record | content-addressed provenance entries | opt-in (`provenance` tag) |
| Stage 7: PDF rendering | static PDF (archival artifact) | existing |
| Stage 8: Validation | quality report | existing |
| LLM Manuscript Review | LLM-aided review | default-full (tag `llm`) |
| LLM Translations | zh/hi/ru abstracts | default-full (tag `llm`) |
| Copy Outputs | final deliverables to output/ | default |
| Ebook Generation | EPUB/MOBI/DOCX | opt-in (`ebook` tag) |
| Metadata Package | ONIX/metadata.json/content.opf | opt-in (`metadata` tag) |
| **Executable Bundle** | **container + lockfile + manifest** | **opt-in (`bundle` tag)** |
| **Archival Publication** | **dry-run or committed archival manifest/deposits** | **opt-in (`archival` tag)** |

The declared Executable Bundle stage depends on PDF rendering and is filtered out of default runs by its `bundle` tag. Archival Publication depends on Executable Bundle and is filtered out by its `archival` tag. The default full run still ends with Copy Outputs; invoke these long-horizon stages directly when intentionally producing bundles or archival records.

## Why "parallel to PDF rendering (Stage 7)" not "replacing it"

- PDF retains long-term archival value (LaTeX → PDF is 50+ year stable)
- Zenodo DOIs bind to PDFs in current practice
- Citation infrastructure expects PDFs
- The executable bundle is the *working* artifact; the PDF is the *citing* artifact
- A template trying to be useful at both 2-year and 20-year horizons needs both

## Implementation status

Implemented pieces:

1. `scripts/runner/bundle_executable.py` builds `output/<project>/executable_bundle/`
   only for the canonical public roster, rejects source and path-component
   symlinks, requires the root lockfile, clears stale generated bundle content,
   writes a deterministic `bundle_receipt.json` payload manifest, and verifies
   every listed path and content hash before returning.
2. `infrastructure/rendering/manifest.py` reads `tests/regression/pinned_values/<project>.json` when present and writes `manifest.json`.
3. The [Dockerfile generator](../../infrastructure/rendering/dockerfile_gen.py) writes a Dockerfile and `docker-compose.yml` with a pinned, checksum-verified uv installer by default. The selected exemplar `.python-version` supplies the Python default, followed by the repository pin and a conservative fallback. An explicit `--python-version` takes precedence. `runtime.json` records the selected and effective bundle profile. Non-native Ubuntu Python minors retain the deadsnakes bootstrap; generated source requires an actual container build and runtime check before operational use.
4. `pipeline.yaml` declares the `Executable Bundle` stage with tag `bundle`; default runs filter it out.
5. `scripts/runner/archive_publication.py` and the `Archival Publication` stage provide the downstream opt-in archival path. The archival command remains dry-run by default and must receive the verified Executable Bundle.

Remaining hardening:

1. Add a dedicated `--bundle-only` `run.sh` convenience flag if direct script invocation proves awkward.
2. Cross-test the public canonical exemplars in CI with the generated container.
3. Decide whether reproducibility should be byte-identical or content-equivalent when timestamps are present.
4. Add a dedicated CI job once container runtime availability is stable.

The bundle remains opt-in and dry-run by default. Before any external
publication, use `uv run python scripts/runner/bundle_executable.py --project
templates/<name>` and review `bundle_receipt.json`; the command performs no
upload. A provider preflight must validate the same immutable payload after
assembly. Fresh-checkout release rehearsal is separately discoverable through
`uv run python scripts/maintenance/release_rehearsal.py` and is also a dry-run
unless `--execute` is supplied.

## Out of scope for v1

- Cross-project bundles (multi-project deliverables) — single-project only initially
- GPU support in the container — CPU only
- Network access at reproduction time — bundle is self-contained
- Re-execution of LLM stages (Stages 9/10) — these stay optional and skipped in the bundle

## Open questions

1. **Container image size.** A LaTeX-full base image is ~2-3 GB. Acceptable, or should we ship a slim image + on-demand `tlmgr install`?
2. **Long-term Dockerfile compatibility.** Docker itself may be succeeded by 2036. Should the bundle also include a `nix` flake or a `Guix` manifest as alternative reproducibility primitives?
3. **External-data policy.** Datasets that can't be redistributed (license restrictions) — how does the manifest reference them while remaining reproducible?
4. **Backward compatibility with existing publications.** Do we retroactively generate bundles for already-published manuscripts via the Zenodo DOI 10.5281/zenodo.19139090?

These need decisions before treating the bundle as a release gate.

## Status

**Opt-in implementation.** The stage contract is declared in `pipeline.yaml`, and the direct script writes a bundle. It is not part of default, `--mode core`, or LLM-inclusive full runs.

## Related

- [`README.md`](README.md) — guide hub
- [`regression-testing.md`](regression-testing.md) — the `pinned_values/` source for the manifest's claims section
- [`archival-targets.md`](archival-targets.md) — the archival receipts captured in the manifest
- [`infrastructure/core/pipeline/pipeline.yaml`](../../infrastructure/core/pipeline/pipeline.yaml) — declared Executable Bundle and Archival Publication contracts
