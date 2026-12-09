#!/usr/bin/env bash
# Common environment for AI_SSD on Linux. Source this from other scripts:
#   . "$(dirname "$0")/_env.sh"

# Resolve AI_ROOT (directory containing this linux/ folder)
if [ -z "${AI_ROOT:-}" ]; then
  _SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  AI_ROOT="$(cd "$_SCRIPT_DIR/.." && pwd)"
fi
export AI_ROOT

export OLLAMA_MODELS="${OLLAMA_MODELS:-$AI_ROOT/models/llm}"
export OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1:11434}"
export DATA_DIR="${DATA_DIR:-$AI_ROOT/index/webui}"
export HF_HOME="${HF_HOME:-$AI_ROOT/models/hf}"
export HF_HUB_DISABLE_SYMLINKS_WARNING="${HF_HUB_DISABLE_SYMLINKS_WARNING:-1}"
export WEBUI_AUTH="${WEBUI_AUTH:-false}"
export WEBUI_NAME="${WEBUI_NAME:-Local KB}"
export WEBUI_SECRET_KEY="${WEBUI_SECRET_KEY:-local-kb-portable-secret-key-2026}"
export PYTHONUTF8="${PYTHONUTF8:-1}"

# Prefer venv python, then python3
if [ -z "${PY:-}" ]; then
  if [ -x "$AI_ROOT/venv/bin/python" ]; then
    PY="$AI_ROOT/venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PY="$(command -v python3)"
  elif command -v python >/dev/null 2>&1; then
    PY="$(command -v python)"
  else
    PY=""
  fi
fi
export PY

mkdir -p "$AI_ROOT/index" "$AI_ROOT/models/llm" "$AI_ROOT/models/hf" "$AI_ROOT/index/webui" 2>/dev/null || true