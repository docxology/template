# Standalone Repository Conformance Checklist

This checklist defines the machine-checkable subset of the docxology
public-repository standard for standalone repositories (public and private).
It is aligned with
[`docxology/template_docxology_public`](https://github.com/docxology/template_docxology_public)
(standard v0.1.0) and `docxology/template` conventions.

## Required surfaces

| Surface | Public | Private |
| --- | --- | --- |
| `README.md`, `AGENTS.md`, `CITATION.cff`, `CHANGELOG.md` | required | required |
| `LICENSE` | required | required or `NOTICE.md` |
| `CONTRIBUTING.md` | required | recommended |
| `pyproject.toml` (or `package.json`) with version | required | required |
| `docs/README.md`, `docs/api/README.md` | required | required |
| `docs/manuscript/` (`README.md`, `config.yaml`, `references.bib`, sections) | required | required |
| `tests/` with real test files | required | required |
| `.github/workflows/` invoking tests/build | required | required |
| `docs/AGENTS.md`, `docs/api/AGENTS.md`, `docs/manuscript/AGENTS.md` | recommended | recommended |
| `CITATION.cff` `date-released`, `CHANGELOG` `Unreleased` | recommended | recommended |

## Version consistency

The manifest version (`[project].version` or `package.json`), package
`__version__`, `CITATION.cff` `version`, newest released `CHANGELOG` heading,
and `docs/manuscript/config.yaml` `paper.version` should agree. Use SemVer
(`X.Y.Z`) or CalVer (`YYYY.MM.DD`).

## Run the audit

```bash
uv run python scripts/audit/check_repo_conformance.py --root /path/to/repo
uv run python scripts/audit/check_repo_conformance.py --root /path/to/private-repo --visibility private --json
```

The command exits non-zero when any required check fails. It is read-only,
offline, and uses only the Python standard library.

## Recommended upgrade path

1. Add missing required root files and docs surfaces; do not invent DOIs or
   release dates.
2. Align versions and add a metadata consistency test in the repository.
3. Add or re-enable CI workflows that run tests and docs/manuscript checks.
4. For private repositories, keep rights in `NOTICE.md`/`LICENSE` and never
   publish rendered outputs or DOIs.
