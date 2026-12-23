# alphaXiv publishing adapter

`infrastructure.publishing.alphaxiv` publishes a rendered manuscript PDF to
[alphaXiv](https://www.alphaxiv.org/) through its official MCP server
(`https://api.alphaxiv.org/mcp/v1`, Streamable HTTP without sessions).

## Requirements

- An alphaXiv API key (alphaXiv Settings → MCP/API), set as
  `ALPHAXIV_API_KEY` (or `ALPHAXIV_TOKEN`).
- A PDF of at most 50 MB.
- An explicit `ai_disclosure` block in `manuscript/config.yaml` under
  `publication.alphaxiv.ai_disclosure`:

```yaml
publication:
  alphaxiv:
    ai_disclosure:
      stages:
        idea: human
        literature: mixed
        experiments: ai
        analysis: mixed
        writing: mixed
      tools:
        - model: "gpt-5"
          harness: "codex"
          contribution: "Implemented and audited analyses"
    url_slug: "my-paper-slug"   # optional, first release only
    # paper_url / paper_id are written after the first successful publish
```

`ai_disclosure.tools` may be empty only when every stage is `human`.

## Flow

1. `initialize` — MCP protocol `2025-11-25`.
2. `tools/call get_upload_instructions` — parse the shell upload target.
3. Multipart PDF upload → `pdfId`.
4. `tools/call publish_paper` with `pdf_id`, `title`, `abstract`, `authors`,
   `ai_disclosure`, and — for later releases — `new_version_of` taken from
   `publication.alphaxiv.paper_url` (new versions keep earlier versions
   available on alphaXiv, parallel to Zenodo's concept/version DOIs).

Statuses: `published` (success), `in_review` (accepted, pending alphaXiv
review), `rejected`, `errored`, `cancelled`, `editing`, plus `dry-run` and
local `error` results. `AlphaXivAdapter.publish()` never raises; callers
inspect `AlphaXivResult.status`.

## Usage

```python
from pathlib import Path
from infrastructure.publishing.alphaxiv import AlphaXivAdapter, AlphaXivConfig

result = AlphaXivAdapter(AlphaXivConfig(ai_disclosure=disclosure)).publish(
    Path("output/templates/template_code_project/pdf/template_code_project_combined.pdf"),
    dry_run=True,
)
print(result.status, result.url, result.error)
```

The unified release workflow exposes this through `--alphaxiv` (see
`docs/guides/publication-runbook.md`). Record the returned URL in
`publication.alphaxiv.paper_url`/`paper_id`; `publish_project_release.py` does
this automatically after a successful real publish.
