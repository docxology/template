# modules/ - Advanced Modules

> **Advanced infrastructure modules** documentation

**Quick Reference:** [Modules Guide](modules-guide.md) | [Scientific Simulation](scientific-simulation-guide.md) | [PDF Validation](pdf-validation.md) | [Per-Module Guides](guides/)

## Purpose

Use the [Modules Guide](modules-guide.md) to find Layer 1 packages, then
follow the [per-module index](guides/) to the owning documentation. The
[infrastructure API reference](../reference/api-reference.md) lists public
Python exports.

## Contents

| File | Purpose | Audience |
|------|---------|----------|
| [`modules-guide.md`](modules-guide.md) | Guide for infrastructure modules | Developers |
| [`scientific-simulation-guide.md`](scientific-simulation-guide.md) | Scientific simulation and analysis system | Researchers |
| [`pdf-validation.md`](pdf-validation.md) | PDF validation system documentation | Developers |
| [`literature-search-and-references.md`](literature-search-and-references.md) | Literature search and reference management module | Researchers |

### Per-Module Guides (`guides/`)

| Task | Guide |
| --- | --- |
| Run a pipeline from a checkout or find its installed command | [Orchestration](guides/orchestration-module.md) |
| Discover projects and validate their layout | [Project discovery](guides/project-module.md) |
| Build configured document formats | [Rendering](guides/rendering-module.md) |
| Check outputs and find diagnostics | [Validation](guides/validation-module.md) |
| Find another package or configuration guide | [Per-module index](guides/) |

## Quick Navigation

### Understanding Advanced Modules

→ Read **[Modules Guide](modules-guide.md)** - Modules guide

### Scientific Computing

→ Study **[Scientific Simulation Guide](scientific-simulation-guide.md)** - Simulation system

### PDF Quality

→ Reference **[PDF Validation](pdf-validation.md)** - Validation system

## Available Modules

Importable package names and counts are tracked in [COUNTS.md](../_generated/COUNTS.md). Per-module deep dives live in [guides/](guides/); `config/` and `docker/` are configuration directories rather than Python packages.

## Related Documentation

- **[`../reference/api-reference.md`](../reference/api-reference.md)** - API documentation
- **[`../RUN_GUIDE.md`](../RUN_GUIDE.md)** - Pipeline integration
- **[`../core/architecture.md`](../core/architecture.md)** - System architecture

## See Also

- [`../documentation-index.md`](../documentation-index.md) - documentation index
- [`../README.md`](../README.md) - Documentation hub overview
