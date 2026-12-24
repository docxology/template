#!/usr/bin/env bash
################################################################################
# Weekly Backup Script
# Backs up the .cache directory (excluding transient tmp files).
# Intended to be run weekly via cron.
#
# Usage: ./scripts/shell/backup-weekly.sh [remote-host]
################################################################################

set -euo pipefail

fail() {
    local status="$1"
    shift
    printf 'ERROR: %s\n' "$*" >&2
    exit "${status}"
}

validate_remote() {
    local value="$1"
    if [[ ! "${value}" =~ ^([A-Za-z0-9][A-Za-z0-9._-]*@)?[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
        fail 2 "Invalid remote host '${value}'. Use an SSH alias, hostname, or user@hostname without options, whitespace, slashes, or colons."
    fi
}

REMOTE="${1:-backup}"
validate_remote "${REMOTE}"
DATE=$(date +%Y-%U)  # Year-Week number
# BACKUP_LOG overrides the default log path for tests and isolated runs.
LOG="${BACKUP_LOG:-/tmp/backup-weekly-${DATE}.log}"

echo "Starting weekly cache backup to ${REMOTE}: week ${DATE}" | tee "${LOG}"

# Verify source exists
if [[ ! -d ".cache" ]]; then
    echo "⚠️  No .cache directory to backup — skipping" | tee -a "${LOG}"
    exit 0
fi

# rsync excluding temporary and volatile subdirectories
set +e
rsync -av --compress --progress \
    --exclude='tmp/*' \
    --exclude='downloads/tmp/*' \
    .cache/ \
    "${REMOTE}:.cache/" \
    2>&1 | tee -a "${LOG}"
SYNC_EXIT=${PIPESTATUS[0]}
set -e
if [[ ${SYNC_EXIT} -eq 0 ]]; then
    echo "✅ Weekly cache backup completed: $(date)" | tee -a "${LOG}"
    exit 0
else
    echo "❌ Backup failed with exit code ${SYNC_EXIT}" | tee -a "${LOG}"
    exit ${SYNC_EXIT}
fi
