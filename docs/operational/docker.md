# Docker Operations Guide

Use [Docker](https://docs.docker.com/get-docker/) with [Docker Compose](https://docs.docker.com/compose/install/) to run the repository in a development container. The [Dockerfile](../../infrastructure/docker/Dockerfile) owns the Python base image, verified uv installer pin, and system packages. It uses the interpreter declared in the repository's [`.python-version`](../../.python-version) for the locked environment.

## Start Compose

Run the following from the repository root:

```bash
docker compose -f infrastructure/docker/docker-compose.yml --profile dev up -d
docker compose -f infrastructure/docker/docker-compose.yml --profile dev exec research-template bash
```

To start a local Ollama sidecar as well, enable both profiles:

```bash
docker compose -f infrastructure/docker/docker-compose.yml --profile dev --profile ollama up -d
```

The [Compose file](../../infrastructure/docker/docker-compose.yml) mounts the host repository at `/home/research/template`, persists top-level `output/` in the `output_data` named volume, and keeps the development service available for `exec`. The development service publishes port `8000` for tools you start separately. The optional Ollama service publishes `11434` and stores its models in the `ollama_data` volume. Compose sets `OLLAMA_HOST=http://ollama:11434` for the development service.

## Prepare the environment inside the container

The checkout mount covers the workspace and its image-built `.venv`. Create a container-local environment outside that mount and nominate its interpreter:

```bash
export UV_PROJECT_ENVIRONMENT=/home/research/container-venv
export TEMPLATE_ROOT_PYTHON="$UV_PROJECT_ENVIRONMENT/bin/python"
uv sync --frozen
./run.sh --help
```

The image includes a TeX distribution. A manuscript run requires Pandoc, which the Dockerfile does not install. Provision Pandoc and project-specific system dependencies in the image you use, then verify them before running:

```bash
bash scripts/shell/setup-system-deps.sh --check --prepared-python "$TEMPLATE_ROOT_PYTHON"
./run.sh --pipeline --project templates/template_code_project --mode core
```

The checkout remains writable from the container. Check host or volume ownership if a write fails. Use the [deployment guide](../CLOUD_DEPLOY.md#system-tools) for the base system tools and the project's setup documentation for its additional dependencies.

## Inspection and stop

```bash
docker compose -f infrastructure/docker/docker-compose.yml --profile dev logs -f research-template
docker compose -f infrastructure/docker/docker-compose.yml --profile dev --profile ollama down
```

After a Dockerfile change, rebuild with `docker compose -f infrastructure/docker/docker-compose.yml --profile dev up -d --build`. Reconcile the container-local Python environment against the current lock after dependency changes.
