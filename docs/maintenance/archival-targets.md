# Archival targets

The May 2026 threat model identified the risk of relying on one institution for long-lived research artifacts. Use independent destinations for the exact publication payload and its source revision. Record what each destination preserves and verify retrieval independently.

| Destination | Payload and verification |
| --- | --- |
| Zenodo | Check the DOI and download the deposited files to compare with the approved payload. |
| Software Heritage | Check that the archive holds the exact Git revision at the public origin. [Software Heritage runbook](software-heritage-archival.md) |
| IPFS | Record each CID and pinning arrangement. Retrieve the content independently and verify the bytes against the local receipt. |
| arXiv | Verify the posted manuscript and any included sources against the submitted revision. |

Provider APIs, eligibility, quotas and retention can change. Review the current provider terms and [publication readiness checklist](publishing-readiness.md) before relying on an archival destination.

## Prepare the executable bundle

Run the project's render and validation stages first. The [bundle runner](../../scripts/runner/bundle_executable.py) writes `output/<qualified-project>/executable_bundle/` for a canonical public exemplar. It includes source, the root dependency lock, runtime metadata, a reproducibility `manifest.json` and a SHA-256 `bundle_receipt.json`. The builder copies the combined manuscript PDF when one exists. Check the intended PDF and any deliverables required by your archival plan before deposit. [Bundle implementation](../../infrastructure/publishing/executable_bundle.py)

## Rehearse a bundle deposit

From the repository root, run the archival CLI against the generated bundle. This example uses the Zenodo adapter in its default dry-run mode and keeps the archival receipt outside the verified bundle directory.

```bash
uv run --no-sync python -m infrastructure.publishing.archival_cli \
  --bundle output/templates/template_code_project/executable_bundle \
  --providers zenodo --receipts-out output/template-code-project-archival-dry-run.json
```

The CLI also exposes `ipfs_pinata` and `ipfs_web3storage`. Their presence records implemented adapters. Check live endpoint and account availability independently. The `software_heritage` provider expects a public Git origin via a URL file or a Git directory. Use the [read-only status workflow](software-heritage-archival.md) to check an existing archival visit.

The [project archival stage](../../scripts/runner/archive_publication.py) is opt-in. It applies project-aware publication preflight and writes `ARCHIVAL_RECEIPTS.json` in the bundle directory. A missing bundle exits `2`. The wrapper defaults to Software Heritage, whose source-origin input differs from the generated bundle. Specify the intended file provider for bundle rehearsals. Read the provider receipt statuses even when the process exits successfully. `dry-run` records a rehearsal and `ok` records a provider response. [Archival implementation](../../infrastructure/publishing/archival/orchestrate.py)

Both entry points use `--commit` for real deposits. The Zenodo archival adapter uses the production endpoint by default. For a real deposit, review the exact bundle, destination and approval under the [release boundary](release-boundary.md). Keep credentials in the operator environment (`ZENODO_API_TOKEN`, `PINATA_JWT`, `WEB3_STORAGE_TOKEN`) or the per-user `~/.config/template-archival/credentials.json`. Record actual provider identifiers and retrieval results after an approved deposit.
