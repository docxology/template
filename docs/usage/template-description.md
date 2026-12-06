# Research Project Template

The template organizes research code, tests, manuscript source, and generated
artifacts around a shared pipeline. Start with the [root quickstart](../../README.md#quickstart),
then use the [examples showcase](examples-showcase.md) to choose a project
that matches your work.

## What the template provides

- Reusable build and validation infrastructure in `infrastructure/`, with
  domain code in each project's `src/`, tests in `tests/`, and orchestration in
  `scripts/`. See the [architecture overview](../core/architecture.md).
- Markdown manuscripts in `manuscript/`, with cross-references and generated
  figures and values from project analysis. See [manuscript semantics](../guides/manuscript-semantics.md).
- PDF, HTML, and slides by default, with DOCX and EPUB opt-in through
  `render.formats` in `manuscript/config.yaml`. Rendering tools depend on the
  format. See [output formats](output-formats.md).
- Project working output under `projects/<qualified-name>/output/` and copies
  of final deliverables under `output/<qualified-name>/` after the copy stage.
  See the [development workflow](../core/workflow.md#project-working-output).

## Prepare a checkout

Root requires Python 3.14 or newer and uses 3.14 by default. The Root
acceptance matrix exercises Python 3.14 and 3.15. Prepare the root environment
with `uv sync --locked`, then follow the selected project's instructions for
its own runtime and the system tools required by the formats you enable.
[Python runtime support](../maintenance/python-runtime-support.md) ·
[Startup and setup](../guides/startup-and-setup.md)

Use the [fork guide](../guides/fork-an-exemplar.md) to copy an exemplar, then
edit the project's metadata and manuscript. Select private working projects by
their qualified name, for example `working/my_project`. The [run guide](../RUN_GUIDE.md)
explains discovery and pipeline modes.
