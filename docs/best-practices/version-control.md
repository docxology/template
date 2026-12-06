# Version Control Best Practices

Use a short-lived branch, keep changes reviewable, and commit only the sources
and evidence this repository owns. The [contribution guide](../development/contributing.md)
covers contributor setup and pull requests.

## Git workflow recommendations

In a contributor fork with `upstream` set to the template repository:

```bash
git status --short --branch
git fetch upstream
git switch -c docs/update-workflow upstream/main
```

Review your existing work before switching branches. Stage explicit paths and
inspect the staged diff before committing:

```bash
git add docs/core/workflow.md
git diff --cached --check
git diff --cached
git commit -m "docs: clarify the development workflow"
```

Use Conventional Commit prefixes such as `docs:`, `fix:`, `feat:`, and
`test:`. Include the reason and relevant issue in the body when the change needs
more context. Push the topic branch to your fork and open a pull request against
the template's `main`. Follow the [repository branch policy](../../.github/AGENTS.md#branch-protection)
for required checks.

## Resolve conflicts and recover work

Update a branch using the workflow agreed with your collaborators. During a
merge or rebase, inspect `git status`, resolve the affected files, stage only
the resolutions, then use `git merge --continue` or `git rebase --continue`
as appropriate. Re-run the checks for the resolved files. Coordinate history
rewrites on a branch other people are already using.

Use `git stash push -m "describe the work"` for temporary tracked changes
and inspect them with `git stash list` before applying them. To recover a
commit, find it in `git reflog` and use `git branch recovered-work <commit>`
to preserve it for inspection.

## Public and private files

Only canonical public exemplar project trees under `projects/templates/`
belong in this repository. Keep private projects in the external sidecar
repository and its local lifecycle mirrors. The same public/private boundary
applies to `fonds/`, `rules/`, and `tools/`. Review the actual
[.gitignore](../../.gitignore) and [private projects guide](../maintenance/private-projects-repo.md)
before staging project or resource changes.

Canonical public exemplars can track approved deterministic publication
evidence. Logs, checkpoints, caches, and build intermediates are local
runtime files. The [tracking guard](../../scripts/audit/check_tracked_all.py)
covers the public/private boundary. The [generated-artifact guard](../../scripts/audit/check_tracked_generated_artifacts.py)
checks the separate output policy.

If a secret reached a commit, revoke or rotate it and tell the repository owner
privately. Coordinate any history cleanup with the maintainers and check the
affected remotes and clones. Use the [private reporting channel](../../.github/SECURITY.md)
for security vulnerabilities.

## Collaboration and review

Run the checks for the changed surface in a prepared environment. For a docs
change, start with the [documentation validation sequence](../AGENTS.md#documentation-validation-sequence).
In your pull request, name the tests or audits you ran, their outcomes, and any
evidence that needs renewed verification after a change. For a change to
project code, also follow the project's own build and test contract.

## Tagging and releases

Root package versions and exemplar package versions are maintained
independently. Follow the [release boundary](../maintenance/release-boundary.md)
for coordinated root metadata, exact-source audits, hosted required acceptance,
the matching annotated tag, and the authenticated publication handoff. A
successful pull request check establishes the normal contribution outcome.
Preserve earlier tag identities and release evidence.

For a standalone project, follow its own versioning and release instructions
and the [publication runbook](../guides/publication-runbook.md). Public
GitHub releases can trigger external archival. Complete the explicit consent
step in the release boundary before publishing.
