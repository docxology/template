# Storybook Scripts

Build all pages, the PDF, contact sheet and manifest from the project root.

```bash
uv run python scripts/90_build_storybook_pdf.py
```

For a single preview, choose a cover or numbered page command.

```bash
uv run python scripts/10_render_cover.py
uv run python scripts/20_render_page_01.py
uv run python scripts/32_render_page_13.py
```

From the repository root, Stage 02 runs the full builder once as configured in
`manuscript/config.yaml`.

```bash
uv run python scripts/pipeline/stage_02_analysis.py --project templates/template_storybook
```
