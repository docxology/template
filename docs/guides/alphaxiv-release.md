# alphaXiv release ergonomics

This guide documents the repeatable release path for `docxology/template`
projects that publish to **alphaXiv** alongside GitHub Releases and Zenodo,
plus the release verification checklist used for the Template 5.3.0 release.

## Verify an existing Template release

For the Template 5.3.0 release (verified 2026-12-23):

| Destination | Record | Version DOI/URL | Series/concept DOI |
| --- | --- | --- | --- |
| GitHub Releases | [v5.3.0](https://github.com/docxology/template/releases/tag/v5.3.0) (4 assets) | Tag `v5.3.0` | — |
| Zenodo | [10.5281/zenodo.25434716](https://doi.org/10.5281/zenodo.25434716) | `10.5281/zenodo.25434716` | [10.5281/zenodo.16903351](https://doi.org/10.5281/zenodo.16903351) |

The GitHub release body and root `README.md` link the Zenodo version DOI, and
the Zenodo record's `related_identifiers` points back to
`https://github.com/docxology/template/tree/v5.3.0`. On the Zenodo API:

```bash
curl -s https://zenodo.org/api/records/25434716 | jq '{doi, conceptdoi, version: .metadata.version, related: .metadata.related_identifiers, files: [.files[].key]}'
gh release view v5.3.0 --repo docxology/template --json tagName,assets,body
```

## Credentials and environment

`publish_project_release.py` and `upload_template_project.py` load the
repo-root `.env` automatically. Start from `.env.example`; never commit a real
`.env` (`**/.env` is gitignored).

```dotenv
ZENODO_SANDBOX_TOKEN=...
ZENODO_PROD_TOKEN=...
GITHUB_TOKEN=...
GITHUB_REPO=owner/repo
ALPHAXIV_API_KEY=...   # alphaXiv Settings → MCP/API
```

Verify tokens without writing (read-only probes):

```bash
uv run python -m infrastructure.publishing.credential_check --env-file .env --only github zenodo alphaxiv
```

Expected on this host: the `alphaxiv` probe passes with public identity
`alphaxiv-assistant` via the session-free MCP `initialize` handshake.

## Configure alphaXiv on a project

Add an explicit AI-use disclosure under `publication.alphaxiv` in
`projects/<name>/manuscript/config.yaml`. alphaXiv requires it for every
`publish_paper` call; nothing is fabricated from defaults.

```yaml
publication:
  alphaxiv:
    ai_disclosure:
      stages:          # required: idea, literature, experiments, analysis, writing
        idea: human
        literature: mixed
        experiments: ai
        analysis: mixed
        writing: mixed
      tools:           # up to 10; empty only when every stage is human
        - model: "gpt-5"
          harness: "codex"
          contribution: "Implemented and audited analyses"
    url_slug: "my-first-release-slug"   # optional, first release only
    # Written after publish: paper_url, paper_id, latest_version
```

The PDF must be at most 50 MB. alphaXiv's MCP publishes to the **AI Track**;
Human-written Track submission is a separate manual flow.

## Release commands

Dry-run first (no network writes; validates PDF, metadata and disclosure):

```bash
uv run python scripts/publish/upload_template_project.py \
  --project template_code_project --include-alphaxiv --only alphaxiv

uv run python scripts/publish/publish_project_release.py \
  --project templates/template_code_project \
  --tag v2.0.0 --repo owner/template --dry-run --alphaxiv
```

Real unified release (GitHub + Zenodo + optional alphaXiv):

```bash
uv run python scripts/publish/publish_project_release.py \
  --project templates/template_code_project \
  --tag v2.0.0 --repo owner/template --production --alphaxiv
```

Relevant flags:

- `--alphaxiv` enables alphaXiv for that release.
- `--alphaxiv-api-key` overrides `ALPHAXIV_API_KEY` / `ALPHAXIV_TOKEN`.
- `--alphaxiv-new-version-of` overrides `publication.alphaxiv.paper_url`.
- `--alphaxiv-url-slug` sets a first-release URL suffix.

The release receipt (`output/<project>/release_bundle/RELEASE_RECEIPT.json`)
contains an `alphaxiv` block with `status`, `url`, `paper_id`, `action`, and
`new_version_of`. A successful publish writes `paper_url`, `paper_id`, and
`latest_version` into `config.yaml` under `publication.alphaxiv`, and
`status_report.py` treats `paper_url` as the published reference.

## Versioning behavior

- First release: omit `new_version_of`; alphaXiv creates a new paper record.
- Later releases: `config_alphaxiv.py` reads the stored
  `publication.alphaxiv.paper_url` and passes it as `new_version_of`; alphaXiv
  keeps earlier versions available, parallel to Zenodo concept/version DOIs.
- Never reuse a tag or move an existing release. Calendar versioning follows
  the institute policy (`YYYY.MM.DD`, `.1` suffixes for same-day revisions).
- `in_review` means alphaXiv accepted the upload for screening; the release
  receipt records that state and no URL is written until publication.
  `rejected`/`errored` statuses fail the release after the core GitHub/Zenodo
  steps and must be resolved before claiming publication.

## Bidirectional signposting checklist

Before declaring a release published, verify all of these:

1. GitHub release body links the exact version DOI (`https://doi.org/<doi>`)
   and the Zenodo record URL.
2. Zenodo metadata `related_identifiers` includes the GitHub repository and the
   exact release tag URL.
3. Project `README.md`, `CITATION.cff`, `publication.json`, and
   `publication.alphaxiv.paper_url` (for alphaXiv) carry the current version
   identifiers.
4. `status_report.py --check` passes for the project README block.
5. Retrieve the public record and release assets and verify names, sizes, and
   SHA-256 hashes.

## Current status and deliberate deferral

The alphaXiv adapter, MCP client, credential probe, upload runner, unified
release flag, docs, and tests are merged and verified against alphaXiv's live
MCP handshake and upload-instruction endpoint. The first *public* alphaXiv
submission is intentionally deferred until a specific manuscript and its
AI-use disclosure are chosen; upload instructions alone create no publication.
