# Environment setup

Prepare the workspace from the repository root before running `run.sh` or the environment validation stage. Install uv using the [dependency guide](build/dependency-management.md#installing-uv). The runtime floor and supported versions are in [Python runtime support](../maintenance/python-runtime-support.md).

```bash
uv sync --locked
bash scripts/shell/setup-system-deps.sh --check --prepared-python "$PWD/.venv/bin/python"
uv run --no-sync python scripts/pipeline/stage_00_setup.py --project templates/template_code_project
./run.sh --help
```

The environment setup script verifies Python, the selected project's structure and prerequisites, and the system tools its render configuration needs. The script name uses the `stage_00` prefix. In the default pipeline it runs after output cleanup. To select a different project, use its qualified name from the [public exemplar roster](../_generated/active_projects.md) or the local project layout.

## Configuration files

- `projects/<scope>/<name>/manuscript/config.yaml` holds manuscript metadata and rendering settings. See [Configuration](config/configuration.md).
- Use the [environment variable template](../../infrastructure/config/.env.template) for optional credentials and provider settings. Keep actual values in the local environment or a private `.env` file.

## Related guides

- [Headless deployment](../CLOUD_DEPLOY.md) covers system prerequisites and noninteractive runs.
- [Docker operations](docker.md) covers running with Compose.
- [Pipeline commands](../RUN_GUIDE.md) lists stages and flags.
- [Operations runbook](runbook.md) covers operational checks and incident response.
