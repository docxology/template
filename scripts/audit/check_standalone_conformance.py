#!/usr/bin/env python3
"""Thin CLI for standalone docxology repository conformance audits."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from infrastructure.project.standalone_conformance import (  # noqa: E402
    audit_fleet,
    audit_repo,
    default_profile,
    format_fleet_report,
    format_report,
    format_stub_result,
    json_dump,
    parse_as_of,
    write_stubs,
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--repo", "--root", dest="repo", type=Path, default=None, help="Repository checkout path")
    target.add_argument("--fleet", type=Path, default=None, help="Directory containing standalone repo checkouts")
    parser.add_argument("--visibility", choices=("public", "private"), default=None)
    parser.add_argument("--profile", type=Path, default=None, help="Explicit compliance_profile.yaml path")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON")
    parser.add_argument("--strict", action="store_true", help="Fail when recommended warnings exist")
    parser.add_argument(
        "--require-calver", action="store_true", help="Require YYYY.MM.DD[.N] and aligned version declarations"
    )
    parser.add_argument(
        "--respect-mirror-publications",
        action="store_true",
        help="Recognize export-bound historical Zenodo, CodeMeta and eligible public exemplar citations",
    )
    parser.add_argument("--as-of", default=None, help="Audit date YYYY-MM-DD for exemption expiry (default: today)")
    parser.add_argument("--output", type=Path, default=None, help="Write the report (JSON with --json) to this path")
    parser.add_argument(
        "--write-stubs",
        "--fix",
        dest="write_stubs",
        action="store_true",
        help="Create minimal missing stub files without overwriting existing content",
    )
    parser.add_argument(
        "--check-gh",
        action="store_true",
        help="Query GitHub repository Actions permissions and workflow states via gh",
    )
    parser.add_argument(
        "--print-default-profile",
        action="store_true",
        help="Print the default machine-readable compliance profile and exit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.print_default_profile:
        print(json_dump(default_profile(args.visibility or "public")))
        return 0
    try:
        as_of = parse_as_of(args.as_of)
    except ValueError as exc:
        print(f"error: invalid --as-of value: {exc}", file=sys.stderr)
        return 2
    if args.fleet is not None:
        if args.write_stubs:
            print("error: --write-stubs is only supported with --repo/--root", file=sys.stderr)
            return 2
        fleet = audit_fleet(
            args.fleet,
            visibility=args.visibility,
            as_of=as_of,
            check_gh=args.check_gh,
            require_calver=args.require_calver,
            respect_mirror_publications=args.respect_mirror_publications,
        )
        rendered = json_dump(fleet) if args.as_json else format_fleet_report(fleet)
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        print(rendered, end="" if rendered.endswith("\n") else "\n")
        ok = fleet["strict_ok"] if args.strict else fleet["ok"]
        return 0 if ok else 1
    repo = args.repo if args.repo is not None else Path(".")
    stub_result: dict[str, list[str]] | None = None
    if args.write_stubs:
        stub_result = write_stubs(repo, visibility=args.visibility, profile_path=args.profile, as_of=as_of)
        if not args.as_json:
            print(format_stub_result(stub_result))
    report = audit_repo(
        repo,
        visibility=args.visibility,
        profile_path=args.profile,
        as_of=as_of,
        check_gh=args.check_gh,
        require_calver=args.require_calver,
        respect_mirror_publications=args.respect_mirror_publications,
    )
    if args.as_json:
        rendered = json_dump({"stubs": stub_result, "report": report} if stub_result is not None else report)
    else:
        rendered = format_report(report)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="" if rendered.endswith("\n") else "\n")
    ok = report["strict_ok"] if args.strict else report["ok"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
