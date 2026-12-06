# Using This Repository for New Research Projects

This repository combines reusable **Layer 1** tooling in `infrastructure/` with **Layer 2** research code, manuscripts and tests in project directories. The root `research-project-template` package installs Layer 1 and its console entry point. For independently installable projects, see the [standalone installation guide](../guides/standalone-install-projection.md).

## Overview

Typical layout you keep or extend:

- `infrastructure/`: reusable modules (tests required for changes; coverage gate applies).
- `projects/{name}/`: `src/`, `tests/`, `scripts/`, `manuscript/`, `output/` per project.
- `scripts/`: thin orchestrators invoked by the pipeline.

When starting from this repo as a boilerplate:

1. Copy or fork the repository.
2. Keep `infrastructure/` as-is unless you intend to fork it—then prune optional areas deliberately (see below).
3. Add or rename projects under `projects/` (see [`guides/new-project-setup.md`](../guides/new-project-setup.md)).
4. Adjust root [`pyproject.toml`](../../pyproject.toml) optional dependency groups only if you remove features that need those extras.

## Step 1: Copy the Repository

```bash
git clone <your-remote> my-research-project
cd my-research-project
```

Commit the baseline, then customize `projects/` and manuscripts.

## Step 2: Add or Customize a Project

Use the [code project exemplar](../../projects/templates/template_code_project/) as a structural reference. Keep project logic in `src/`, tests in `tests/`, thin wrappers in `scripts/` and Markdown sources in `manuscript/`. See the [coverage requirements](../guides/testing-and-reproducibility.md#coverage-requirements).

Authoritative discovered names (after you add folders) are listed in [`docs/_generated/active_projects.md`](../_generated/active_projects.md).

## Step 3: Optional Pruning

Choose the [dependency groups](build/dependency-management.md#default-dependency-groups) your project needs. Before pruning an infrastructure subsystem in a fork, reconcile pipeline references, imports and tests.

Examples of optional infrastructure areas projects sometimes drop:

| Area | Notes |
|------|--------|
| `infrastructure/steganography/` | Used when invoking secure PDF hardening (`secure_run.sh`). |
| `infrastructure/publishing/` | Zenodo/arXiv helpers—omit if you do not wire publishing scripts. |
| `infrastructure/llm/` | Default `--mode core` excludes LLM stages; `--mode live` requires the configured Ollama model. |

Do not delete arbitrary folders without reconciling imports and tests.

## Step 4: Extracting Patterns Elsewhere

If you reuse pieces of `infrastructure/` in another repo:

- **Vendor copy**: Copy `infrastructure/` wholesale; simplest, but merges from upstream are manual.
- **Partial extract**: Expect to fix imports and path assumptions (`projects/`, `output/`, repo root discovery).

Many modules assume paths resolved from the repository root via [`infrastructure/project/discovery.py`](../../infrastructure/project/discovery.py).

## Further Reading

- [Two-layer architecture](../architecture/two-layer-architecture.md)
- [New project setup checklist](../guides/new-project-setup.md)
- [Operations: Docker](docker.md)
- [Operational: Troubleshooting](../operational/troubleshooting/)
- [Operational: Build System](../operational/build/)
- [`infrastructure/AGENTS.md`](../../infrastructure/AGENTS.md)
