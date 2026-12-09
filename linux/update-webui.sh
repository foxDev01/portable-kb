#!/usr/bin/env bash
# Update Open WebUI inside the local venv.
# Usage: linux/update-webui.sh [--no-stop]
set -euo pipefail
cd "$(dirname "$0")/.."
. "linux/_env.sh"

NO_STOP=0
for arg in "$@"; do
  case "$arg" in
    --no-stop) NO_STOP=1 ;;
    -h|--help) echo "Usage: linux/update-webui.sh [--no-stop]"; exit 0 ;;
  esac
done

VENV_PIP="$AI_ROOT/venv/bin/pip"
if [ ! -x "$VENV_PIP" ]; then
  echo "venv not found at $AI_ROOT/venv. Create it first:" >&2
  echo "  python3 -m venv '$AI_ROOT/venv' && '$AI_ROOT/venv/bin/pip' install open-webui pypdf" >&2
  exit 1
fi

if [ "$NO_STOP" -eq 0 ]; then
  echo "Stopping services..."
  bash "$AI_ROOT/linux/stop.sh" >/dev/null 2>&1 || true
fi

echo "Backing up index/webui is recommended before major upgrades."
echo "Updating open-webui..."
"$VENV_PIP" install -U open-webui
echo "Done. Start with: linux/start.sh"