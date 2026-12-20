# Prose Project API documentation

Read the [project instructions](../agent_instructions.md), then use the [API map](README.md) to find the owning implementation. Verify Python signatures against the [package exports](../../src/template_prose_project/__init__.py) and CLI flags against the script sources. Keep internal helpers, output records and optional local review distinct from the package API.

Use relative links to files under the project `src/`, `scripts/`, and `docs/` directories. Use pinned upstream links for Template monorepo entry points. Describe manuscript configuration paths in code spans because the standalone mirror can relocate the authored directory. Follow the [output conventions](../output_conventions.md) for generated files and use the [rendering guide](../rendering_pipeline.md) for the stage sequence.

Review optional local review by inspecting its source. Run it only under a separately requested live review with a configured local model. Use the deterministic analysis, figures and hydration stages when checking ordinary prose output.
