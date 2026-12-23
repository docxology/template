#!/usr/bin/env bash
################################################################################
# Daily Backup Script
# Backs up critical Hermes configuration and state (~/.hermes).
# Intended to be run daily via cron.
#
# Usage: ./scripts/shell/backup-daily.sh [remote-host]
#   remote-host defaults to 'backup' (must be SSH-configurable)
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
DATE=$(date +%Y-%m-%d)
# BACKUP_LOG overrides the default log path for tests and isolated runs.
LOG="${BACKUP_LOG:-/tmp/backup-${DATE}.log}"

echo "Starting daily backup to ${REMOTE}:${DATE}" | tee "${LOG}"

# Verify source exists
if [[ ! -d "${HOME}/.hermes" ]]; then
    echo "❌ Source directory missing: ${HOME}/.hermes" | tee -a "${LOG}"
    exit 1
fi

# Perform rsync with compression and progress
set +e
rsync -av --compress --progress \
    "${HOME}/.hermes/" \
    "${REMOTE}:~/.hermes/" \
    2>&1 | tee -a "${LOG}"
SYNC_EXIT=${PIPESTATUS[0]}
set -e

# Log summary
if [[ ${SYNC_EXIT} -eq 0 ]]; then
    echo "✅ Backup completed successfully: $(date)" | tee -a "${LOG}"
    exit 0
else
    echo "❌ Backup failed with exit code ${SYNC_EXIT}" | tee -a "${LOG}"
    exit ${SYNC_EXIT}
fi
