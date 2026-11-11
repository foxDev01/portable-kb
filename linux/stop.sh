#!/usr/bin/env bash
# Stop everything AI-SSD started on Linux: Ollama, Open WebUI, KoboldCpp.
# Safe to run anytime. Also: refreshes nothing, purely kills processes.
set -u

stop_port() {
  local port="$1"
  local pids
  pids="$(ss -ltnp 2>/dev/null | awk -v p=":$port" '$4 ~ p {print $0}' \
    | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u)"
  if [ -n "$pids" ]; then
    for pid in $pids; do
      kill "$pid" 2>/dev/null || true
      sleep 0.5
      kill -9 "$pid" 2>/dev/null || true
    done
    echo "stopped port $port (pid: $pids)"
  else
    echo "port $port already free"
  fi
}

echo "Stopping AI-SSD services..."
stop_port 8081   # Open WebUI
stop_port 11434  # Ollama
stop_port 5001   # KoboldCpp

# leftovers by name (only our own binaries)
pkill -f 'ollama serve' 2>/dev/null || true
pkill -f 'open-webui'   2>/dev/null || true
pkill -f 'koboldcpp'    2>/dev/null || true

echo "It is now safe to unplug / unmount the drive."
echo "To work again: linux/start.sh"
