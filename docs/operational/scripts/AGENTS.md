# Operations Scripts

## Overview

Technical guide for `docs/operational/scripts/` — operational helper scripts referenced by the runbook and maintenance docs.

## Files

| File | Purpose |
|------|---------|
| `rotate-logs.sh` | Implements separate Hermes and project log retention. See the [archive move issue](../maintenance.md#log-rotation). |

## Key Conventions

- Scripts are standalone shell scripts (`set -euo pipefail`).
- Run from repo root unless noted otherwise.
- `rotate-logs.sh` is also documented in [`../maintenance.md`](../maintenance.md).

## See Also

- [README.md](README.md) — Quick navigation
- [../runbook.md](../runbook.md) — Operations runbook
- [../maintenance.md](../maintenance.md) — Maintenance procedures
