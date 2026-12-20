# API documentation guide

Start with the [API reference](README.md) and [project invariants](../../AGENTS.md).

- Check signatures and return values in [source](../../src/textbook) and script options in [the entry scripts](../../scripts). Update the relevant API row when a supported name, default, output, or failure mode changes.
- Keep public draft authoring interfaces separate from the internal manuscript pipeline. Use `units` in configuration examples and keep the existing `--part` flag spelling.
- Describe generated outlines as drafts and preserve the existing-file behavior of the scaffold. Use temporary draft locations for future runtime checks. The canonical manuscript uses completion-mode acceptance.
- Keep generated-diagram fallback, structural audit, and native render acceptance distinct. Link to the [standalone guide](../../STANDALONE.md) for runtime preparation.
