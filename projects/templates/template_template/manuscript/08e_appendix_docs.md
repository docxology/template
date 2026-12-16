## Appendix: Documentation Inventory {#appendix-docs}

The repository organizes documentation by scope.

\begin{table}[h]
\caption{Documentation inventory from repository-wide system files to per-module skill descriptors.}
\label{tab:documentation-inventory}
\end{table}

| Level | Files | Purpose |
|-------|:-----:|---------|
| Repository root | `AGENTS.md`, `.agents/`, `README.md`, `docs/RUN_GUIDE.md` | Global navigation and AI agent context |
| `docs/` directory | ${docs_file_count} files across ${docs_subdir_count} subdirectories | User guides, API reference, troubleshooting |
| Per-directory | `AGENTS.md` + `README.md` in documented directories | Documentation Duality standard |
| Per-module (Tier 3) | `SKILL.md` on skill-enabled modules and public exemplars | Machine-parseable MCP-aligned skill descriptor |

Within `docs/`, the directories group related tasks.

- **Getting started.** `core/` covers the essentials, `guides/` offers tutorials at several levels, and `usage/` explains how to author content.
- **Design and interfaces.** `architecture/` describes the system, `modules/` covers the ${module_count} infrastructure modules, and `reference/` contains the API, FAQ and glossary.
- **Running the pipeline.** `operational/` covers builds, configuration, logging and troubleshooting. `security/` describes steganography and hashing.
- **Contributing.** `development/` covers contributions and tests, `rules/` records conventions, and `best-practices/` covers version control and migration.
- **Maintenance.** `maintenance/` covers private projects, local CI, regression checks, archival and bundles. `plans/` holds plans and decision records, and `audit/` holds reviews.
- **Supporting materials.** `prompts/` contains ${prompt_template_count} AI prompt templates, `streams/` contains livestream notes, and `_generated/` and `images/` hold generated snippets and images.

Every count in this appendix is injected from live repository introspection rather than hand-maintained: `${docs_file_count}` counts every Markdown file beneath `docs/` recursively, `${docs_subdir_count}` counts its first-level subdirectories, and `${prompt_template_count}` counts the workflow subdirectories that each carry a `SKILL.md` descriptor. This is the same discipline the manuscript argues for throughout—a hand-typed documentation total silently rots as the tree grows, whereas a token re-resolves on every render. A reader onboarding to the repository should start at `docs/core/`, follow the graduated `docs/guides/` skill ladder, and consult the per-directory `AGENTS.md`/`README.md` pair nearest to whatever code they are editing; AI agents begin with root `AGENTS.md` and `.agents/AGENTS.md`, then read local contracts and available `SKILL.md` descriptors. The shared skill manifest supplies discovery; client-specific entrypoints reference the shared contracts.
