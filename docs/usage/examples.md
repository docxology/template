# Project Configuration Examples

Start from a source copy of a public exemplar. The [fork guide](../guides/fork-an-exemplar.md)
prepares the copy and removes inherited release identities. The
[examples showcase](examples-showcase.md) helps you choose a seed.

## How configuration works

Edit `manuscript/config.yaml` in the new project to set the title, authors, and
render options. Keep package name and dependency changes in the project's
`pyproject.toml`. The [configuration guide](../operational/config/configuration.md)
describes the shared keys and project-owned settings.

### Example manuscript metadata

This excerpt can replace the corresponding metadata blocks in a fork without
changing its analysis or test settings:

```yaml
paper:
  title: "Convergence of gradient descent on quadratic objectives"
  version: "0.1.0"

authors:
  - name: "Alex Chen"
    email: "alex.chen@example.org"
    affiliation: "Research University"
    corresponding: true

keywords:
  - "gradient descent"
  - "optimization"
```

Use your actual ORCID if you have one. Omit `publication.doi` until the project
has an assigned DOI. Keep the rest of the exemplar's project-specific settings
and choose output formats with the [format reference](output-formats.md).

For consumers using the [metadata export API](../../infrastructure/core/config/loader.py),
`get_config_as_dict(..., respect_existing=True)` skips variables already set by
the caller. The metadata names are `PROJECT_TITLE`, `AUTHOR_NAME`,
`AUTHOR_ORCID`, `AUTHOR_EMAIL`, `AUTHOR_DETAILS`, and `DOI`. Edit the YAML
for the metadata rendered and published from a project.

## Build a configured fork

First prepare the runtime and system tools for your project. The
[fork guide](../guides/fork-an-exemplar.md#validate-the-fork) shows the preparation
for a new checkout-local project. If you copied the project to
`projects/working/my_project/`, target it by its qualified name:

```bash
./run.sh --pipeline --project working/my_project --mode core
```

The same command with `templates/template_code_project` selects the unmodified
public exemplar. Check the generated files and validation reports in the
project's `output/` and the copied deliverables under `output/<qualified-name>/`.
See the [development workflow](../core/workflow.md#project-working-output).

## Extend the tested optimizer

The [Code exemplar optimizer](../../projects/templates/template_code_project/src/template_code_project/core/optimizer.py)
and its [tests](../../projects/templates/template_code_project/tests/core/test_optimizer.py)
show how to keep numerical behavior in a tested package. This example runs
with the Code exemplar's prepared environment:

```python
import numpy as np

from template_code_project.core import gradient_descent, make_quadratic_problem

objective, gradient = make_quadratic_problem(
    A=np.array([[2.0, 0.0], [0.0, 1.0]]),
    b=np.array([1.0, 1.0]),
)
result = gradient_descent(
    initial_point=np.array([4.0, -3.0]),
    objective_func=objective,
    gradient_func=gradient,
    step_size=0.1,
)
print(result.solution, result.termination_reason)
```

When you add an optimizer, define convergence and invalid-input tests in the
project's test suite. Put the implementation in `src/` and have scripts call
it to prepare inputs, plot results, and write outputs. Use the [thin
orchestrator guide](../architecture/thin-orchestrator-summary.md) for the pattern
and [contributing](../development/contributing.md) for the repository checks.
