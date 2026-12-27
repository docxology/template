# Project Management - Quick Reference

Audited acceptance launchers suppress bytecode writes during isolated Python
startup (`-IB`), including genuine `.pth` imports before the worker body. The
existing Source audit enables writes only after validating its fresh private
cache prefix. Public imports still require executed-source and cache-byte
verification; selected runtime entries remain read-only. Payload preparation
and portable readback preserve the same exact startup flags and body positions.

Project discovery, validation, and metadata extraction for multi-project support.

Standalone repository conformance audits live in `standalone_conformance/`
(`infrastructure.project.standalone_conformance`, thin CLI
`scripts/audit/check_standalone_conformance.py`); see
[`standalone_conformance/README.md`](standalone_conformance/README.md) and
[`docs/reference/standalone-repo-checklist.md`](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md).

Darwin auxiliary print acceptance uses `auxiliary_print_code.py` for the fixed
audited worker entry and its retained actual Code/cache closure, and
`auxiliary_print_hosted.py` for independently authenticated same-run Darwin
artifact collection. Receipt JSON cannot create either live producer custody
or a completed original. The existing supervisor and whole-operation deadline
remain authoritative; original nonzero/timeout results never become passes.

`codeowners.py` generates and validates the public-exemplar and sensitive-area
ownership block in `.github/CODEOWNERS` from the canonical public scope.

`public_acceptance_auxiliary_parallel.py` overlaps owned subprocess supervision
while resuming Source controllers serially. Its deadline exception retains
completed results and original child observations without granting acceptance.

`public_root_lane_diagnostics.py` retains each Root lane chunk's
`process-output.json` and `case-diagnostics.json` under its original ignored
evidence directory. They preserve captured process
stdout/stderr and actual pytest failure/skip details with explicit hashes and
truncation: 256 KiB per process stream, 16 KiB per report field and 1 MiB of report
text per chunk. Original outcome and timeout receipts remain authoritative;
these hash-bound diagnostics cannot turn a failed case into acceptance.

`acceptance_fixture_preparation.py` is the stdlib fixture producer and strict
shared manifest parser. Run its thin entry point with
`python3 -S scripts/fixtures/prepare_acceptance.py` on a fresh owned checkout.
It authenticates the manifest and seed bytes against Git, selects exact pinned
archive members, and refuses existing targets. Source admission independently
validates the resulting ignored DATA; preparation itself grants no acceptance.
`public_source_body_admission.admit_source_bodies` returns held hashes and a
`FixtureAdmission` closure. It authenticates Git/manifest bindings, inventories
every physical fixture member and rechecks held directory identities after use.

## Overview

The project module enables the template to manage multiple independent research projects within a single repository. It provides utilities for discovering, validating, and extracting metadata from projects.

## Quick Start

```python
from pathlib import Path
from infrastructure.project import discover_projects, validate_project_structure

# Discover all projects
repo_root = Path("/path/to/template")
projects = discover_projects(repo_root)

# Validate a specific project
is_valid, message = validate_project_structure(Path("projects/my_research"))
```

### Optional CodeGraph Helpers

CodeGraph integration is local-only and optional. The helpers live here because
they reuse the public project scope and confidentiality guard rules.

```python
from pathlib import Path
from infrastructure.project import (
    build_codegraph_init_command,
    verify_codegraph_scope_payload,
)

command = build_codegraph_init_command(Path("."))
print(command.display)

unexpected = verify_codegraph_scope_payload(codegraph_files_json)
```

Use [`docs/guides/codegraph-local.md`](https://github.com/docxology/template/blob/main/docs/guides/codegraph-local.md)
for the runbook.

If your repository uses “program directories” (a top-level folder containing multiple projects),
use `ProjectInfo.qualified_name` for display/selection. Nested projects will be returned as
`program/name`.

## Key Functions

### CodeGraph Local Integration

```python
from infrastructure.project import build_codegraph_init_command, build_codegraph_files_command

init = build_codegraph_init_command(Path("."))
files = build_codegraph_files_command(Path("."))
```

These helpers only build commands or verify JSON payloads. They do not install
CodeGraph, start MCP servers, or mutate the repository.

### Project Discovery

```python
from infrastructure.project import discover_projects

# Find all valid projects in projects/ directory
projects = discover_projects(Path("."))

for project in projects:
    print(f"Found: {project.name}")
    print(f"  Valid: {project.is_valid}")
    print(f"  Has src: {project.has_src}")
    print(f"  Has manuscript: {project.has_manuscript}")
```

### Project Validation

```python
from infrastructure.project import validate_project_structure

# Check if a directory is a valid project
project_dir = Path("projects/my_research")
is_valid, message = validate_project_structure(project_dir)

if is_valid:
    print("✅ Valid project")
else:
    print(f"❌ Invalid: {message}")
```

### Metadata Extraction

```python
from infrastructure.project import get_project_metadata

# Extract metadata from project files
metadata = get_project_metadata(Path("projects/templates/template_code_project"))

print(f"Name: {metadata['name']}")
print(f"Authors: {metadata['authors']}")
print(f"Description: {metadata['description']}")
```

`get_project_metadata` is defined in `metadata.py` and re-exported from the
`infrastructure.project` package (it is **not** re-exported by `discovery.py`).

### Public CI Scope (`public_scope.py`)

Single source of truth for the public exemplar roster and the paths CI checks.
Imported by `core/health.py`, `documentation/active_projects_doc.py`, and
`publishing/repro_bundle.py`.

```python
from infrastructure.project.public_scope import (
    PUBLIC_PROJECT_NAMES,  # canonical public exemplar names under projects/templates/
    public_ci_lint_paths,  # public source, tests, scripts, and notebooks for Ruff
    public_ci_source_paths,  # import-safe public src/ paths fed to mypy
)
```

CLI: `python -m infrastructure.project.public_scope lint-paths` supplies Ruff's
full public surface; `... source-paths` supplies mypy's import-safe source roots.
`... ci-paths` emits the same scopes together as `lint_paths=` then
`source_paths=` lines. CI redirects that command directly into `$GITHUB_OUTPUT`,
so a failed scope command fails the step. Health and standalone commands retain
their existing scope helpers and gates.

### Sidecar Symlink Sync (`linking.py`)

`orchestration/cli.py` calls the private-projects sidecar symlink sync on `run.sh`
and `python -m infrastructure.orchestration` unless `TEMPLATE_SKIP_LINK_SYNC=1`.
The projects guide describes the [sidecar lifecycle](https://github.com/docxology/template/blob/main/projects/AGENTS.md#project-lifecycle).
`LIFECYCLE_LINK_DIRS` maps each private sidecar subdir to its `projects/<subfolder>/`
link target (`working/*` → `projects/working/*`, `archive/*` → `projects/archive/*`,
optional `active/`). Root override: `TEMPLATE_PRIVATE_PROJECTS_ROOT`
or `.private_projects_root`.

### Public Capability Inventory (`public_capabilities.py`)

The capability inventory is a static, repository-local preflight for every
canonical public exemplar. Its versioned deterministic manifest binds the exact
public roster and CI Python product to normalized, globally unique distribution
identities, import targets, full-minor-series `requires-python` compatibility,
resolved render formats, manuscript hydration requirements, canonical Stage 2
analysis entrypoints, parseable source/test Python, structure, and
reason-bearing pytest skips. Distribution names normally match the project
basename after hyphen/underscore
normalization; `templates/template_template` has the explicit historical
`template-template-meta-project` exception. Hydration entrypoints are confined
to `scripts/`, SHA-256 bound, compiled, and required to expose a `main()` that
is invoked by a direct executable statement in the `__main__` guard; calls
hidden in nested dead branches do not qualify. Disabled formats and absent
hydration are valid when the manuscript source does not require them. This
static evidence never reruns the 24 project suites. Focused identity,
Python-series, syntax, entrypoint, and skip parsing live in
`public_capability_contracts.py`.

```bash
uv run python scripts/gates/public_capabilities.py
uv run python scripts/gates/public_capabilities.py --json
uv run python scripts/gates/public_capabilities.py --ci-matrix-json
```

### Roster, Domain Profile, and Experiment Plan

- `exemplar_roster.py` — `collect_entries(repo_root)` builds `ExemplarEntry`
  records from each public exemplar README; backs `docs/_generated/exemplar_roster.md`.
- `package_discovery.py` — describes static source import targets without executing code.
- `installed_acceptance.py` — builds and admits genuine root/public wheels with
  declared provider topology and locked transitives, then probes actual isolated
  installed environments across supported Python minors. See the
  [installed-wheel matrix](https://github.com/docxology/template/blob/main/docs/development/installed-wheel-matrix.md).
- `domain_profile.py` — `load_domain_profile(project_root)` returns a `DomainProfile`
  describing a project's validators, render tracks, and defaults.
- `experiment_plan.py` — `load_experiment_plan(project_root)` /
  `validate_experiment_plan(plan)` parse and validate an optional experiment plan
  (conditions, metrics, directions).

## Project Structure Requirements

### Required Directories

Every valid project **must** have:
- `src/` - Python source code directory
- `tests/` - Test suite directory

### Optional Directories

Recommended for full functionality:
- `scripts/` - Analysis scripts (discovered by pipeline)
- `manuscript/` - Research content (processed by build system)

### Example Structure

```mermaid
flowchart TB
    P[projects/my_research]
    P --> SRC[src<br/>Required · source code]
    P --> T[tests<br/>Required · test suite]
    P --> SC[scripts<br/>Optional · analysis workflows]
    P --> M[manuscript<br/>Optional · research content]
    P --> PY[pyproject.toml<br/>Project metadata]

    SRC --> SRC_F[__init__.py · analysis.py]
    T --> T_F[__init__.py · test_analysis.py]
    SC --> SC_F[run_analysis.py]
    M --> M_F[01_introduction.md · config.yaml]

    classDef d fill:#0f172a,stroke:#0f172a,color:#fff
    classDef pkg fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef f fill:#0f766e,stroke:#0f172a,color:#fff
    class P d
    class SRC,T,SC,M pkg
    class SRC_F,T_F,SC_F,M_F,PY f
```

## Integration with Pipeline

### Script Discovery

The project module integrates with the analysis pipeline:

```python
# scripts/pipeline/stage_02_analysis.py uses project discovery
from infrastructure.project import discover_projects


def run_analysis_pipeline():
    projects = discover_projects(repo_root)

    for project in projects:
        if project.name == args.project:
            scripts = discover_analysis_scripts(project.path)
            # Execute scripts...
```

### Test Execution

Project tests are executed through the test pipeline:

```python
# scripts/pipeline/stage_01_test.py uses project validation
from infrastructure.project import validate_project_structure


def run_project_tests(project_name: str):
    project_dir = repo_root / "projects" / project_name

    is_valid, message = validate_project_structure(project_dir)
    if not is_valid:
        logger.error(f"Invalid project: {message}")
        return False

    # Run pytest on project tests...
```

## Configuration

### pyproject.toml

Projects can include standard Python project metadata:

```toml
[project]
name = "my_research"
version = "0.1.0"
description = "Novel research on X"
authors = [
    {name = "Dr. Researcher", email = "researcher@uni.edu"}
]
dependencies = ["numpy", "scipy", "matplotlib"]
```

### Manuscript Config

Research projects can include manuscript configuration:

```yaml
paper:
  title: "My Research Title"
  subtitle: "Optional Subtitle"

authors:
  - name: "Dr. Researcher"
    email: "researcher@uni.edu"
    affiliation: "University Name"
```

## Testing

Run the project module tests from the root of a Template checkout.

```bash
# Test project discovery functionality
uv run pytest tests/infra_tests/project/test_discovery.py -v

# Test with real project structures
uv run pytest tests/infra_tests/project/test_project_scaffold_factory.py::test_discover_projects_finds_flat_project -v
```

## Error Handling

### Common Validation Errors

**Missing src/ directory:**
```python
(False, "Missing required directory: src")
# Solution: Create src/ directory with Python files
```

**Empty src/ directory:**
```python
(False, "src/ directory contains no Python files")
# Solution: Add Python modules to src/
```

**Project not found:**
```python
(False, "Project directory does not exist: projects/myproject")
# Solution: Create project or check spelling
```

## Best Practices

### Project Organization

- **Consistent naming**: Use descriptive project names
- **Independent scope**: Keep projects focused on single research questions
- **Standard structure**: Follow template conventions for compatibility
- **Documentation**: Include README.md in each project

### Development Workflow

- **Validation first**: Check project structure before development
- **Incremental building**: Start with minimal structure, expand as needed
- **Regular testing**: Run project tests frequently during development
- **Clean commits**: Keep project and template changes separate

## Architecture

```mermaid
graph TD
    A[Project Module] --> B[Discovery]
    A --> C[Validation]
    A --> D[Metadata]

    B --> E["discover_projects"]
    C --> F["validate_project_structure"]
    D --> G["get_project_metadata"]

    E --> H[ProjectInfo dataclass]
    F --> I[Validation results]
    G --> J[Metadata dictionary]

    H --> K[Pipeline Integration]
    I --> K
    J --> K
```

## Optional: Per-Project Setup Hook

A project may ship a one-time bootstrap script that runs at Stage 0:

- `projects/<name>/scripts/setup_hook.py` — preferred, cross-platform.
- `projects/<name>/scripts/setup_hook.sh` — POSIX-only fallback (skipped on Windows).

```python
from infrastructure.project import (
    find_setup_hook,
    preflight_setup_hook,
    run_project_setup_hook,
)

hook = find_setup_hook(Path("projects/my_research"))
ok, errors = preflight_setup_hook(Path("projects/my_research"))
ran_ok = run_project_setup_hook(Path("projects/my_research"))
```

Hooks may declare an optional `setup_hook.yaml` manifest alongside the script:

```yaml
description: "Install Lean toolchain and pre-build Mathlib"
required_tools: ["elan", "lake"]   # must be on PATH before the hook runs
required_env: ["HF_TOKEN"]          # must be set (presence only)
timeout_sec: 1800                   # overrides PROJECT_SETUP_HOOK_TIMEOUT_SEC
skip_if_env: ["CI_NO_HOOKS"]        # truthy values disable the hook entirely
```

All fields are optional. A project without `setup_hook.yaml` behaves
exactly as before. The default timeout is 3600 s and can be overridden
globally with `PROJECT_SETUP_HOOK_TIMEOUT_SEC`.

Set `PROJECT_SETUP_HOOK_DRY_RUN=1` to perform the preflight checks and
log what *would* run without invoking the hook — useful for CI dry-runs
and local debugging.

**Windows portability**: provide a `setup_hook.py`. The `.sh` fallback is
POSIX-only and is skipped with a warning on Windows hosts.

## See Also

- [AGENTS.md](AGENTS.md) - technical documentation
- [manuscript/README.md](manuscript/README.md) - Manuscript utilities
- [Template `scripts/AGENTS.md`](https://github.com/docxology/template/blob/main/scripts/AGENTS.md) - Pipeline integration
- [../../projects/AGENTS.md](https://github.com/docxology/template/blob/main/projects/AGENTS.md) - Multi-project overview

### Project-scoped required auxiliary acceptance

Literature live adapters retain the complete producer run under each cell's
`literature-originals/`, with a hash-bound index and canonical native receipt,
before checking capability status. Failed and blocked originals remain available
in the ordinary auxiliary artifact. Transport uses the existing file/byte bounds
and original operation deadline; retained diagnostics grant no acceptance.

The capability-group v2 interpreter descriptor uses `executable` and `sha256`
for the original absolute runtime identity. It is not a repository artifact
binding. The strict reader still checks that executable and hash against the
actual producer process and original runtime; both generic artifact walkers
retain their absolute-path refusals. Group v1 DATA remains retained historical
evidence and is never rewritten or upgraded to grant current admission.

Disposable Pitch pipelines obtain repository facts from the complete original
Root as explicitly bound DATA. `public_acceptance_auxiliary_reference.py`
admits its actual Git HEAD and Source fingerprint with `PublicReference` under
the original auxiliary deadline, then nominates the three existing
`TEMPLATE_PUBLIC_REFERENCE_*` fields. The copied execution source still has no
Git metadata; the DATA root never becomes an import path. Preserve both the
held reference's final unchanged check and Pitch's `ReferenceSession` closure.
Missing or conflicting source custody must fail rather than use invented Git
facts or a different SDK.

`auxiliary_matrix_plan.py` partitions every Linux-owned auxiliary requirement
into one complete serial operation per public project and a separate Root
checks cell. `public_acceptance_auxiliary_cli --matrix-json` emits this Source
matrix; `--matrix-cell <cell> --timeout-seconds 1800` executes one whole cell.
The hosted workflow admits four concurrent cells. This deliberately changes
aggregate scheduling and compute allowance from the former global operation.
It does not qualify earlier failed invocations or remove any gate.

`auxiliary_matrix_hosted.py` live-authenticates each unique same-run producer,
attempt, artifact and archive digest through the fixed GitHub read API. Its
immutable original retains the existing reader deadline. Candidate and fresh
release readers use `auxiliary_matrix_validation.py` to require the full
disjoint gate union and every original project graph. Parsed metadata cannot
construct this authority. Root's six artifacts, Darwin print custody and full
native-format custody retain their separate owners.

The matrix reader authenticates each retained project output against the
producer archive and its content hash. A project can write a JSON array or
link to a figure relative to its own directory. The pipeline validator checks
those files against the original output inventory. Receipt traversal follows
the links in the surrounding evidence and stops at the project files.

Nested pipeline supervisors forward up to 256 KiB of each original console
stream into the retained outer worker streams while execution is active.
Progress lines identify preparation and launch; all forwarded text is
diagnostic only. It cannot replace original process or completion receipts.

The Source-only Active refresh observer lives in active_pipeline_diagnostics.py. It reads the actual project's literal REQUIRED_OUTPUTS registry without importing domain code, records confined phase hashes and bounded raw generated JSON/compiled sections, and invokes genuine project validators under the nominated interpreter with physical-source checks. Missing, malformed, oversized, linked, and foreign-source observations remain unavailable; diagnostic records grant no acceptance. Run it as python -m infrastructure.project.active_pipeline_diagnostics with the selected project src and current Root on PYTHONPATH.

The public_acceptance_literature_readback.py selected-cell diagnostic consumes
one completed same-SHA ARL workflow artifact through fixed authenticated read
APIs. It preserves the downloaded ZIP and exact run/job/artifact observations,
refuses occupied or incomplete originals, and runs the full independent reader
on a new read-only import. Select diagnostic_arl_readback in the registered
native-preflight workflow and supply the producer run, attempt and exact SHA;
keep that branch frozen through both dispatches. It starts no provider/model
work and does not authorize aggregate acceptance or release.


`public_root_policy_census.py` composes the existing original canonical census,
same-environment family ledger and optional existing draft author. Review
classifications are exhaustive Source JSON with exact module/family/source and
member/fixture-observation hashes; the helper only binds the fresh census
identities into new decision DATA. Only canonical Linux 3.14 emits a draft;
other supported targets independently collect and check the same template.
Neither collection nor a draft installs policy or grants runtime/release acceptance.

### Portable project-test measurement custody

`public_acceptance_pipeline_measurement.py` retains the genuine pipeline child's
executor-held test-measurement anchor and every original project artifact. The
portable v2 pipeline manifest binds the unchanged raw measurement, coverage JSON,
coverage database and all declared callbacks to canonical current-root copies.
Its independent reader checks the complete inventory, original coordinates,
Source/runtime/run context, actual callback outcomes and branch coverage.
Pipeline child stream files are created and exported in the same Source-owned
outer cell coordinate; raw process JSON is never rewritten during export.
