#!/usr/bin/env bash
# search.sh — мгновенный поиск по базе (kb.py, SQLite FTS5).
# Usage:  linux/search.sh "запрос"  или  linux/search.sh  (интерактивно)
set -u
cd "$(dirname "$0")/.." || exit 1

PY=""
for c in "$(command -v python3)" "$AI_ROOT/../venv/bin/python3"; do
  [ -x "$c" ] && PY="$c" && break
done
[ -z "$PY" ] && { echo "python3 not found"; exit 1; }

"$PY" kb.py index >/dev/null 2>&1   # быстрая инкрементальная досинхронизация
if [ $# -gt 0 ]; then
  "$PY" kb.py search "$@"
else
  echo "Введите запрос (Ctrl+C для выхода):"
  while IFS= read -r q; do
    [ -z "$q" ] && continue
    "$PY" kb.py search "$q"
    echo
  done
fi
