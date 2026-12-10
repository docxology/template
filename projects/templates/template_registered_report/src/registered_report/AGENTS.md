# registered_report - AGENTS.md

Keep validation deterministic. Do not read result files inside the core validators unless callers pass the data explicitly.

The `figures/` package owns immutable label/filename/caption/generator specs
alongside the deterministic renderers (plus the deterministic manuscript cover
spec in `figures/cover_art.py`); the thin `scripts/generate_figures.py` script owns
output mirroring and JSON I/O.
