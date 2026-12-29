# Verifying a Template change

Prepare the locked developer environment with `uv sync --locked`. Run the
checks below from the root for changes to source selection or fleet auditing.

```sh
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff check
uv run python -m infrastructure.project.public_scope source-paths | xargs uv run mypy
uv run pytest tests/infra_tests/core/test_config_loader*.py tests/infra_tests/rendering/test_manuscript_discovery.py
uv run pytest tests/infra_tests/project/test_standalone_conformance*.py
uv run python scripts/audit/check_standalone_conformance.py --repo . --visibility public
```

[Build the root manuscript](manuscript/README.md) through the render and
validation stages. Inspect the actual PDF, figures and bibliography. For
HTML, enable it for both stages and open the generated index. Verify the
report and its source bindings. A successful static audit alone cannot
establish that a manuscript renders.

A change to the shared SDK also needs the affected project tests, coverage
and required [CI checks](development/ci.md). Record the exact revision and
check outcome. Keep release qualification separate from a development build.
