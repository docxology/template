# Reference Documentation

## Overview

Technical guide for `docs/reference/` — API docs, glossary, FAQ, workflows, and quick reference materials.

## Files

| File | Purpose |
|------|---------|
| `api-reference.md` | Generated public exports for Layer 1 infrastructure packages |
| `api-project-modules.md` | Project-side module API reference |
| `glossary.md` | Comprehensive glossary of terms |
| `standalone-repo-checklist.md` | Machine-checkable standalone repository conformance checklist (`scripts/audit/check_repo_conformance.py`) |
| `faq.md` | Frequently asked questions |
| `quick-start-cheatsheet.md` | One-page essential commands |
| `common-workflows.md` | Step-by-step task recipes |
| `copypasta.md` | Ready-to-use content for sharing the template |
| `copypasta-diagrams.md` | Diagram copypasta blocks |
| `copypasta-outreach.md` | Outreach / social copypasta |
| `opengauss-naming.md` | math-inc Open Gauss CLI vs Huawei DBMS (disambiguation) |

## Key Conventions

- **Layer 2 examples**: prefer paths under [`projects/templates/template_code_project/`](../../projects/templates/template_code_project/); other active projects → [_generated/active_projects.md](../_generated/active_projects.md).
- `api-reference.md` covers Layer 1 exports, and `api-project-modules.md` routes readers to Layer 2 APIs.
- FAQ answers are kept concise with links to detailed guides
- Workflow recipes follow consistent format: context → steps → verification
- Glossary terms are alphabetized and cross-referenced

## See Also

- [README.md](README.md) — Quick navigation
- [API Reference](api-reference.md) — Full API docs
- [Modules Guide](../modules/modules-guide.md) — Module-level docs
