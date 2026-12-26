#!/usr/bin/env python3
"""Audit a standalone repository against the docxology repo conformance checklist."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from infrastructure.project.repo_conformance import check_repo_conformance, format_repo_conformance  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository checkout to audit")
    parser.add_argument("--visibility", choices=("public", "private"), default="public")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    report = check_repo_conformance(args.root, visibility=args.visibility)
    print(json.dumps(report, indent=2, sort_keys=True) if args.as_json else format_repo_conformance(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
