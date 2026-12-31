#!/usr/bin/env bash
################################################################################
# Shared Bash Utilities
#
# Common utilities for operational shell scripts (backup tiers, health-check,
# integration tests). Root pipeline entry points (`run.sh`, `secure_run.sh`)
# delegate to `python -m infrastructure.orchestration` and source
# `shell_bootstrap.sh` instead — they do not source this file.
#
# Contents: color codes, logging helpers, duration formatting, get_python_cmd,
# ensure_secure_run_environment, and related helpers.
################################################################################

# Color codes for output
readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly YELLOW='\033[1;33m'
readonly BLUE='\033[0;34m'
readonly MAGENTA='\033[0;35m'
readonly CYAN='\033[0;36m'
readonly WHITE='\033[1;37m'
readonly GRAY='\033[0;90m'
readonly BOLD='\033[1m'
readonly DIM='\033[2m'
readonly UNDERLINE='\033[4m'
readonly NC='\033[0m' # No Color

# Unicode box-drawing characters
readonly BOX_H='─'
readonly BOX_V='│'
readonly BOX_TL='┌'
readonly BOX_TR='┐'
readonly BOX_BL='└'
readonly BOX_BR='┘'
readonly BOX_T='┬'
readonly BOX_B='┴'
readonly BOX_L='├'
readonly BOX_R='┤'
readonly BOX_X='┼'

# Get script directory and repo root
# When sourced, BASH_SOURCE[1] is the script that sourced this file
# BASH_SOURCE[0] is this file (bash_utils.sh)
sourcing_script="${BASH_SOURCE[1]:-${BASH_SOURCE[0]}}"
SCRIPT_DIR="$(cd "$(dirname "$sourcing_script")" && pwd)"

# Keep a caller's explicit root. This helper lives in scripts/shell/ regardless
# of the working directory or the location of the script sourcing it.
if [[ -z "${REPO_ROOT:-}" ]]; then
    REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi

# Export for subprocess use
export PROJECT_ROOT="$REPO_ROOT"
# PYTHONPATH will be set dynamically based on project name in scripts

# ============================================================================
# Logging Functions
# ============================================================================

log_header() {
    local message="$1"
    local width=66
    local msg_len=${#message}
    local padding=$(( (width - msg_len - 2) / 2 ))
    echo
    echo -e "${BLUE}${BOX_TL}$(printf '%*s' "$width" '' | sed "s/ /${BOX_H}/g")${BOX_TR}${NC}"
    echo -e "${BLUE}${BOX_V}${NC}$(printf '%*s' "$padding" '')${BOLD}${message}${NC}$(printf '%*s' $((width - padding - msg_len)) '')${BLUE}${BOX_V}${NC}"
    echo -e "${BLUE}${BOX_BL}$(printf '%*s' "$width" '' | sed "s/ /${BOX_H}/g")${BOX_BR}${NC}"
}

log_stage() {
    # Display stage header with progress percentage and ETA.
    # Args:
    #   $1: Stage number (1-indexed)
    #   $2: Stage name
    #   $3: Total number of stages
    #   $4: Pipeline start time (optional, for ETA calculation)
    local stage_num="$1"
    local stage_name="$2"
    local total_stages="$3"
    local pipeline_start="${4:-}"

    echo
    local percentage=$((stage_num * 100 / total_stages))
    echo -e "${YELLOW}[${stage_num}/${total_stages}] ${stage_name} (${percentage}% complete)${NC}"

    # Calculate ETA if pipeline start time provided
    if [[ -n "$pipeline_start" ]]; then
        local current_time=$(date +%s)
        local elapsed=$((current_time - pipeline_start))
        if [[ $elapsed -gt 0 ]] && [[ $stage_num -gt 0 ]]; then
            local avg_time_per_stage=$((elapsed / stage_num))
            local remaining_stages=$((total_stages - stage_num))
            local eta=$((avg_time_per_stage * remaining_stages))
            echo -e "${CYAN}  Elapsed: $(format_duration "$elapsed") | ETA: $(format_duration "$eta")${NC}"
        fi
    fi

    echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

log_stage_start() {
    # Log stage start with consistent formatting.
    local stage_num="$1"
    local stage_name="$2"
    local total_stages="$3"
    echo -e "${BLUE}▶ Starting Stage ${stage_num}/${total_stages}: ${stage_name}${NC}"
}

log_stage_end() {
    # Log stage completion with consistent formatting.
    local stage_num="$1"
    local stage_name="$2"
    local duration="$3"
    echo -e "${GREEN}✓ Completed Stage ${stage_num}: ${stage_name} (${duration})${NC}"
}

log_success() {
    local message="$1"
    echo -e "${GREEN}✓${NC} ${message}"
}

log_error() {
    local message="$1"
    echo -e "${RED}✗${NC} ${message}"
}

log_info() {
    local message="$1"
    echo "  ${message}"
}

log_warning() {
    local message="$1"
    echo -e "${YELLOW}⚠${NC} ${message}"
}

# ============================================================================
# File Logging Functions
# ============================================================================

# Function to log to both terminal and log file
log_to_file() {
    local message="$1"
    local log_file="${PIPELINE_LOG_FILE:-}"

    # Always log to terminal
    echo "$message"

    # Also log to file if log file is set (strip ANSI codes)
    if [[ -n "$log_file" ]]; then
        echo "$message" | sed 's/\x1b\[[0-9;]*m//g' >> "$log_file" 2>/dev/null || true
    fi
}

# Wrapper functions to log bash output to file
log_header_to_file() {
    local message="$1"
    local log_file="${PIPELINE_LOG_FILE:-}"
    log_header "$message"
    if [[ -n "$log_file" ]]; then
        {
            echo "============================================================"
            echo "  $message"
            echo "============================================================"
        } >> "$log_file" 2>/dev/null || true
    fi
}

log_info_to_file() {
    local message="$1"
    local log_file="${PIPELINE_LOG_FILE:-}"
    log_info "$message"
    if [[ -n "$log_file" ]]; then
        echo "  $message" >> "$log_file" 2>/dev/null || true
    fi
}

log_success_to_file() {
    local message="$1"
    local log_file="${PIPELINE_LOG_FILE:-}"
    log_success "$message"
    if [[ -n "$log_file" ]]; then
        echo "✓ $message" >> "$log_file" 2>/dev/null || true
    fi
}

log_error_to_file() {
    local message="$1"
    local log_file="${PIPELINE_LOG_FILE:-}"
    log_error "$message"
    if [[ -n "$log_file" ]]; then
        echo "✗ $message" >> "$log_file" 2>/dev/null || true
    fi
}

log_warning_to_file() {
    local message="$1"
    local log_file="${PIPELINE_LOG_FILE:-}"
    log_warning "$message"
    if [[ -n "$log_file" ]]; then
        echo "⚠ $message" >> "$log_file" 2>/dev/null || true
    fi
}

# ============================================================================
# Structured Logging Functions
# ============================================================================

log_with_context() {
    # Log message with timestamp and optional context.
    # Args:
    #   $1: Log level (INFO, WARN, ERROR, SUCCESS)
    #   $2: Message
    #   $3: Optional context (function name, stage, etc.)
    local level="$1"
    local message="$2"
    local context="${3:-}"
    local timestamp=$(date +"%Y-%m-%d %H:%M:%S")

    # Format: [TIMESTAMP] [LEVEL] [CONTEXT] message
    local formatted_msg="[$timestamp] [$level]"
    if [[ -n "$context" ]]; then
        formatted_msg="$formatted_msg [$context]"
    fi
    formatted_msg="$formatted_msg $message"

    echo "$formatted_msg"
}

log_error_with_context() {
    # Log error with context information (function name and line number).
    # Args:
    #   $1: Error message
    #   $2: Optional context override
    local message="$1"
    local context_override="${2:-}"

    if [[ -n "$context_override" ]]; then
        local context="$context_override"
    else
        local function="${FUNCNAME[1]:-unknown}"
        local line="${BASH_LINENO[0]:-?}"
        local context="$function:$line"
    fi

    log_error "$message (in $context)"
}

log_troubleshooting() {
    # Log troubleshooting information for common errors.
    # Args:
    #   $1: Error type/category
    #   $2: Primary error message
    #   $3+: Troubleshooting steps (variable arguments)
    local error_type="$1"
    local primary_message="$2"
    shift 2

    log_error "$primary_message"

    if [[ $# -gt 0 ]]; then
        log_info "Troubleshooting steps:"
        local step_num=1
        for step in "$@"; do
            log_info "  $step_num. $step"
            ((step_num++))
        done
    fi
}

log_pipeline_error() {
    # Log pipeline stage errors with structured troubleshooting.
    # Args:
    #   $1: Stage name
    #   $2: Error message
    #   $3: Exit code
    #   $4+: Troubleshooting steps
    local stage_name="$1"
    local error_message="$2"
    local exit_code="$3"
    shift 3

    log_error "Pipeline failed at Stage: $stage_name (exit code: $exit_code)"
    log_info "Error: $error_message"

    if [[ $# -gt 0 ]]; then
        log_info "Troubleshooting:"
        local step_num=1
        for step in "$@"; do
            log_info "  $step_num. $step"
            ((step_num++))
        done
    fi
}

log_resource_usage() {
    # Log resource usage information for monitoring.
    # Args:
    #   $1: Stage name
    #   $2: Duration in seconds
    #   $3: Optional additional metrics
    local stage_name="$1"
    local duration="$2"
    local additional="${3:-}"

    local formatted_duration=$(format_duration "$duration")
    local message="Stage '$stage_name' completed in $formatted_duration"

    if [[ -n "$additional" ]]; then
        message="$message ($additional)"
    fi

    log_with_context "INFO" "$message" "resource-monitor"
}

log_stage_progress() {
    # Enhanced log_stage with resource monitoring.
    # Args:
    #   $1: Stage number (1-indexed)
    #   $2: Stage name
    #   $3: Total number of stages
    #   $4: Pipeline start time (optional, for ETA calculation)
    #   $5: Current stage start time (optional, for resource tracking)
    local stage_num="$1"
    local stage_name="$2"
    local total_stages="$3"
    local pipeline_start="${4:-}"
    local stage_start="${5:-}"

    # Call original log_stage function
    log_stage "$stage_num" "$stage_name" "$total_stages" "$pipeline_start"

    # Add resource tracking if stage start time provided
    if [[ -n "$stage_start" ]]; then
        local current_time=$(date +%s)
        local stage_elapsed=$((current_time - stage_start))
        local formatted_elapsed=$(format_duration "$stage_elapsed")
        echo -e "${CYAN}  Stage elapsed: ${formatted_elapsed}${NC}"
    fi
}

# ============================================================================
# Enhanced Project Context Logging Functions
# ============================================================================

log_project_context() {
    # Display current project context with paths
    # Args:
    #   $1: Project name
    #   $2: Stage or operation name (optional)
    local project_name="$1"
    local operation="${2:-}"

    if [[ -n "$operation" ]]; then
        log_info "Project: $project_name | Operation: $operation"
    else
        log_info "Project: $project_name"
    fi
    log_info "  Manuscript: $REPO_ROOT/projects/$project_name/manuscript/"
    log_info "  Output: $REPO_ROOT/projects/$project_name/output/"
}

log_stage_with_project() {
    # Enhanced log_stage that includes project context
    # Args:
    #   $1: Stage number (1-indexed)
    #   $2: Stage name
    #   $3: Total number of stages
    #   $4: Project name
    #   $5: Pipeline start time (optional)
    local stage_num="$1"
    local stage_name="$2"
    local total_stages="$3"
    local project_name="$4"
    local pipeline_start="${5:-}"

    echo
    local percentage=$((stage_num * 100 / total_stages))
    echo -e "${YELLOW}[${stage_num}/${total_stages}] ${stage_name} (${percentage}% complete)${NC}"
    echo -e "${CYAN}  Project: ${project_name}${NC}"

    # ETA calculation (existing logic)
    if [[ -n "$pipeline_start" ]]; then
        local current_time=$(date +%s)
        local elapsed=$((current_time - pipeline_start))
        if [[ $elapsed -gt 0 ]] && [[ $stage_num -gt 0 ]]; then
            local avg_time_per_stage=$((elapsed / stage_num))
            local remaining_stages=$((total_stages - stage_num))
            local eta=$((avg_time_per_stage * remaining_stages))
            echo -e "${CYAN}  Elapsed: $(format_duration "$elapsed") | ETA: $(format_duration "$eta")${NC}"
        fi
    fi

    echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

log_output_path() {
    # Log where outputs are being written
    # Args:
    #   $1: Description (e.g., "PDF", "Figures")
    #   $2: Path to output directory or file
    local description="$1"
    local output_path="$2"
    log_info "$description → $output_path"
}

# ============================================================================
# Utility Functions
# ============================================================================

get_elapsed_time() {
    local start_time="$1"
    local end_time="$2"
    echo $((end_time - start_time))
}

format_duration() {
    local seconds="$1"
    if (( seconds < 60 )); then
        echo "${seconds}s"
    else
        local minutes=$((seconds / 60))
        local secs=$((seconds % 60))
        echo "${minutes}m ${secs}s"
    fi
}

press_enter_to_continue() {
    echo
    echo -e "${CYAN}Press Enter to return to menu...${NC}"
    read -r
}

format_file_size() {
    # Convert bytes to human-readable format
    local bytes="$1"
    if (( bytes < 1024 )); then
        echo "${bytes}B"
    elif (( bytes < 1048576 )); then
        echo "$((bytes / 1024))KB"
    elif (( bytes < 1073741824 )); then
        echo "$((bytes / 1048576))MB"
    else
        echo "$((bytes / 1073741824))GB"
    fi
}

# Parsed shorthand choices holder (for sequences like "0123" or "345")
SHORTHAND_CHOICES=()

# Parse a user-supplied option string into a sequence of menu choices.
# Supports:
# - Concatenated digits (e.g., "01234" or "345") → each digit is a choice
# - Comma/space separated numbers (e.g., "3,4,5" or "3 4 5")
# Returns 0 on success and populates SHORTHAND_CHOICES; 1 on parse failure.
parse_choice_sequence() {
    local input="${1//[[:space:]]/}"
    SHORTHAND_CHOICES=()

    if [[ -z "$input" ]]; then
        return 1
    fi

    # Pure digits with length > 1 → treat as shorthand digits
    if [[ "$input" =~ ^[0-9]+$ && ${#input} -gt 1 ]]; then
        for ((i = 0; i < ${#input}; i++)); do
            SHORTHAND_CHOICES+=("${input:i:1}")
        done
        return 0
    fi

    # Otherwise split on commas.
    # Use a local IFS so we never leak a comma IFS to callers.
    local IFS=','
    read -ra parts <<< "$input"
    for part in "${parts[@]}"; do
        [[ -z "$part" ]] && continue
        if [[ "$part" =~ ^[0-9]+$ ]]; then
            SHORTHAND_CHOICES+=("$part")
        else
            return 1
        fi
    done

    [[ ${#SHORTHAND_CHOICES[@]} -gt 0 ]]
}

# ============================================================================
# UV Package Manager Support
# ============================================================================

# Check if uv is available and working
check_uv() {
    # Returns 0 if uv is available, 1 otherwise
    if command -v uv >/dev/null 2>&1; then
        # Test that uv is actually functional
        if uv --version >/dev/null 2>&1; then
            return 0
        fi
    fi
    return 1
}

# Ensure uv is installed — auto-installs via a versioned official installer if
# missing. Safe to call on headless servers; idempotent if uv already present.
ensure_uv() {
    local default_version="0.13.12"
    local uv_install_version="${UV_INSTALL_VERSION:-$default_version}"
    if check_uv; then
        log_info "$(uv --version 2>/dev/null) detected"
        return 0
    fi

    if [[ ! "$uv_install_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        log_error "UV_INSTALL_VERSION must be an explicit release version."
        return 1
    fi
    log_warning "uv not found — attempting automatic installation..."
    log_info "See: https://docs.astral.sh/uv/getting-started/installation/"

    local uv_install_sha256="${UV_INSTALL_SHA256:-}"
    if [[ "$uv_install_version" == "$default_version" && -z "$uv_install_sha256" ]]; then
        uv_install_sha256="7652f135d4710dcc40f4b243598d94a72b4f13bad3115ce560d66240fb6681a5"
    elif [[ -z "$uv_install_sha256" ]]; then
        log_error "Cannot verify uv ${uv_install_version}: set UV_INSTALL_SHA256 to the official installer digest."
        return 1
    fi
    local installer_url="https://github.com/astral-sh/uv/releases/download/${uv_install_version}/uv-installer.sh"
    local installer_file
    installer_file="$(mktemp "${TMPDIR:-/tmp}/uv-install.XXXXXX")" || return 1
    local install_failed=0
    if command -v curl >/dev/null 2>&1; then
        curl --proto '=https' --tlsv1.2 -fsSL "$installer_url" -o "$installer_file" || install_failed=1
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$installer_file" "$installer_url" || install_failed=1
    else
        log_error "Cannot install uv: neither curl nor wget is available."
        log_info "Install curl (e.g. apt-get install -y curl) then re-run."
        rm -f "$installer_file"
        return 1
    fi

    if [[ $install_failed -ne 0 ]]; then
        log_error "uv installer script returned an error."
        rm -f "$installer_file"
        return 1
    fi

    local actual_sha256
    if command -v shasum >/dev/null 2>&1; then
        actual_sha256="$(shasum -a 256 "$installer_file" | awk '{print $1}')"
    elif command -v sha256sum >/dev/null 2>&1; then
        actual_sha256="$(sha256sum "$installer_file" | awk '{print $1}')"
    else
        log_error "Cannot verify uv installer: shasum/sha256sum is unavailable."
        rm -f "$installer_file"
        return 1
    fi
    if [[ "$actual_sha256" != "$uv_install_sha256" ]]; then
        log_error "uv installer checksum mismatch for ${uv_install_version}."
        rm -f "$installer_file"
        return 1
    fi
    sh "$installer_file" || install_failed=1
    rm -f "$installer_file"
    if [[ $install_failed -ne 0 ]]; then
        log_error "uv installer script returned an error."
        return 1
    fi

    # Source the installer's PATH additions for the current session
    local env_file="$HOME/.local/bin/env"
    if [[ -f "$env_file" ]]; then
        # shellcheck source=/dev/null
        source "$env_file"
    fi
    # Also prepend the default install dir in case env file is absent
    export PATH="$HOME/.local/bin:$PATH"

    if check_uv; then
        local installed_uv
        installed_uv="$(uv --version)" || return 1
        if [[ "$installed_uv" == "uv $uv_install_version" || "$installed_uv" == "uv $uv_install_version "* ]]; then
            log_success "uv installed: $installed_uv"
            return 0
        fi
        log_error "uv installer did not provide the requested version: $installed_uv."
        return 1
    else
        log_error "uv installation succeeded but uv is still not on PATH."
        log_info "Add '$HOME/.local/bin' to your PATH and re-run."
        return 1
    fi
}

# Prepare repo venv for secure_run.sh: uv on PATH, sync default groups + steganography.
# Steganography QR/barcodes live in [dependency-groups] steganography (not in default-groups).
ensure_secure_run_environment() {
    ensure_uv || {
        log_error "uv is required for secure_run.sh but could not be installed."
        return 1
    }
    log_info "Syncing repository dependencies (default groups + steganography)..."
    (
        cd "$REPO_ROOT"
        uv sync --group steganography
    ) || {
        log_error "uv sync --group steganography failed — check pyproject.toml and uv.lock."
        return 1
    }
    log_success "Environment ready (steganography: qrcode, python-barcode)"
}

# ============================================================================
# Project Discovery (operational scripts / integration tests — not run.sh)
# ============================================================================

# discover_active_projects [--qualified]
# Populates the caller-provided array name with the list of active projects.
# Usage:
#   local -a PROJECTS=()
#   discover_active_projects PROJECTS              # bare names (.name)
#   discover_active_projects PROJECTS --qualified  # qualified_name (e.g. program/proj)
# Returns 0 on success, non-zero on Python discovery failure.
discover_active_projects() {
    local _outvar="$1"
    local _mode="${2:-bare}"
    local _attr="name"
    if [[ "$_mode" == "--qualified" ]]; then
        _attr="qualified_name"
    fi

    local _py
    _py="$(get_python_cmd)"

    # Use a per-process temp file so concurrent callers do not collide.
    local _tmp
    _tmp="$(mktemp -t bash_utils_projects.XXXXXX)" || return 1

    if ! "$_py" -c "
import sys
sys.path.insert(0, '$REPO_ROOT')
from infrastructure.project.discovery import discover_projects
from pathlib import Path

try:
    for p in discover_projects(Path('$REPO_ROOT')):
        print(getattr(p, '$_attr'))
except Exception as e:
    print(f'ERROR: {e}', file=sys.stderr)
    sys.exit(1)
" > "$_tmp" 2>/dev/null; then
        rm -f "$_tmp"
        return 1
    fi

    # Reset the named array, then populate from file.
    eval "$_outvar=()"
    while IFS= read -r line; do
        [[ -z "$line" ]] && continue
        [[ "$line" == ERROR* ]] && continue
        eval "$_outvar+=(\"\$line\")"
    done < "$_tmp"

    rm -f "$_tmp"
    return 0
}

# is_safe_project_slug "<name>"
# Returns 0 if the string looks like a safe simple project slug:
#   - non-empty
#   - no path separators ("/")
#   - no path traversal (".." anywhere)
#   - no leading "-" (avoids being mistaken for a flag)
#   - only [A-Za-z0-9._-]
# Returns 1 otherwise.
# Use this for user-supplied --project arguments that should NEVER include a
# program/name namespace (i.e. cannot include any "/").
is_safe_project_slug() {
    local s="${1:-}"
    [[ -z "$s" ]] && return 1
    [[ "$s" == *"/"* ]] && return 1
    [[ "$s" == *".."* ]] && return 1
    [[ "${s:0:1}" == "-" ]] && return 1
    [[ "$s" =~ ^[A-Za-z0-9._-]+$ ]] || return 1
    return 0
}

# is_safe_qualified_project_name "<qualified_name>"
# Like is_safe_project_slug but also accepts a single "program/name" namespace
# (matches ProjectInfo.qualified_name). Still rejects:
#   - empty strings
#   - leading "/" (absolute paths)
#   - ".." anywhere
#   - leading "-"
#   - more than one "/" segment
#   - characters outside [A-Za-z0-9._-/]
is_safe_qualified_project_name() {
    local s="${1:-}"
    [[ -z "$s" ]] && return 1
    [[ "${s:0:1}" == "/" ]] && return 1
    [[ "${s:0:1}" == "-" ]] && return 1
    [[ "$s" == *".."* ]] && return 1
    [[ "$s" =~ ^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?$ ]] || return 1
    return 0
}

# Get Python command with environment awareness
get_python_cmd() {
    # Returns the command to use for Python execution.
    # Always uses the root .venv because pipeline scripts depend on
    # infrastructure packages (PyYAML, etc.) that only exist at the root level.
    # Project-level .venvs contain only project-specific deps and are insufficient
    # for running infrastructure/ code.
    if [[ -f "$REPO_ROOT/.venv/bin/python3" ]]; then
        echo "$REPO_ROOT/.venv/bin/python3"
    else
        echo "python3"
    fi
}

# Get pytest command
get_pytest_cmd() {
    # Returns the command to use for pytest execution.
    local python_cmd=$(get_python_cmd)
    echo "$python_cmd -m pytest"
}

# Log uv availability status.
# In pipeline / non-interactive mode (PIPELINE_MODE=1), automatically installs uv.
# In both modes, syncs project-local venv when CURRENT_PROJECT is set and venv is absent.
log_uv_status() {
    if [[ "${PIPELINE_MODE:-0}" == "1" ]]; then
        # Headless / pipeline mode: ensure uv is available, installing if needed
        ensure_uv || {
            log_error "uv is required for pipeline mode but could not be installed."
            exit 1
        }
        # After ensure_uv succeeds, sync dependencies if .venv is absent
        if [[ ! -f "$REPO_ROOT/.venv/bin/python3" ]]; then
            log_info "Syncing repo-level dependencies via uv (first run)..."
            (
                cd "$REPO_ROOT"
                uv sync
            ) || {
                log_error "uv sync failed — check pyproject.toml and uv.lock."
                exit 1
            }
            log_success "uv sync complete"
        else
            log_info "Repo .venv already present — skipping uv sync"
        fi
        # Also sync project-local venv if CURRENT_PROJECT is set and its venv is missing
        if [[ -n "${CURRENT_PROJECT:-}" ]] && \
           [[ ! -f "$REPO_ROOT/projects/$CURRENT_PROJECT/.venv/bin/python3" ]]; then
            log_info "Syncing project '${CURRENT_PROJECT}' venv via uv..."
            (cd "$REPO_ROOT/projects/$CURRENT_PROJECT" && uv sync --all-extras) || {
                log_warning "uv sync failed for project '$CURRENT_PROJECT' — dependencies may be missing"
            }
        fi
    elif check_uv; then
        log_info "uv package manager detected - venv managed by uv"
        # Even in interactive mode: auto-sync project venv if CURRENT_PROJECT is set and venv is absent
        if [[ -n "${CURRENT_PROJECT:-}" ]] && \
           [[ ! -f "$REPO_ROOT/projects/$CURRENT_PROJECT/.venv/bin/python3" ]]; then
            log_info "Project venv missing — running uv sync for '${CURRENT_PROJECT}'..."
            (cd "$REPO_ROOT/projects/$CURRENT_PROJECT" && uv sync --all-extras) || {
                log_warning "uv sync failed for project '$CURRENT_PROJECT' — dependencies may be missing"
            }
        fi
    else
        log_warning "uv package manager not found - using system python3"
        log_info "For better dependency management, install uv: https://github.com/astral-sh/uv"
        log_info "Or run in pipeline mode (./run.sh --pipeline) for automatic uv installation."
    fi
}
