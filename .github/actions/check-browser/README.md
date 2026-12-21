# check-browser

This action selects the runner's installed Google Chrome for native checks.

```yaml
- name: Select the installed browser
  if: matrix.browser
  uses: ./.github/actions/check-browser
```

Linux selects `/opt/google/chrome/chrome`. macOS selects
`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`. The action
requires an executable regular file, refuses a symlink and checks for
`resources.pak` in the Linux application directory or the macOS framework.
It runs `"$chrome" --version` before exporting `CHROME_EXECUTABLE_PATH`.

The `test-infra` and `test-contract` jobs of [`ci.yml`](../../workflows/ci.yml)
use this action. [Native document setup](../setup-acceptance-documents/action.yml)
also calls it on macOS to replace the documentation linter's separate headless
shell selection. Native setup keeps its own Linux check and diagnostic in the
step that prepares TeX.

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

The browser semantics tests also need Pandoc and both pinned MathJax
archives. Prepare them once in the checkout with
`python -m infrastructure.reporting.native_dependency_preparation --repo-root .`.
Then run `python -m pytest --no-cov -q tests/infra_tests/reporting/test_native_browser_semantics.py`.
The tests copy only the dependency declarations and archives into a separate
fixture, run the actual audited observer, and verify the reported findings
against the retained DOM and screenshots.

[numbered.py](numbered.py) and [print.py](print.py) require the pinned
Pandoc and pandoc-crossref pair. The changed browser structure contract in
[CI](../../workflows/ci.yml) already installs both. For a local rerun with
those tools on the path, use
`python -B -m pytest --no-cov -q --timeout=120 --durations=6 .github/actions/check-browser/{numbered,print}.py`.
One test can read a whole textbook and its individual sections. The TeX job
also runs [pdf_scripts.py](pdf_scripts.py) with XeLaTeX, Latin Modern and
Poppler to check the printed positions and destinations of note markers.
It checks that both raster tools belong to the original execution, even
when a child closure stores local payload names alongside the PDF records.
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

The [PDF probes](pdf_scripts.py) exercise the control payload reader with real
compressed frames and a fresh directory. Run `python -B -m pytest --no-cov -q
.github/actions/check-browser/pdf_scripts.py -k control_payloads` to check
role binding, exact file membership and record order locally.

The [hosted reader probes](hosted_scripts.py) check workflow step names,
upload timing, attempt isolation and refusal of partial reader inputs.
Run them locally with `python -B -m pytest --no-cov -q .github/actions/check-browser/hosted_scripts.py`.

These focused tests support debugging. The full acceptance reader separately
verifies the archived render and original process evidence.

## Editing

- Never weaken a `test` to a warning: a missing or aliased browser must fail the
  job, not silently skip native controls.
- Keep the export name `CHROME_EXECUTABLE_PATH`; the rendering and publication
  readers resolve it by that name.
- Run `actionlint` after edits and keep the sibling README/AGENTS pair current.

## Linux reader diagnostics

The `office` diagnostic in the platform workflow runs `office.py` and
`calibre.py` separately from Chrome. The former checks Writer and Impress
controls against the installed converters. The latter compares the two
batched package queries with individual queries, then checks the Calibre
and Qt files selected by the live tools. Use the full profile and leave
the diagnostic input empty for qualification.
