#!/usr/bin/env bash
# Local FTS search (kb.py, SQLite).
# Usage: linux/search.sh "query"  or  linux/search.sh  (interactive)
set -euo pipefail
cd "$(dirname "$0")/.."
. "linux/_env.sh"

if [ -z "$PY" ]; then
  echo "python3/python not found" >&2
  exit 1
fi

# quick incremental index update (no-op if nothing changed)
"$PY" kb.py index >/dev/null 2>&1 || true

if [ $# -gt 0 ]; then
  "$PY" kb.py search "$@"
else
  echo "Enter query (Ctrl+C to exit):"
  while IFS= read -r q; do
    [ -z "$q" ] && continue
    "$PY" kb.py search "$q"
    echo
  done
fi