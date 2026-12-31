#!/usr/bin/env bash
# Setup hook for memory-palace plugin - initialization and maintenance
# Triggered via: claude --init, claude --init-only, or claude --maintenance
#
# This hook handles tasks that should NOT run on every session:
# - Project palace creation
# - Reporting captures that have waited too long for review (maintenance)
#
# Claude Code 2.1.10+ required for Setup hook support.

set -euo pipefail

# Absolute directory of this script. A bare filename (no slash)
# resolves against the working directory.
script_dir() {
  local src="${BASH_SOURCE[0]:-${0}}"
  case "${src}" in
    */*) src="${src%/*}" ;;
    *) src="." ;;
  esac
  (cd "${src:-/}" && pwd)
}

# Count captures under the staging directory that are older than 30 days.
# find exits 1 on a subdirectory it cannot enter. The readable entries
# are still counted.
count_stale_captures() {
  if [ -d "${1}" ]; then
    { find "${1}" -type f -name '*.md' -mtime +30 2>/dev/null || true; } | wc -l | tr -d ' '
  else
    printf '0'
  fi
}

main() {
  case "${1:-}" in
    -x) set -x ;;
  esac

  # Determine plugin root directory
  SCRIPT_DIR="$(script_dir)"
  PLUGIN_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

  # Source vendored JSON utilities (D-01).
  PLUGIN_ROOT_FOR_UTILS="${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT}}"
  # shellcheck source=plugins/memory-palace/hooks/shared/json_utils.sh
  source "${PLUGIN_ROOT_FOR_UTILS}/hooks/shared/json_utils.sh"

  # Read hook input to determine trigger type
  HOOK_INPUT=""
  TRIGGER_TYPE="init"
  # read fails on a line with no final newline but still stores it.
  if read -t 1 -r HOOK_INPUT 2>/dev/null || [[ -n "${HOOK_INPUT}" ]]; then
    TRIGGER_TYPE="$(get_json_field "${HOOK_INPUT}" trigger)"
    TRIGGER_TYPE="${TRIGGER_TYPE:-init}"
  fi

  # Project directory from environment or current working directory
  PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"

  # Setup context message
  setup_context=""

  # =============================================================================
  # INIT TASKS (--init, --init-only)
  # =============================================================================
  case "${TRIGGER_TYPE}" in
    init)
      init_tasks=()

      # Create project palace structure if in a git repo
      # -e, not -d: in a linked worktree .git is a file.
      if [ -e "${PROJECT_DIR}/.git" ]; then
        PALACE_DIR="${PROJECT_DIR}/.claude/palace"
        if [ ! -d "${PALACE_DIR}" ]; then
          mkdir -p "${PALACE_DIR}"/{entrance,library,workshop,review-chamber/{decisions,patterns,standards,lessons},garden}
          init_tasks+=("Created project palace: ${PALACE_DIR}")
        else
          init_tasks+=("Project palace: exists")
        fi
      else
        init_tasks+=("Not a git repository: nothing to create")
      fi

      # Build context message
      setup_context="[memory-palace:init] Initialization complete
Tasks:
$(printf '  - %s\n' "${init_tasks[@]+"${init_tasks[@]}"}")"
      ;;
  esac

  # =============================================================================
  # MAINTENANCE TASKS (--maintenance)
  # =============================================================================
  case "${TRIGGER_TYPE}" in
    maintenance)
      maint_tasks=()

      # Staged captures wait for a person, so they are reported, never moved.
      # memory_palace.paths is stdlib only and is what the capture hook uses.
      if STAGING_DIR="$(python3 -c 'import sys
sys.path.insert(0, sys.argv[1] + "/src")
from pathlib import Path
from memory_palace.paths import user_data_dir
print(user_data_dir(Path(sys.argv[1])) / "staging")' "${PLUGIN_ROOT}")"; then
        stale_count="$(count_stale_captures "${STAGING_DIR}")"
        maint_tasks+=("${stale_count} staged captures older than 30 days in ${STAGING_DIR}")
      else
        maint_tasks+=("Staged captures not checked: could not resolve the data directory")
      fi

      # Build context message
      setup_context="[memory-palace:maintenance] Maintenance complete
Tasks:
$(printf '  - %s\n' "${maint_tasks[@]+"${maint_tasks[@]}"}")"
      ;;
  esac

  # =============================================================================
  # OUTPUT
  # =============================================================================

  context_escaped=$(escape_for_json "${setup_context}")

  cat <<EOF
{
  "hookSpecificOutput": {
    "hookEventName": "Setup",
    "additionalContext": "${context_escaped}"
  }
}
EOF

  exit 0
}

main "$@"
