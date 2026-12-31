#!/usr/bin/env bash
# rotate-logs.sh — Rotate and compress old Hermes + project pipeline logs.
#
# Run from repo root:
#   bash docs/operational/scripts/rotate-logs.sh

set -euo pipefail

# --- Configuration ---
HERMES_LOG_DIR="$HOME/.hermes/logs"
DAYS_HERMES=30
DAYS_PROJECT=90
ARCHIVE_DIR="${HERMES_LOG_DIR}/archive"
# --- End Configuration ---

echo "=== Log Rotation ==="

# Rotate Hermes logs
if [[ -d "$HERMES_LOG_DIR" ]]; then
    if [[ -L "$HERMES_LOG_DIR" || -L "$ARCHIVE_DIR" ]]; then
        echo "Refusing symlinked log or archive directory: $ARCHIVE_DIR" >&2
        exit 1
    fi
    mkdir -p "$ARCHIVE_DIR"
    echo "Rotating Hermes logs (>$DAYS_HERMES days)..."
    # Both BSD and GNU find support -print0. With pipefail, a traversal
    # failure or a failed rotation stops us before project log deletion.
    # Match the literal archive path even if HOME contains pattern characters.
    (
        cd "$HERMES_LOG_DIR" || exit 1
        find . -path ./archive -prune -o -name "*.log" -type f -mtime "+$DAYS_HERMES" -print0
    ) |
    while IFS= read -r -d '' f; do
        f="$HERMES_LOG_DIR/${f#./}"
        target="$ARCHIVE_DIR/${f##*/}.gz"
        if [[ -e "$target" || -L "$target" ]]; then
            echo "Archive already exists: $target" >&2
            exit 1
        fi
        # Keep the original discoverable on retry. A no-clobber move can
        # return success without moving the temporary file, so check it too.
        temp=$(mktemp "$ARCHIVE_DIR/.rotate-logs.XXXXXXXX")
        if ! gzip -c "$f" > "$temp" || ! mv -n "$temp" "$target" || [[ -e "$temp" ]]; then
            rm -f "$temp"
            echo "Could not archive: $f" >&2
            exit 1
        fi
        rm "$f"
        echo "  Rotated: ${f##*/}"
    done
    echo "Done. Archived logs in: $ARCHIVE_DIR"
else
    echo "Hermes log directory not found at $HERMES_LOG_DIR (Hermes may not be installed)"
fi

# Rotate project pipeline logs
if [ -d "projects" ]; then
    echo ""
    echo "Rotating project logs (>$DAYS_PROJECT days)..."
    find projects -path "*/output/logs/*.log" -type f -mtime "+$DAYS_PROJECT" -delete
    echo "Done. Old project logs removed."
else
    echo "No projects/ directory found. Skipping project log rotation."
fi

echo ""
echo "=== Log rotation complete ==="
