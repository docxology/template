# LEANN Local Semantic Retrieval Guide

LEANN is an optional local semantic-retrieval companion for agent-assisted
navigation. It can help find candidate files and concepts when keyword search is
too narrow. It is not a pipeline stage, CI dependency, publication evidence
source, or required developer setup.

Official project: [StarTrail-org/LEANN](https://github.com/StarTrail-org/LEANN).

## Policy

- Treat `.leann/` as generated local state. It must not be committed, copied
  into release bundles, or cited as manuscript evidence.
- Install LEANN at the user or agent level only. Do not add it to this
  repository's `pyproject.toml`, CI configuration, pipeline stages, or MCP
  configuration by default.
- Build indexes from tracked public files when working in the public template
  checkout. Avoid indexing private symlinked project mirrors through
  `template/projects/<name>`.
- Build private or rotating project indexes from the canonical private checkout,
  not from public-template symlinks.
- Use LEANN search results as navigation hints. Verify any claim with source
  files, tests, evidence registries, artifact manifests, ledgers, and validation
  commands.

## Optional Setup

Follow LEANN's current upstream installation instructions outside this
repository. The upstream README documents a `uv` environment and `uv pip install
leann` path; keep that environment separate from template's managed `uv` lock
unless a future task explicitly asks for integration.

Do not commit any MCP configuration. If a user explicitly requests LEANN MCP,
configure it in their user-level agent settings, then document the command that
was run in the task report.

## Template Root Index

Build a local index from an explicit selection of tracked files. This example
uses the documentation tree and skips directory entries from Git submodules
and symbolic links.

```bash
tracked_docs=()
while IFS= read -r -d '' path; do
  if [[ -f "$path" && ! -L "$path" ]]; then
    tracked_docs+=("$path")
  fi
done < <(git ls-files -z -- README.md AGENTS.md START_HERE.md 'docs/*.md')
leann build template-public --docs "${tracked_docs[@]}"
```

Search the local index:

```bash
leann search template-public "where is AutoResearch readiness validated?"
```

List or remove local indexes:

```bash
leann list
leann remove template-public
```

Adjust the `git ls-files` pathspecs to index a smaller section or to include
tracked source files needed for the task.

## Associated Projects

For private or rotating projects, work from the private project checkout itself:

```bash
cd "$TEMPLATE_PRIVATE_PROJECTS_ROOT/working/<project-name>"
```

Run the same tracked-file selection from that checkout and give the index a
project-specific name. Keep the private index in local storage.

## Guardrails

- `.gitignore` ignores `.leann/` at the root and nested project levels.
- `scripts/audit/check_tracked_generated_artifacts.py` rejects tracked `.leann/*`
  files even if someone force-adds them.
- `scripts/audit/check_tracked_all.py` remains the separate guard for tracked
  non-template project paths.
- Search hits are discovery aids only; cite template source artifacts, not LEANN
  index output, in manuscript or publication claims.

Run the relevant guard slice after changing this guide or local-index policy:

```bash
uv run pytest tests/infra_tests/project/test_git_guards.py -q
uv run python scripts/audit/check_tracked_generated_artifacts.py
uv run python scripts/audit/check_tracked_all.py
```
