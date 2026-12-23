# alphaxiv — agent guidance

Publishes rendered manuscript PDFs to alphaXiv's AI Track through the official
MCP endpoint `https://api.alphaxiv.org/mcp/v1` using a Bearer API key.

- `models.py` — `AlphaXivConfig`, `AlphaXivResult`, `AlphaXivUploadInstructions`.
- `client.py` — stdlib JSON-RPC/SSE client; parses `get_upload_instructions`,
  uploads the PDF and returns `pdfId`; calls `publish_paper`.
- `adapter.py` — `AlphaXivAdapter.publish()` (dry-run by default) and
  `validate_ai_disclosure()`.

Invariants:
- `ai_disclosure` is required for real submissions and must match alphaXiv's
  schema; never fabricate disclosure values.
- Never log or commit `ALPHAXIV_API_KEY` / `ALPHAXIV_TOKEN`.
- `publish_paper` is Write-classified on alphaXiv; only run with an explicit
  `dry_run=False` or `--alphaxiv` release request.
- Later releases pass `new_version_of` (prior `publication.alphaxiv.paper_url`)
  so alphaXiv retains earlier versions.
- `AlphaXivAdapter.publish()` never raises on transport/API failure; inspect
  `AlphaXivResult.status`, `.error`, `.url`.
