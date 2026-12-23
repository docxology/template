#!/usr/bin/env python3
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_ROOT.parents[2]
for candidate in (PROJECT_ROOT, PROJECT_ROOT / "src", REPO_ROOT):
    text = str(candidate)
    if text not in sys.path:
        sys.path.insert(0, text)

from infrastructure.rendering.manuscript_injection import write_resolved_manuscript_tree
from template_madlib.artifact_writers import StaleArtifactsError
from template_madlib.manuscript_variables import generate_variables, save_variables


def main() -> int:
    """CLI entry point."""
    try:
        variables = generate_variables(PROJECT_ROOT, verify_artifacts=True)
    except StaleArtifactsError as exc:
        producer = PROJECT_ROOT / "scripts" / "01_generate_madlib_artifacts.py"
        if os.environ.get("PIPELINE_RUN_ID"):
            print(f"{exc}. Run {producer.name} before hydration.", file=sys.stderr)
            return 1
        # A standalone render also sets PROJECT_DIR, but has no analysis run.
        subprocess.run([sys.executable, str(producer)], check=True)
        variables = generate_variables(PROJECT_ROOT, verify_artifacts=True)
    out_path = PROJECT_ROOT / "output" / "data" / "manuscript_variables.json"
    save_variables(variables, out_path)
    write_resolved_manuscript_tree(PROJECT_ROOT, variables)
    print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
