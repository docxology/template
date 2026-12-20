# check-browser

Composite action: select the runner's **installed** Google Chrome for native
consumer controls, or fail.

```yaml
- name: Select the installed browser
  if: matrix.browser
  uses: ./.github/actions/check-browser
```

The action asserts, in order:

1. `/opt/google/chrome/chrome` exists, is executable, and is **not** a symlink —
   the hosted runner also exposes a development Chromium snapshot and aliases.
2. `/opt/google/chrome/resources.pak` exists, so the runtime is a complete
   application bundle rather than a bare binary.
3. `"$chrome" --version` succeeds, proving the runtime starts.
4. `CHROME_EXECUTABLE_PATH` is exported for the later native consumer.

Callers: the `test-infra` and `test-contract` jobs of
[`ci.yml`](../../workflows/ci.yml). Both previously carried byte-identical copies
of this block, so it now exists once.

[`setup-acceptance-documents`](../setup-acceptance-documents/action.yml) keeps its
own Linux check: it runs inside a branch that also prepares TeX, must fail with a
preparation-specific message, and selects the browser only for `native` mode. That
block is not identical, so it was deliberately not folded into this action.

## Reproducing a rendering failure

Select `full` and the `browser` diagnostic in
[Platform required acceptance](../../workflows/platform-required-acceptance.yml).
The action selects the installed Chrome executable. The diagnostic runs
[paint.py](paint.py) for signed text, highlighted code, equations and figure
links, [responsive.py](responsive.py) for declared image sizes and real raster
pixels, [gallery.py](gallery.py) for the format gallery and [mermaid.py](mermaid.py)
for the diagram writers. [placement.py](placement.py) checks that published
diagrams stay with the correct consumer. The hosted checks require the
repository's pinned Node runtime and the installed Linux Chrome application.

[numbered.py](numbered.py) and [print.py](print.py) require the pinned
Pandoc and pandoc-crossref pair. The changed browser structure contract in
[CI](../../workflows/ci.yml) already installs both. For a local rerun with
those tools on the path, use
`python -B -m pytest --no-cov -q --timeout=120 --durations=6 .github/actions/check-browser/{numbered,print}.py`.
One test can read a whole textbook and its individual sections. The TeX job
also runs [pdf_scripts.py](pdf_scripts.py) with XeLaTeX, Latin Modern and
Poppler to check the printed positions and destinations of note markers.
Install the TeX Live plain generic collection for `soul.sty` and ReportLab
for the slide fixtures. Run [slides.py](slides.py) in the same environment
to check pagination, cross-references and the original text and image
sequence. The printed glossary check includes wrapped links and altered
destinations.

[contracts.py](contracts.py) checks that changing a single converter probe
selects the CI job that runs it. Keep the job and its
[source ownership](../../../infrastructure/core/testing/ci_test_ownership.py)
in sync when adding a probe.

For [figure input checks](figure_inputs.py), use the default locked Root
environment. The quick check uses a small citation graph and the Textbook
measurements. It runs in the native project provider job. To rerun both
complete Literature pipelines against their committed data, run
`python -B -m pytest --no-cov -q --durations=4 -m slow .github/actions/check-browser/figure_inputs.py .github/actions/check-browser/literature_inputs.py`.
The full check compares PNG bytes from separate plotting processes.
[Variable input checks](literature_inputs.py) verify the data the manuscript
generator reads before writing its results.

These focused tests support debugging. The full acceptance reader separately
verifies the archived render and original process evidence.

## Editing

- Never weaken a `test` to a warning: a missing or aliased browser must fail the
  job, not silently skip native controls.
- Keep the export name `CHROME_EXECUTABLE_PATH`; the rendering and publication
  readers resolve it by that name.
- Run `actionlint` after edits and keep the sibling README/AGENTS pair current.
