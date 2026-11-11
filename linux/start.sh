#!/usr/bin/env bash
# One-click start on Linux: Ollama + Open WebUI, then opens the browser.
# Safe to run repeatedly: already running components are skipped.
set -u
cd "$(dirname "$0")/.." || exit 1
AI_ROOT="$(pwd)"

export OLLAMA_MODELS="$AI_ROOT/models/llm"
export OLLAMA_HOST=127.0.0.1:11434
export DATA_DIR="$AI_ROOT/index/webui"
export HF_HOME="$AI_ROOT/models/hf"
export HF_HUB_DISABLE_SYMLINKS_WARNING=1
export WEBUI_AUTH=false
export WEBUI_NAME="Local KB"
export WEBUI_SECRET_KEY='local-kb-portable-secret-key-2026'
export PYTHONUTF8=1

check_port() {
  (exec 3<>/dev/tcp/127.0.0.1/"$1") 2>/dev/null && exec 3>&- && return 0 || return 1
}

# --- Ollama ---------------------------------------------------------------
if ! OLLAMA_PATH="$(command -v ollama)" 2>/dev/null; then
  if [ -x "$AI_ROOT/apps/ollama-linux/ollama" ]; then
    OLLAMA_PATH="$AI_ROOT/apps/ollama-linux/ollama"
  else
    echo "!! Ollama not found. Install: curl -fsSL https://ollama.com/install.sh | sh"
    echo "   or unpack the release tgz into $AI_ROOT/apps/ollama-linux/"
    exit 1
  fi
fi
if check_port 11434; then
  echo "[1/3] Ollama already running - skip."
else
  echo "[1/3] Starting Ollama..."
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
if command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then open "$URL" >/dev/null 2>&1 &
fi

echo
echo "Chat:        $URL"
echo "Stop:        linux/stop.sh"
echo
echo "Log files:   index/ollama-linux.log, index/webui-linux.log"
