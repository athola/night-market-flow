#!/bin/sh
# Answers "claude plugin list --json" for `make demo-migrate-marketplace`.
# Any other call fails, so the demo cannot change an install.
set -eu

main() {
  if [ "$*" != "plugin list --json" ]; then
    echo "the demo does not run: claude $*" >&2
    exit 1
  fi
  cat <<'JSON'
[
  {"id": "herald@claude-night-market", "enabled": true, "scope": "user"},
  {"id": "leyline@claude-night-market", "enabled": true, "scope": "user"}
]
JSON
}

main "$@"
