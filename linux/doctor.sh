#!/usr/bin/env bash
# Basic environment checks for AI_SSD on Linux.
set -u
cd "$(dirname "$0")/.."
. "linux/_env.sh"

ok=0; warn=0
pass(){ echo "[OK]   $*"; ok=$((ok+1)); }
fail(){ echo "[MISS] $*"; warn=$((warn+1)); }

echo "AI_SSD Linux doctor"
echo "Root: $AI_ROOT"
echo

if [ -n "$PY" ]; then pass "Python: $PY ($($PY --version 2>&1 | head -n1))"; else fail "Python not found (install python3)"; fi
[ -f "$AI_ROOT/kb.py" ] && pass "kb.py present" || fail "kb.py missing"
[ -f "$AI_ROOT/config.json" ] && pass "config.json present" || fail "config.json missing"
[ -d "$AI_ROOT/data" ] && pass "data/ present" || fail "data/ missing"
[ -f "$AI_ROOT/index/kb.sqlite" ] && pass "index/kb.sqlite present" || echo "[INFO] index/kb.sqlite not built yet (run: \$PY kb.py index)"

OLLAMA_BIN=""
if command -v ollama >/dev/null 2>&1; then OLLAMA_BIN="$(command -v ollama)";
elif [ -x "$AI_ROOT/apps/ollama-linux/bin/ollama" ]; then OLLAMA_BIN="$AI_ROOT/apps/ollama-linux/bin/ollama";
elif [ -x "$AI_ROOT/apps/ollama-linux/ollama" ]; then OLLAMA_BIN="$AI_ROOT/apps/ollama-linux/ollama"; fi
if [ -n "$OLLAMA_BIN" ]; then pass "Ollama: $OLLAMA_BIN ($($OLLAMA_BIN --version 2>&1 | head -n1 || echo '?'))"; else fail "Ollama not found (install system ollama or run linux/update-ollama.sh)"; fi

if [ -x "$AI_ROOT/venv/bin/open-webui" ]; then pass "Open WebUI venv present"; else fail "Open WebUI venv missing (python3 -m venv venv && venv/bin/pip install open-webui pypdf)"; fi

if [ -d "$AI_ROOT/index/webui" ]; then pass "index/webui present"; else echo "[INFO] index/webui not present yet (created on first WebUI run)"; fi

for p in 8081 11434 5001 8188; do
  if (exec 3<>/dev/tcp/127.0.0.1/$p) 2>/dev/null; then exec 3>&-; echo "[INFO] port $p in use"; else echo "[INFO] port $p free"; fi
done

echo
echo "Summary: $ok ok, $warn missing"
[ "$warn" -eq 0 ] && exit 0 || exit 1