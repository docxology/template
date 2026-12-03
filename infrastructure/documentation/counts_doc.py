"""Renderer for the generated ``docs/_generated/COUNTS.md`` factsheet.

This closes the last open doc-drift loop in the repo: ``COUNTS.md`` (formerly
the hand-maintained ``COUNTS.md``) is the only ``docs/_generated`` file
that historically had no generator, so ~40 commits chased its drift by hand.

The factsheet pins a small set of *volatile literals* that the codebase moves
underneath it:

- the tracked ``infrastructure/`` Python-file count (``git ls-files`` ∩ ``*.py``);
- the project-scope and publishing infrastructure ``pytest --collect-only`` totals;
- the public exemplar roster (from
  :func:`infrastructure.project.public_scope.public_project_names`);
- the importable ``infrastructure/`` package list.

These are all *derived from the live tree* by this module so ``--check`` can fail
when reality drifts from the committed doc. The matching gates live in
``tests/infra_tests/test_docs_discovery_consistency.py`` and parse the literals
back out via the markers ``Last refreshed count: **N**`` and
``Result: **N** project-scope ... **N** publishing tests``.

Per-exemplar collection totals are derived live with ``pytest --collect-only``.
Coverage remains a separately labelled measured snapshot because recomputing all
public exemplar coverage gates during every documentation check would be
prohibitively slow.
The snapshot verifier uses the shared ``release`` test profile (slow tests are
included; long-running, benchmark, and live-service tests remain explicit) so
its method matches the public release matrix and has a bounded subprocess.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from infrastructure.core.testing.project_test_matrix import ProjectTestTask, run_project_test_matrix
from infrastructure.core.testing.pytest_orchestration import (
    build_project_pytest_command,
    parse_project_workers,
)
from infrastructure.core.runtime.environment import get_subprocess_env
from infrastructure.documentation.counts_coverage import (
    COVERAGE_MEASUREMENT_TIMEOUT_SECONDS,
    COVERAGE_PROVENANCE_RELATIVE_PATH,
    COVERAGE_PROVENANCE_SCHEMA_VERSION,
    COVERAGE_SOURCE_INVENTORY_MODE,
    CoverageVerificationResult,
    EXEMPLAR_SNAPSHOT,
    EXEMPLAR_SNAPSHOT_DATE,
    ExemplarSnapshot,
    _coverage_measurement_command,
    _coverage_measurement_data_file,
    _rewrite_exemplar_snapshot,
    build_coverage_provenance,
    exemplar_source_hash,
    measure_exemplar_coverage,
    validate_coverage_provenance,
    verify_exemplar_coverage_result,
    write_coverage_provenance,
)
from infrastructure.project.public_scope import public_project_names

__all__ = [
    "COVERAGE_MEASUREMENT_TIMEOUT_SECONDS",
    "COVERAGE_PROVENANCE_RELATIVE_PATH",
    "COVERAGE_PROVENANCE_SCHEMA_VERSION",
    "COVERAGE_SOURCE_INVENTORY_MODE",
    "DOC_RELATIVE_PATH",
    "EXEMPLAR_SNAPSHOT",
    "EXEMPLAR_SNAPSHOT_DATE",
    "CoverageVerificationResult",
    "ExemplarSnapshot",
    "CountsFacts",
    "_coverage_measurement_command",
    "_coverage_measurement_data_file",
    "_rewrite_exemplar_snapshot",
    "build_coverage_provenance",
    "check_counts_doc",
    "collect_facts",
    "exemplar_source_hash",
    "infrastructure_packages",
    "measure_exemplar_coverage",
    "project_test_count",
    "publishing_test_count",
    "render_counts_doc",
    "tracked_infra_python_count",
    "validate_coverage_provenance",
    "verify_exemplar_coverage_result",
    "write_counts_doc",
    "write_coverage_provenance",
]

DOC_RELATIVE_PATH = Path("docs/_generated/COUNTS.md")

# Date the volatile-literal counts and module list were last refreshed (UTC).


def tracked_infra_python_count(repo_root: Path, *, tracked_paths: tuple[str, ...] | None = None) -> int:
    """Count Root git-tracked infrastructure Python files (matches the gate).

    An explicit tuple can come from an already admitted immutable Root index;
    its caller owns that admission and final custody verification. Without that
    input, ordinary checkout discovery retains its original Git behavior.
    """
    if tracked_paths is not None:
        return sum(path.startswith("infrastructure/") and path.endswith(".py") for path in tracked_paths)
    tracked = subprocess.run(  # noqa: S603 - fixed argv, repo-local git
        ["git", "ls-files", "infrastructure"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return sum(1 for path in tracked if path.endswith(".py"))


def _collected_count(repo_root: Path, rel_path: str) -> int:
    """Return the ``pytest --collect-only`` total for ``rel_path``."""
    proc = subprocess.run(  # noqa: S603 - fixed argv, repo-local pytest
        [sys.executable, "-m", "pytest", rel_path, "--collect-only", "-q", "--no-cov"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    )
    match = re.search(r"(?P<count>\d+) tests? collected", proc.stdout)
    if not match:
        raise RuntimeError(f"could not parse collected count for {rel_path}:\n{proc.stdout}")
    return int(match.group("count"))


def _exemplar_collected_count(repo_root: Path, name: str) -> int:
    """Collect an exemplar in its own declared environment."""
    project_root = repo_root / "projects" / "templates" / name
    environment = get_subprocess_env()
    existing_pythonpath = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        f"{repo_root}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else str(repo_root)
    )
    # Use the canonical project-test command builder. In particular, invoke
    # pytest as ``python -m pytest`` instead of selecting a project-local
    # console-script wrapper. Console scripts embed an absolute interpreter
    # path and survive checkout moves, while the resolved interpreter remains
    # usable; routing through the module therefore makes counts derivation
    # relocation-safe without deleting or repairing a user environment.
    scratch_parent = Path(tempfile.gettempdir()).resolve()
    if scratch_parent.is_relative_to(repo_root.resolve()):
        raise ValueError("Exemplar collection scratch must be outside the repository")
    # pytest-benchmark initializes file storage even during collection.
    with tempfile.TemporaryDirectory(prefix="template-counts-collection-", dir=scratch_parent) as scratch:
        command = build_project_pytest_command(
            project_root,
            ["tests/", "--collect-only", "-q", "--no-cov", f"--template-benchmark-storage={scratch}"],
        )
        proc = subprocess.run(  # noqa: S603 - selected interpreter, fixed arguments
            command,
            cwd=project_root,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
    if proc.returncode != 0:
        raise RuntimeError(
            f"could not collect exemplar {name} (exit {proc.returncode}):\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    match = re.search(r"(?P<count>\d+) tests? collected", proc.stdout)
    if not match:
        raise RuntimeError(f"could not parse collected count for {name}:\n{proc.stdout}")
    return int(match.group("count"))


def _collect_exemplar_counts(
    repo_root: Path,
    qualified_projects: tuple[str, ...],
    *,
    project_workers: str | int | None = None,
) -> dict[str, int]:
    """Collect public exemplars through the bounded shared project matrix."""
    workers = parse_project_workers(project_workers)
    tasks: list[ProjectTestTask] = []
    for index, qualified_name in enumerate(qualified_projects):
        project_root = repo_root / "projects" / qualified_name
        environment = get_subprocess_env()
        existing_pythonpath = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = (
            f"{repo_root}{os.pathsep}{existing_pythonpath}" if existing_pythonpath else str(repo_root)
        )
        tasks.append(
            ProjectTestTask(
                index=index,
                project_name=qualified_name,
                command=tuple(
                    build_project_pytest_command(
                        project_root,
                        ["tests/", "--collect-only", "-q", "--no-cov"],
                    )
                ),
                cwd=project_root,
                env=environment,
                timeout_seconds=300,
                capture_output=True,
            )
        )

    counts: dict[str, int] = {}
    for result in run_project_test_matrix(tasks, workers=workers):
        if result.returncode != 0:
            raise RuntimeError(
                f"could not collect exemplar {result.project_name} (exit {result.returncode}):\n"
                f"{result.detail}\n{result.output_tail}"
            )
        match = re.search(r"(?P<count>\d+) tests? collected", result.output_tail)
        if not match:
            raise RuntimeError(f"could not parse collected count for {result.project_name}:\n{result.output_tail}")
        counts[result.project_name.split("/")[-1]] = int(match.group("count"))
    return {name: counts[name] for name in sorted(counts)}


def project_test_count(repo_root: Path) -> int:
    """Project-scope infrastructure test collection total."""
    return _collected_count(repo_root, "tests/infra_tests/project/")


def publishing_test_count(repo_root: Path) -> int:
    """Publishing infrastructure test collection total."""
    return _collected_count(repo_root, "tests/infra_tests/publishing/")


def infrastructure_packages(repo_root: Path) -> list[str]:
    """Importable (``__init__.py``-bearing) ``infrastructure/`` subpackages."""
    infra = repo_root / "infrastructure"
    return sorted(p.parent.name for p in infra.glob("*/__init__.py") if not p.parent.name.startswith("_"))


@dataclass(frozen=True)
class CountsFacts:
    """The volatile literals derived from the live tree for COUNTS.md."""

    public_projects: list[str]
    packages: list[str]
    infra_py_count: int
    project_tests: int
    publishing_tests: int
    exemplar_tests: dict[str, int]


def collect_facts(repo_root: Path, *, project_workers: str | int | None = None) -> CountsFacts:
    """Derive every volatile literal COUNTS.md pins from the live tree."""
    qualified_projects = tuple(sorted(public_project_names(repo_root)))
    public_projects = [name.split("/")[-1] for name in qualified_projects]
    return CountsFacts(
        public_projects=public_projects,
        packages=infrastructure_packages(repo_root),
        infra_py_count=tracked_infra_python_count(repo_root),
        project_tests=project_test_count(repo_root),
        publishing_tests=publishing_test_count(repo_root),
        exemplar_tests=_collect_exemplar_counts(repo_root, qualified_projects, project_workers=project_workers),
    )


def _roster_block(names: list[str]) -> str:
    return "\n".join(f"- `{name}`" for name in names)


def _packages_block(packages: list[str]) -> str:
    return "\n".join(f"- {pkg}" for pkg in packages)


def _exemplar_table(exemplar_tests: dict[str, int]) -> str:
    rows = [
        "| Project | Tests collected | `src/` line+branch coverage |",
        "|---------|-----------------|----------------------------|",
    ]
    for row in EXEMPLAR_SNAPSHOT:
        if row.name in exemplar_tests:
            rows.append(f"| `{row.name}` | {exemplar_tests[row.name]} | {row.coverage_pct} |")
    return "\n".join(rows)


def render_counts_doc(facts: CountsFacts) -> str:
    """Render the full COUNTS.md content from derived facts + measured snapshot."""
    roster = _roster_block(facts.public_projects)
    packages = _packages_block(facts.packages)
    n_pkgs = len(facts.packages)
    # Derived, never hand-written: the drift registry is the source of truth for
    # how many detectors actually run. `run_project_checks` additionally invokes
    # `check_project_scripts` beyond the registered PROJECT_CHECKS list.
    from infrastructure.project.drift.registry import PROJECT_CHECKS, REPO_CHECKS

    drift_detector_summary = f"{len(PROJECT_CHECKS) + 1}+{len(REPO_CHECKS)}"
    return f"""# Canonical Factsheet

> Auto-generated by `scripts/docgen/counts.py` from live repo state. Do not edit
> manually — run `uv run python scripts/docgen/counts.py --write` to refresh.

**Generated from live repo state.** Volatile literals are \
re-derived on every run: tracked `infrastructure/` Python-file count via \
`git ls-files infrastructure | grep .py` (**{facts.infra_py_count}**), \
project-scope + publishing test collection via `pytest --collect-only` \
(**{facts.project_tests}** / **{facts.publishing_tests}**), the public exemplar \
roster, and the importable module list. The per-exemplar test/coverage snapshot \
table is a measured snapshot with source-commit and source-hash provenance in
[`coverage_snapshot.json`](coverage_snapshot.json) (see Test Status).

This file aggregates verifiable facts from discovery scripts, CI configuration, and test execution. Human-written documentation should link here rather than duplicate lists or numbers.

## Project Roster

Private lifecycle projects live outside this public repo in a separate external repository (location set via `TEMPLATE_PRIVATE_PROJECTS_ROOT` or `.private_projects_root`). The simplified sidecar defaults to `working/` and `archive/`; optional `ongoing/` (long-lived projects with no publication target) and optional `active/` folders are still recognized when present. `run.sh`/`infrastructure.orchestration` symlinks existing private lifecycle folders into same-named typed subfolders under `template/projects/` (`working/*` → `projects/working/*`, `ongoing/*` → `projects/ongoing/*`, `archive/*` → `projects/archive/*`, optional `active/*` → `projects/active/*`, …) before discovery/rendering; only `projects/templates/` and optional `projects/active/` are default-rendered, while `working/`, `ongoing/`, and `archive/` are non-rendered mirrors for explicit targeted work. Override with `TEMPLATE_PRIVATE_PROJECTS_ROOT` or `.private_projects_root`; disable auto-sync with `TEMPLATE_SKIP_LINK_SYNC=1`; inspect with `uv run python -m infrastructure.orchestration link-projects --dry-run`.

**Public CI/documentation project scope** (`projects/`, filtered through `infrastructure.project.public_scope`; authoritative snapshot → [`active_projects.md`](active_projects.md)):

{roster}

`projects/_test_project/` is a stub layout used by validation tests only — omitted from `discover_projects()` (path may be absent in sparse checkouts; not a tracked exemplar tree).

**Work-in-progress projects** (`projects/working/`, not discovered/rendered): local-only symlinks to the private repo's `working/` projects — roster omitted from public docs; list with `ls projects/working/`.

**Ongoing projects** (`projects/ongoing/`, not discovered/rendered): local-only symlinks to the private repo's `ongoing/` projects — long-lived work with no publication target, roster omitted from public docs; render explicitly via the qualified name `ongoing/<name>`; list with `ls projects/ongoing/`.

**Archived projects** (`projects/archive/`, preserved but not executed): local-only symlinks to the private repo's `archive/` projects (roster omitted from public docs) — list with `ls projects/archive/`. When present, `projects/active/` is the hot-seat rendered set (same default discovery as `templates/`).

Regenerate [`active_projects.md`](active_projects.md) with:

```bash
uv run python scripts/docgen/active_projects.py
```

Default exemplar for paths: `projects/templates/template_code_project/`.

## Infrastructure Modules

Current importable Python subpackages under `infrastructure/` ({n_pkgs}):

{packages}

Plus `infrastructure/config/`, `infrastructure/docker/`, and `infrastructure/logrotate.d/` (configuration/documentation directories, not Python packages). Recount with:

```bash
find infrastructure -mindepth 1 -maxdepth 1 -type d -name '[!.]*' \\
  -exec sh -c 'test -f "$1/__init__.py" && basename "$1"' sh {{}} \\; | wc -l
```

Tracked Python modules (matches the drift gate):

```bash
git ls-files infrastructure | grep -c '\\.py$'
```

(Last refreshed count: **{facts.infra_py_count}** — re-derive with the command above; the literal drifts as the tree changes.)

See `infrastructure/AGENTS.md` for module-specific function signatures and entry points.

## Test Status

```bash
uv run pytest tests/infra_tests/project/test_discovery.py -q
```

Current collection commands:

```bash
uv run pytest tests/infra_tests/project/ --collect-only -q --no-cov
uv run pytest tests/infra_tests/publishing/ --collect-only -q --no-cov
```

Result: **{facts.project_tests}** project-scope infrastructure tests collected and **{facts.publishing_tests}** publishing tests collected. Full behavioral gates still live in CI and in the verification commands listed by the relevant `AGENTS.md` files.

**Exemplar `pytest --collect-only` totals** (derived live in each project's declared environment; coverage baseline dated {EXEMPLAR_SNAPSHOT_DATE}, rebound after changed-input measurements; coverage values use the shared `release` test profile):

{_exemplar_table(facts.exemplar_tests)}

Collection counts come from per-project `uv run pytest tests/ --collect-only -q --no-cov` runs. Coverage snapshots use genuine `release`-profile measurements and current source-input hashes. For hosted canonical batches, retain the original workflow receipt plus its run, attempt, artifact and SHA-256 custody; the receipt records the project, profile, source commit, source hash and measured percentage. This summary evidence does not retain a coverage database or permit independent recomputation. A successful canonical project batch can supply those measurements when its profile, project roster, coverage configuration and source inputs match, so the same suites need not run again. `uv run python scripts/docgen/counts.py --verify-coverage` remains the standalone measurement route using each project's declared environment, including `template_active_inference`'s project-owned toolchain. After changing an inventoried project coverage input—including source, tests, scripts, configuration, data, manuscript content, or dependency locks—rerun its coverage gate, then explicitly refresh provenance with `uv run python scripts/docgen/counts.py --refresh-coverage-provenance --write`; ordinary `--write` fails when coverage-input hashes no longer match. Generated output plus runtime, build, cache, and environment artifacts are excluded from that versioned inventory. Orchestration modules (`analysis.py`, `figures.py`, `dashboard.py`, `manuscript_variables.py`) are in the coverage denominator for the code exemplar; `experiment_config.py` is the shared loader for `manuscript/config.yaml` → `experiment:`.

Drift-checker coverage: `uv run python scripts/audit/check_template_drift.py --strict`. Repo `scripts/` fat files emit **WARNING**; project `scripts/` fat files emit **ERROR** through the thin-orchestrator detectors. Per-exemplar detectors include function name drift, test class drift, `__all__` doc drift, coverage floor drift, dead links, oversize `src/*.py`, blanket `except Exception`, mocks in tests, and canonical-file presence.

**Thin-orchestrator gates:**

| Gate | Command | Threshold |
| --- | --- | --- |
| Exemplar drift | `uv run python scripts/audit/check_template_drift.py --strict` | {drift_detector_summary} detectors |
| Module line count | `uv run python scripts/gates/module_line_count_check.py` | warn ≥800 / fail ≥950 (`infrastructure/`, `scripts/`); warn ≥150 / fail ≥250 (`projects/{{exemplar}}/scripts/` via `PUBLIC_PROJECT_NAMES`) |
| Unified health | `uv run python -m infrastructure.core.health` | optional `--gates=module-line-count` |
| Tracked public scope | `uv run python scripts/audit/check_tracked_all.py` | non-template paths under `projects/`, `fonds/`, `rules/`, and `tools/` |
| Generated artifacts | `uv run python scripts/audit/check_tracked_generated_artifacts.py` | prohibited generated state outside the canonical public-output allowlist |

Coverage gates (enforced in CI):

- infrastructure/ : >= 60% (measured baseline → [`docs/development/coverage-gaps.md`](../development/coverage-gaps.md))
- public template project `src/` trees : >= 90% (matrix project tests; Ruff uses `public_scope lint-paths`, while mypy uses the import-safe `source-paths`)

Run full suite with:

```bash
uv run python scripts/pipeline/stage_01_test.py --project template_code_project
```

## Command Conventions

Use `uv run` for reproducibility:

- Tests: `uv run python scripts/pipeline/stage_01_test.py --project <name>`
- Pipeline: `uv run python scripts/runner/execute_pipeline.py --project <name> --mode core`
- Interactive: `./run.sh`
- Specific test: `uv run pytest path/to/test.py::test_name -q`

Avoid raw `python3` or `pytest` in documentation.

## Output Layout

- Working outputs: `projects/{{name}}/output/`
- Final deliverables: `output/{{name}}/` (subdirectories per project: pdf/, figures/, data/, reports/)
- No root-level `output/pdf/` or `output/project_combined.md`

## Core Patterns

**Thin orchestrator**:

Scripts in `scripts/` and `projects/{{name}}/scripts/` import computation from `infrastructure.*` or `projects.{{name}}.src.*`. They handle only I/O, orchestration, and reporting.

**`template_code_project/src/` layout:**
- `optimizer.py`, `invariants.py` — math primitives, infrastructure-free
- `experiment_config.py` — `load_experiment_config()`; single parser for `manuscript/config.yaml` → `experiment:`
- `analysis.py` — experiment orchestration, stability/benchmark, validation, publishing, `main()`
- `figures.py` — matplotlib figure generators (uses `load_experiment_config`)
- `dashboard.py` — Plotly dashboard payload + HTML (`load_experiment_config`)
- `manuscript_variables.py` — `{{{{TOKEN}}}}` substitution (`load_experiment_config`, `quadratic_optimum`)

**No-mocks policy**: Tests use real computation, temp files (`tmp_path`), `pytest-httpserver` for HTTP, and `reportlab` for PDF tests.

**Reproducibility**: Fixed seeds, deterministic outputs, idempotent analysis scripts that skip if outputs exist.

## Pipeline Entry Points (from scripts/AGENTS.md)

See `scripts/AGENTS.md` for the pipeline entry-point inventory. The interactive menu's single source of truth is `infrastructure.orchestration.menu.MENU_OPTIONS`.

Key signatures:

- `execute_test_pipeline(...)` in `infrastructure.reporting.pipeline_test_runner`
- `discover_projects(root: Path) -> list[Project]`

## Validation Commands

```bash
uv run python -m infrastructure.validation.cli markdown projects/{{name}}/manuscript/
uv run python -m infrastructure.validation.cli pdf --project {{name}} --repo-root .
```

## Structure

```mermaid
flowchart TD
    Root[Root] --> Infra[infrastructure/ <br/>{n_pkgs} importable packages]
    Root --> Projects[projects/ <br/>see active_projects.md]
    Root --> Tests[tests/infra_tests/]
    Infra --> Core[core/ <br/>pipeline, logging, files, config]
    Projects --> Src[src/ <br/>project logic]
    Tests --> ProjectTests[project/test_*.py <br/>90% cov]
```

Link to this file from other documentation instead of repeating facts.

**Regeneration note:** Refresh [`active_projects.md`](active_projects.md) with `scripts/docgen/active_projects.py`. Re-derive this file with `uv run python scripts/docgen/counts.py --write` after meaningful CI or test-scale changes. Re-run `uv run python scripts/audit/check_template_drift.py --strict` and `uv run python scripts/gates/module_line_count_check.py` when drift or line-count gates change.
"""


def write_counts_doc(
    repo_root: Path,
    out_path: Path | None = None,
    *,
    facts: CountsFacts | None = None,
    project_workers: str | int | None = None,
) -> Path:
    """Render and write COUNTS.md; returns the written path.

    The canonical generated document is always provenance-gated.  An explicit
    alternate output path is a rendering API for caller-supplied facts (used by
    real-I/O tests and previews), so it must not rescan every public exemplar or
    imply that the alternate file is a certified repository snapshot.
    """
    target = out_path if out_path is not None else repo_root / DOC_RELATIVE_PATH
    canonical_target = repo_root / DOC_RELATIVE_PATH
    if target.resolve() == canonical_target.resolve():
        validate_coverage_provenance(repo_root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_counts_doc(facts or collect_facts(repo_root, project_workers=project_workers)),
        encoding="utf-8",
    )
    return target


def check_counts_doc(repo_root: Path, *, project_workers: str | int | None = None) -> tuple[bool, str]:
    """Return (in_sync, message) comparing on-disk COUNTS.md with a fresh render."""
    try:
        validate_coverage_provenance(repo_root)
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        return False, f"STALE coverage provenance: {exc}"
    doc_path = repo_root / DOC_RELATIVE_PATH
    rendered = render_counts_doc(collect_facts(repo_root, project_workers=project_workers))
    on_disk = doc_path.read_text(encoding="utf-8") if doc_path.is_file() else ""
    if rendered == on_disk:
        return True, "COUNTS.md: OK (in sync with live tree)"
    return False, f"STALE: {DOC_RELATIVE_PATH} differs from a fresh render — run --write"
