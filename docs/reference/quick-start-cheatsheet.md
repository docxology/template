# ⚡ Quick Start Cheatsheet

> **One-page reference** for essential commands and workflows

Follow [Startup and setup](../guides/startup-and-setup.md) for Python and
system tools. Use the [manuscript guide](../guides/getting-started.md) to start
writing.

## 🚀 Essential Commands

### Setup Commands

```bash
git clone https://github.com/docxology/template.git
cd template
uv sync --locked
uv sync --locked --project projects/templates/template_code_project --extra dev \
  --python "$PWD/.venv/bin/python"

./run.sh --pipeline --project templates/template_code_project --mode core
```

Preparation installs the Root and Code exemplar environments. The core
pipeline uses those prepared environments to test, analyze, render, validate,
and copy the selected project's outputs.

### Daily Workflow Commands

```bash
# Run the Code exemplar's tests
uv run --no-sync --offline python scripts/pipeline/stage_01_test.py \
  --project templates/template_code_project --project-only

# Regenerate analysis outputs
uv run --no-sync --offline python scripts/pipeline/stage_02_analysis.py \
  --project templates/template_code_project

# Check manuscript Markdown
uv run --no-sync --offline python -m infrastructure.validation.cli markdown \
  projects/templates/template_code_project/manuscript/
```

Open `output/templates/template_code_project/pdf/template_code_project_combined.pdf`
after the copy stage.

### Build Pipeline Commands

```bash
# Inspect the selected core stages
uv run --no-sync --offline python -m infrastructure.core.pipeline describe-pipeline \
  --project templates/template_code_project --mode core --format table

# Check a copied PDF separately
uv run --no-sync --offline python -m infrastructure.validation.cli pdf \
  output/templates/template_code_project/pdf/template_code_project_combined.pdf
```

The [run guide](../RUN_GUIDE.md) lists individual stage entry points and
prerequisites.

## 📁 Directory Structure Quick Reference

```mermaid
flowchart TB
    R[template/]
    R --> INF[infrastructure<br/>Reusable infrastructure · Layer 1]
    R --> SC[scripts<br/>Root pipeline orchestrators]
    R --> T[tests<br/>Infrastructure test suite]
    R --> PR[projects<br/>Multiple research projects]
    R --> OUT[output<br/>Final generated deliverables]

    PR --> TEMPLATES[templates/]
    TEMPLATES --> CP[template_code_project/]
    CP --> CP_SRC[src<br/>Business logic · Layer 2]
    CP --> CP_T[tests<br/>Project-specific tests]
    CP --> CP_M[manuscript<br/>Research sections + config.yaml]
    CP --> CP_SC[scripts<br/>Thin orchestrators for data/figures]

    classDef root fill:#0f172a,stroke:#0f172a,color:#fff
    classDef pkg fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef sub fill:#0f766e,stroke:#0f172a,color:#fff
    class R root
    class INF,SC,T,PR,OUT,TEMPLATES,CP pkg
    class CP_SRC,CP_T,CP_M,CP_SC sub
```

## 🔧 Common Workflows

### Create a New Document Section

Add `08_new_section.md` under the Code exemplar's `manuscript/` with an
H1 such as `# New Section {#sec:new_section}`. Refer to it as
`[@sec:new_section]` from other sections and rerun the core pipeline.

### Add a New Figure
```bash
# 1. Create script in project's scripts/ directory
vim projects/templates/template_code_project/scripts/my_figure.py

# 2. Import from the project package (thin orchestrator pattern)
# from template_code_project.core.optimizer import gradient_descent

# 3. Generate and save to the project's output/figures/
# 4. Declare it in figure_registry.json, including concise alt text
# 5. Reference in manuscript with Pandoc syntax:
# ![Visible caption.](../output/figures/my_figure.png){#fig:my_figure}
```

### Add New Source Code

Add a module under `src/template_code_project/analysis/` and its tests under
`tests/analysis/` inside the Code exemplar. Import the module from project
scripts and run the project test command above.

### Fix Test Coverage

Use the prepared Code exemplar environment to report uncovered lines in its
own `src/` tree. Inspect the `Missing` column and rerun after adding tests.

```bash
(
  cd projects/templates/template_code_project
  .venv/bin/python -m pytest tests/ --cov=src --cov-report=term-missing --cov-fail-under=90
)
```

## 📝 Quick Syntax Reference

### Cross-References
```markdown
# Section reference
See [@sec:methodology].

# Equation reference
From [@eq:objective].

# Figure reference
[@fig:convergence_plot] shows...
```

### Equations
```markdown
$$
f(x) = x^2 + 2x + 1
$$ {#eq:my_equation}

Reference it: [@eq:my_equation]
```

### Figures
```markdown
![Visible caption; inject any changing statistics from the canonical analysis
output.](../output/figures/my_figure.png){#fig:my_figure width=80%}

Reference it: [@fig:my_figure]
```

## 🐛 Quick Troubleshooting

| Problem | Quick Fix |
|---------|-----------|
| **Tests fail** | Check the project test output. Use the [coverage command](#fix-test-coverage) for missing lines. |
| **Analysis fails to import a dependency** | Prepare the selected [project's own environment](../../projects/README.md#prepare-one-canonical-projects-environment) and check its declared dependencies. |
| **PDF fails** | Check `pandoc --version` and `xelatex --version`. |
| **Figures missing** | Regenerate analysis outputs and check the [figure registry and labels](../guides/figures-and-analysis.md). |
| **References show ??** | Check label spelling and existence. |
| **Project absent from discovery** | Check for `src/` with Python files and a `tests/` directory. See [project layout and lifecycle](../../projects/README.md). |
| **Config warnings** | Nest custom keys under `project_config:`. |

## 📊 Key Metrics

See the [generated counts](../_generated/COUNTS.md) for measured repository
facts and coverage gates. The
[development testing guide](../development/testing/testing-guide.md)
covers the full infrastructure suite.

## 🎯 Quick Decision Tree

**I want to...**

- **Just write documents** → [Getting Started Guide](../guides/getting-started.md)
- **Add figures** → [Figures and Analysis](../guides/figures-and-analysis.md)
- **Write tests** → [Testing and Reproducibility](../guides/testing-and-reproducibility.md)
- **Understand architecture** → [Architecture](../core/architecture.md)
- **Contribute** → [Contributing](../development/contributing.md)
- **Fix a problem** → [FAQ](../reference/faq.md)

## 🔗 Essential Links

- **[Guide](../core/how-to-use.md)** - All 12 skill levels
- **[Common Workflows](../reference/common-workflows.md)** - Step-by-step recipes
- **[FAQ](../reference/faq.md)** - Common questions
- **[Glossary](../reference/glossary.md)** - Terms and definitions
- **[Documentation Index](../documentation-index.md)** - All docs

## 💡 Pro Tips

- See the [generated stage table](../core/workflow.md#canonical-stage-table-generated)
  for stage selection and order.
- Read the selected project's `output/logs/pipeline.log` for errors from a
  single-project run.
- Follow the [thin orchestrator pattern](../architecture/thin-orchestrator-summary.md)
  when adding project scripts.

---

**Need more details?** See **[Documentation Index](../documentation-index.md)**

For current local status, run the commands above and consult
[`docs/_generated/COUNTS.md`](../_generated/COUNTS.md).
