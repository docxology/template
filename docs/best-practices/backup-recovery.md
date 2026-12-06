# Backup and Recovery

Keep a recoverable copy of both the research source and the inputs and
evidence that cannot be reproduced on demand. Store each copy in a location
with access appropriate to its contents. The [version control guide](version-control.md)
covers what belongs in the public Template repository.

## What to preserve

| Material | Recovery source |
| --- | --- |
| Code, tests, scripts, documents, manuscript config, and dependency locks | A reviewed Git revision and an authorized remote or repository backup. |
| Private project source and inputs | The canonical private project checkout and its approved data store. Back up the private sidecar separately from the linked public Template checkout. |
| Credentials and private environment settings | The team's secret store or approved protected configuration backup. |
| Deposits, original release assets, evidence receipts, or irreplaceable generated data | The versioned publication or evidence store, including integrity records and permissions. |
| Virtual environments, test caches, and disposable intermediates | Recreate from source, the correct lockfile, and documented tools. |

A Git push preserves committed objects on the selected remote. Record the
revision and check that each intended source is present there. Untracked
work, input datasets, and ignored output need separate recovery paths.
Use the [private projects guide](../maintenance/private-projects-repo.md)
for sidecar ownership and the [release boundary](../maintenance/release-boundary.md)
for original publication evidence and tag identities.

## Repository full-snapshot helper

The paired rsync helpers transfer the operator's Hermes state, repository
cache, and repository output to fixed snapshot labels. Use the
[operational backup procedure](../operational/maintenance.md#backup-helpers-and-acceptance-boundary)
for destination setup, the remote round trip, and receipt interpretation.

Review the source and destination mapping before connecting:

```bash
bash scripts/shell/backup-full.sh --dry-run backup before-maintenance
```

The helper refuses to overwrite a finalized snapshot. Restore writes to a
private scratch directory, checks the versioned layout, compares the restored
bytes to the current snapshot, and leaves its receipt there. The operator
owns the storage policy and the source revision, dataset, and credential
backups.

## Restore and verify

1. Preserve the current working state before attempting recovery. Identify the
   intended revision, input versions, and original artifact records.
2. Restore into a separate location. Check the files, permissions, and
   recorded hashes before copying them into an active project.
3. Follow [Startup and Setup](../guides/startup-and-setup.md) to prepare the
   original locked runtime and system tools. Rebuild disposable outputs with
   the documented project command and compare them with the saved evidence.
4. Verify the recovered artifacts and record any missing inputs, differences,
   and recovery limits. Keep original publication receipts and archive records
   with their corresponding releases.

A local restore exercise verifies that trial's bytes and layout. Confirm that
the configured off-site store can actually return the required backup and
check its evidence separately.
