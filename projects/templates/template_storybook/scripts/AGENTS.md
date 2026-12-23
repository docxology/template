# AGENTS - `template_storybook/scripts`

Scripts in this directory are Stage-02 orchestrators. They choose a page or
final artifact and delegate all rendering behavior to `src/storybook/`.

Stage 02 runs `90_build_storybook_pdf.py` once. It renders every page in
`content/story.yaml` order and builds the PDF, contact sheet and manifest from
those images. Keep these outputs generated.

Use `10_render_cover.py` or the numbered page scripts for individual previews.
Running those scripts before the full builder would render every page twice.

Keep new scripts small and support `--project-root` so tests can run against a
temporary content tree.
