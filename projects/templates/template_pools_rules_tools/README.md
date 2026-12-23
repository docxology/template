# template_pools_rules_tools

**Pools, Rules, and Tools: A Template-Integrated Resource Architecture**

![Resource architecture overview integrating fonds data pools, formal and soft rule specifications, and executable tool contracts](output/figures/architecture_overview.png)

In a standalone export, this repository root is the project directory and its
scripts are `scripts/<name>.py`. In the monorepo, run from its root and prefix
project scripts/tests with `projects/templates/template_pools_rules_tools/`.
Copy `manuscript/config.yaml.example` to `manuscript/config.yaml` for forkable
configuration; preserve the declared public-resource export bundle.

A meta-project exemplar demonstrating the integration of the top-level resource directories and public tool exemplars discovered at runtime:

| Directory | Role |
|---|---|
| `fonds/` | Stable data resource pools (bibliographies, contacts, datasets) |
| `tools/` | Executable tool entry points (code executor, model, validator, skill) |
| `rules/` | Soft (prompt-like) and strong (formal) rule specifications |

## Purpose

This project shows agents and developers how to:

1. **Read fonds** — load bibliographic references, contacts, and dataset metadata from `fonds/templates/`
2. **Apply rules** — discover and parse soft guidelines and strong constraint schemas from `rules/templates/`
3. **Invoke tools** — enumerate tool manifests and validate entrypoint scripts from `tools/templates/`
4. **Integrate all three** — orchestrate a combined validation and reporting pipeline

The resource-pool lane now exposes typed resource manifests and a
schema-versioned validation receipt. Invalid paths, duplicate identities, and
missing required fields fail closed; local-only pool folders remain outside the
public tracked exemplar until a fourth fond is deliberately authored.

Quantitative manuscript claims are source-bound. Integration counts and the
total/content/cover figure counts are generated into
`output/data/manuscript_variables.json`; content figures derive from
`INTEGRATION_FIGURE_SPECS`, and cover art is tracked by the separate
`COVER_FIGURE_FILENAMES` layout contract.

Standalone exports carry the declared public resources in `_template_resources/`.
The wheel build packages these under `template_pools_rules_tools/`, and readers
select package-owned paths when installed. The installed acceptance runs the
actual integration and bounded code executor outside the checkout. See
[`STANDALONE.md`](STANDALONE.md) for export, build, and verification commands.

## Structure

```
template_pools_rules_tools/
├── src/template_pools_rules_tools/
│   ├── resource_paths.py           # Source/export/wheel resource custody
│   ├── tools/                      # Typed fonds readers, invokers, integration
│   ├── rules/                      # Soft and strong rule evaluation
│   ├── figures/                    # Figure contracts and manuscript variables
│   ├── __init__.py
│   └── py.typed
├── setup.py                        # Thin public-resource wheel build hook
├── export.toml                     # Declared public cross-root dependencies
├── scripts/                        # Thin domain orchestrators
├── tests/                          # Domain, packaging and real process controls
└── manuscript/                     # Configuration, prose and references
```

## Quick Start

From the **monorepo root**:

```bash
# Run the shared manuscript pipeline without optional live/LLM stages
uv run python scripts/runner/execute_pipeline.py --project templates/template_pools_rules_tools --mode core

# Run tests
uv run pytest projects/templates/template_pools_rules_tools/tests/ -v

# Validate sources
uv run python projects/templates/template_pools_rules_tools/scripts/01_validate_sources.py

# Run integration demo
uv run python projects/templates/template_pools_rules_tools/scripts/02_run_integration.py
```

From a standalone export root, prepare Python 3.14/3.15 with the genuine SDK
wheel matching `pyproject.toml` and the complete declared
`_template_resources/{fonds,rules,tools}/templates/` bundle:

```bash
: "${TEMPLATE_SDK_WHEEL:?Set the absolute path to the genuine matching SDK wheel}"
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python "$TEMPLATE_SDK_WHEEL" ".[dev]"
.venv/bin/python -I -m pytest tests/ --cov=src --cov-fail-under=90
.venv/bin/python scripts/01_validate_sources.py
.venv/bin/python scripts/02_run_integration.py
.venv/bin/python scripts/03_generate_manuscript.py
.venv/bin/python scripts/04_validate_strong_rules.py
```

The source-only `tool.uv.sources` ancestor is not a standalone SDK provider,
and an intended version is not an available PyPI release. Unlike the historical
resource-less mirror, current exports/wheels carry their required public
resources; missing resources remain a failed/blocked acceptance condition, not
permission to drop tests or lower coverage. See [`STANDALONE.md`](STANDALONE.md)
for resource custody and genuine installed execution outside the checkout.

## When to use this template

Use this project when you need to:

- **Demonstrate** how a research project integrates multiple resource directories (fonds, tools, rules) in a single pipeline
- **Validate** that your fonds, tools, and rule infrastructure modules are correctly wired and discoverable
- **Onboard** new teams to the three-resource architecture with a concrete, runnable example
- **Test** cross-cutting concern integration where fonds supply data, rules govern validation, and tools execute transforms
- **Extend** the architecture by adding new resource types; copy this project as a starting point for integration testing

This template is ideal for platform teams, CI engineers, and infrastructure maintainers who need a self-validating meta-project that exercises all three resource layers without coupling to a specific domain science.

## Publication and rendering

<!-- PUBLISHING-STATUS:START (generated by infrastructure.publishing.status_report) -->
**Pools, Rules, and Tools: A Template-Integrated Resource Architecture** · intended v2.0.0 (unreleased) · Daniel Ari Friedman

Intended release: v2.0.0 — unreleased.
Last published release: v1.0.0. Recorded publication links refer to that release.

Concept DOI: [10.5281/zenodo.21298888](https://doi.org/10.5281/zenodo.21298888) | Last published version DOI: [10.5281/zenodo.21298889](https://zenodo.org/records/21298889) | Repository: [docxology/template_pools_rules_tools](https://github.com/docxology/template_pools_rules_tools)

Publishing surface — 21 platforms, 0 published for the intended release:

| Platform | Tier | Status | Reference | Credentials |
| --- | --- | --- | --- | --- |
| zenodo | first-class | 📚 historical reference | [10.5281/zenodo.21298888](https://doi.org/10.5281/zenodo.21298888) | `ZENODO_API_TOKEN` |
| github | first-class | 📚 historical reference | [docxology/template_pools_rules_tools](https://github.com/docxology/template_pools_rules_tools) | `GITHUB_TOKEN` |
| arxiv | first-class | ⚪ available | — | — |
| pypi | first-class | ⚪ available | — | `PYPI_TOKEN`, `TESTPYPI_TOKEN` |
| ipfs_pinata | first-class | ⚪ available | — | `PINATA_JWT` |
| ipfs_web3storage | first-class | ⚪ available | — | `WEB3_STORAGE_TOKEN` |
| software_heritage | first-class | ⚪ available | — | — |
| github_pages | first-class | ⚪ available | [docxology/template_pools_rules_tools](https://github.com/docxology/template_pools_rules_tools) | `GITHUB_TOKEN` |
| cloudflare_pages | first-class | ⚪ available | — | `CLOUDFLARE_API_TOKEN` |
| netlify | first-class | ⚪ available | — | `NETLIFY_AUTH_TOKEN` |
| huggingface_hub | first-class | ⚪ available | — | `HUGGINGFACE_TOKEN`, `HF_TOKEN` |
| osf | first-class | ⚪ available | — | `OSF_TOKEN` |
| alphaxiv | first-class | ⚪ available | — | `ALPHAXIV_API_KEY`, `ALPHAXIV_TOKEN` |
| amazon_kdp | documented | 🟡 planned | — | `AMAZON_KDP_EMAIL`, `AMAZON_KDP_PASSWORD` |
| google_play_books | documented | 🟡 planned | — | `GOOGLE_PLAY_BOOKS_SERVICE_ACCOUNT_JSON` |
| gumroad | documented | 🟡 planned | — | `GUMROAD_ACCESS_TOKEN` |
| leanpub | documented | 🟡 planned | — | `LEANPUB_API_KEY` |
| lulu | documented | 🟡 planned | — | `LULU_CLIENT_KEY`, `LULU_CLIENT_SECRET` |
| draft2digital | documented | 🟡 planned | — | `DRAFT2DIGITAL_API_TOKEN` |
| stripe | documented | 🟡 planned | — | `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY` |
| ingramspark | documented | 🟡 planned | — | `INGRAMSPARK_CLIENT_ID`, `INGRAMSPARK_CLIENT_SECRET` |

_Status legend: ✅ published (durable identifier recorded in `config.yaml`) · 🔵 reserved (identifier reserved but not yet registered by final publication) · 📚 historical reference (last published release; not intended-version publication evidence) · ⚪ available (adapter implemented and locally verifiable) · 🟡 planned. This block is generated. To update it, edit `manuscript/config.yaml`. From the `docxology/template` checkout, run `uv run python -m infrastructure.publishing.status_report --project "/path/to/project" --write`. Replace `/path/to/project` with the absolute path to the standalone checkout or a directory relative to Template, such as `projects/templates/<name>` for a bundled project._
<!-- PUBLISHING-STATUS:END -->

Inside the monorepo, readers use the public `fonds/templates/`,
`tools/templates/`, and `rules/templates/` trees. Standalone exports and installed
wheels carry those exact declared resources with the package.

```bash
# From the template repository root
uv sync
uv run pytest projects/templates/template_pools_rules_tools/tests/ -v
uv run python projects/templates/template_pools_rules_tools/scripts/02_run_integration.py
```

## Dependencies

- `pyyaml` — YAML manifest loading (always available in the template environment)
- `matplotlib` — deterministic PNG figure generation
- `jsonschema` — real validator-tool subprocess tests

## See Also

- `fonds/AGENTS.md` — fond discovery and validation conventions
- `rules/AGENTS.md` — rule loading and enforcement conventions
- `tools/AGENTS.md` — tool discovery and invocation conventions


## Optional hardening

Default CI builds this template's wheel and runs focused behavioral tests. Further
hardening can add standalone resource portability, policy faults and interrupted mirror publication. The complete suites and native/provider acceptance remain opt-in;
see [functional CI and hardening](../../../docs/development/ci.md) for commands
and the evidence each lane establishes.
