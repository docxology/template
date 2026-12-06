# Headless Cloud Server Deployment

Prepare the system tools and the locked Python environment before running a manuscript pipeline on Linux or macOS. The local `core` mode works without an Ollama server. Individual projects and render formats can require additional tools.

## System tools

On Debian or Ubuntu, install Git, curl, Pandoc, and a XeLaTeX distribution:

```bash
sudo apt-get update
sudo apt-get install -y curl git pandoc lmodern texlive-xetex \
  texlive-latex-extra texlive-latex-recommended texlive-fonts-recommended texlive-fonts-extra
```

On macOS with Homebrew:

```bash
brew install git pandoc
brew install --cask mactex-no-gui
export PATH="/Library/TeX/texbin:$PATH"
```

Use the repository's [checksum-verified uv installer](operational/build/dependency-management.md#installing-uv) and add its installation directory to your `PATH`. `uv` selects the interpreter in [`.python-version`](../.python-version). The package requires CPython 3.14 or newer. For supported minors and the qualification matrix, see [Python runtime support](maintenance/python-runtime-support.md).

## Prepare the checkout

Run these commands from the repository root after cloning upstream or your fork:

```bash
git clone https://github.com/docxology/template.git
cd template
uv sync --locked
bash scripts/shell/setup-system-deps.sh --check --prepared-python "$PWD/.venv/bin/python"
./run.sh --help
```

The root [`pyproject.toml`](../pyproject.toml) defines the default groups and optional features. [`uv.lock`](../uv.lock) records the resolved dependencies. The default install includes the development, rendering, DisCoPy, steganography, and public-exemplar groups. Add a specific feature group when required, for example `uv sync --locked --group dotenv`.

[`run.sh`](../run.sh) and [`secure_run.sh`](../secure_run.sh) expect an existing prepared interpreter and default to `.venv/bin/python`. Set `TEMPLATE_ROOT_PYTHON` to an absolute interpreter path to nominate a different prepared environment. The [Environment Setup stage](../scripts/pipeline/stage_00_setup.py) checks the interpreter, Python packages, build tools and project prerequisites. Prepare those dependencies explicitly before dispatch.

If a project uses its own Python dependencies, prepare its environment using its own checked-in lock. For example:

```bash
uv sync --locked --directory projects/templates/template_code_project --all-extras
```

Analysis stage scripts use the project's `.venv` when available and the prepared workspace interpreter otherwise. See the [dependency guide](operational/build/dependency-management.md) for project-level setup.

## Run a project

Use the qualified project name from the [public exemplar roster](_generated/active_projects.md).

```bash
./run.sh --pipeline --project templates/template_code_project --mode core
./run.sh --pipeline --project templates/template_code_project --mode core --resume
```

`core` is the default. `--mode live` adds the manuscript review and translation stages. The generated [pipeline table](RUN_GUIDE.md#core-pipeline-stages--executive-reporting) lists the selected, declared and opt-in stages.

Run an individual stage from the checkout with its already prepared dependencies:

```bash
uv run --no-sync python scripts/pipeline/stage_00_setup.py --project templates/template_code_project
uv run --no-sync python scripts/pipeline/stage_03_render.py --project templates/template_code_project
uv run --no-sync python scripts/pipeline/stage_04_validate.py --project templates/template_code_project
```

## Headless configuration

`run.sh` sets `MPLBACKEND=Agg` when it is unset. Export `MPLBACKEND=Agg` before calling a plotting script directly if your environment requires a noninteractive backend. Set `LOG_LEVEL=0` for debug output and `LOG_TERMINAL_VERBOSE=1` for full console prefixes. See [Logging output](operational/logging/output-design.md).

Set format preferences in `render.formats` in the project's `manuscript/config.yaml`. An explicit `ENABLE_PDF`, `ENABLE_HTML`, `ENABLE_SLIDES`, `ENABLE_DOCX`, or `ENABLE_EPUB` environment value takes precedence over that format's YAML setting. The [render configuration](../infrastructure/rendering/config.py) owns the defaults and supported values. Pandoc is required for document conversion. Enabled PDF or slide output also requires XeLaTeX.

For model-assisted feedback or translation, prepare the Ollama server and configured model with the [LLM integration guide](guides/llm-integration-guide.md). Use `--mode live` after verifying the provider. A child exit `2` permits a skip only when the current policy-bound receipt validates. A required live acceptance cell stays blocked if its provider or model is unavailable.

## Docker

From the repository root:

```bash
docker compose -f infrastructure/docker/docker-compose.yml --profile dev up -d
docker compose -f infrastructure/docker/docker-compose.yml --profile dev exec research-template bash
```

Enable the optional Ollama service with both `--profile dev --profile ollama`. Compose bind-mounts the checkout over the image workspace, so prepare a container-local environment before using that shell. The checked-in image installs TeX. Prepare Pandoc and any project-specific system tools before running the manuscript pipeline. See the [Docker operations guide](operational/docker.md).

## CI and release qualification

The ordinary [CI workflow](../.github/workflows/ci.yml) runs functional checks on Ubuntu using the [shared setup action](../.github/actions/setup-python-env/action.yml) and locked sync. The action pins uv and selects the default Python runtime. The separate [required acceptance workflow](../.github/workflows/platform-required-acceptance.yml) defines the supported Python and OS qualification lanes. Follow the [release boundary](maintenance/release-boundary.md) for evidence and publication requirements.

## Troubleshooting

- If `uv` is unavailable after installation, check the directory the installer reported and add it to `PATH`.
- If dispatch reports a blocked prepared interpreter, run `uv sync --locked` and verify `.venv/bin/python --version` or check the nominated `TEMPLATE_ROOT_PYTHON`.
- If setup reports missing Pandoc, XeLaTeX or TeX packages, install the missing tools and rerun `scripts/shell/setup-system-deps.sh --check` with the same prepared interpreter.
- If a sync or build runs out of space, check the checkout and relevant cache or container volumes with `df -h`.

See [Environment troubleshooting](operational/troubleshooting/environment-setup.md) and [Build-tool troubleshooting](operational/troubleshooting/build-tools.md) for further diagnostics.
