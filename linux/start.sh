#!/usr/bin/env bash
# Start AI_SSD on Linux: Ollama + Open WebUI.
# Safe to run repeatedly: already running components are skipped.
set -euo pipefail
cd "$(dirname "$0")/.."
. "linux/_env.sh"

check_port() {
  (exec 3<>/dev/tcp/127.0.0.1/"$1") 2>/dev/null && exec 3>&- && return 0 || return 1
}

# --- Ollama ---------------------------------------------------------------
OLLAMA_PATH=""
if command -v ollama >/dev/null 2>&1; then
  OLLAMA_PATH="$(command -v ollama)"
elif [ -x "$AI_ROOT/apps/ollama-linux/bin/ollama" ]; then
  OLLAMA_PATH="$AI_ROOT/apps/ollama-linux/bin/ollama"
elif [ -x "$AI_ROOT/apps/ollama-linux/ollama" ]; then
  OLLAMA_PATH="$AI_ROOT/apps/ollama-linux/ollama"
fi

if [ -z "$OLLAMA_PATH" ]; then
  echo "!! Ollama not found. Install system ollama or run: linux/update-ollama.sh"
  echo "   (models will still use: $OLLAMA_MODELS)"
  exit 1
fi

if check_port 11434; then
  echo "[1/3] Ollama already running - skip."
else
  echo "[1/3] Starting Ollama ($OLLAMA_PATH)..."
  nohup "$OLLAMA_PATH" serve > "$AI_ROOT/index/ollama-linux.log" 2>&1 &
  for _ in $(seq 1 60); do
    check_port 11434 && break
    sleep 2
  done
fi
if ! check_port 11434; then
  echo "!! Ollama did not start. See $AI_ROOT/index/ollama-linux.log"
  exit 1
fi

# --- Open WebUI -----------------------------------------------------------
WEBUI="$AI_ROOT/venv/bin/open-webui"
if [ ! -x "$WEBUI" ]; then
  echo "!! Open WebUI not installed. Run once:"
  echo "   python3 -m venv '$AI_ROOT/venv'"
  echo "   '$AI_ROOT/venv/bin/pip' install open-webui pypdf"
  exit 1
fi
if check_port 8081; then
  echo "[2/3] Open WebUI already running - skip."
else
  echo "[2/3] Starting Open WebUI..."
  nohup "$WEBUI" serve --host 127.0.0.1 --port 8081 > "$AI_ROOT/index/webui-linux.log" 2>&1 &
  for _ in $(seq 1 120); do
    check_port 8081 && break
    sleep 2
  done
fi
if ! check_port 8081; then
  echo "!! Open WebUI did not start. See $AI_ROOT/index/webui-linux.log"
  exit 1
fi

# --- Browser --------------------------------------------------------------
echo "[3/3] Opening browser..."
URL="http://127.0.0.1:8081/"
if command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then open "$URL" >/dev/null 2>&1 || true
fi

echo
echo "Chat:        $URL"
echo "Ollama:      $OLLAMA_HOST (models: $OLLAMA_MODELS)"
echo "Stop:        linux/stop.sh"
echo "Logs:        index/ollama-linux.log, index/webui-linux.log"