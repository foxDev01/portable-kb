#!/usr/bin/env bash
# Update portable/native Ollama for Linux into apps/ollama-linux.
# Models in models/llm are NOT touched (OLLAMA_MODELS points there).
# Usage: linux/update-ollama.sh [--no-stop] [--keep-backup] [--force]
set -euo pipefail
cd "$(dirname "$0")/.."
. "linux/_env.sh"

NO_STOP=0
KEEP_BACKUP=0
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --no-stop) NO_STOP=1 ;;
    --keep-backup) KEEP_BACKUP=1 ;;
    --force) FORCE=1 ;;
    -h|--help)
      echo "Usage: linux/update-ollama.sh [--no-stop] [--keep-backup] [--force]"
      exit 0 ;;
  esac
done

need_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }; }
need_cmd curl
need_cmd tar
if command -v python3 >/dev/null 2>&1; then JSON_TOOL=python3
elif command -v python >/dev/null 2>&1; then JSON_TOOL=python
else echo "python3 or python is required to parse GitHub release metadata" >&2; exit 1; fi

TARGET_DIR="$AI_ROOT/apps/ollama-linux"
BIN="$TARGET_DIR/bin/ollama"
# also accept flat layout
if [ ! -x "$BIN" ] && [ -x "$TARGET_DIR/ollama" ]; then BIN="$TARGET_DIR/ollama"; fi

if [ "$NO_STOP" -eq 0 ]; then
  echo "Stopping services..."
  bash "$AI_ROOT/linux/stop.sh" >/dev/null 2>&1 || true
fi

if [ -x "$BIN" ]; then
  echo "Current: $($BIN --version 2>&1 | head -n1 || echo 'unknown')"
fi

echo "Fetching latest Ollama release info..."
API_JSON="$(curl -fsSL -H 'User-Agent: ai-ssd-updater' https://api.github.com/repos/ollama/ollama/releases/latest)"

read -r TAG URL NAME SIZE <<EOF
$($JSON_TOOL - "$API_JSON" <<'PY'
import json,sys
d=json.loads(sys.argv[1])
tag=d.get('tag_name','')
assets=d.get('assets',[])
pick=None
for name in ('ollama-linux-amd64.tgz','ollama-linux-amd64.tar.zst'):
    for a in assets:
        if a.get('name')==name:
            pick=a; break
    if pick: break
if not pick:
    for a in assets:
        n=a.get('name','')
        if n.startswith('ollama-linux-amd64') and (n.endswith('.tgz') or n.endswith('.tar.gz') or n.endswith('.tar.zst')):
            pick=a; break
if not pick:
    print('\n\n\n'); sys.exit(2)
print(tag, pick.get('browser_download_url',''), pick.get('name',''), pick.get('size',0))
PY
)
EOF

if [ -z "${URL:-}" ] || [ "$URL" = "" ]; then
  echo "Failed to find a suitable linux amd64 asset in latest release." >&2
  exit 1
fi

echo "Latest: $TAG ($NAME, $SIZE bytes)"

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/ollama-update.XXXXXX")"
ARCHIVE="$TMP_DIR/$NAME"
cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT

echo "Downloading $URL ..."
curl -fL --retry 3 --retry-delay 2 -o "$ARCHIVE" "$URL"

BACKUP=""
if [ -d "$TARGET_DIR" ]; then
  STAMP="$(date +%Y%m%d-%H%M%S)"
  BACKUP="$AI_ROOT/apps/ollama-linux_backup_${STAMP}"
  echo "Backing up $TARGET_DIR -> $BACKUP"
  mv "$TARGET_DIR" "$BACKUP"
fi

mkdir -p "$TARGET_DIR"
echo "Extracting..."
case "$NAME" in
  *.tar.zst)
    need_cmd zstd
    tar --zstd -xf "$ARCHIVE" -C "$TARGET_DIR"
    ;;
  *.tgz|*.tar.gz)
    tar -xzf "$ARCHIVE" -C "$TARGET_DIR"
    ;;
  *)
    tar -xf "$ARCHIVE" -C "$TARGET_DIR"
    ;;
esac

# normalize: sometimes files extract under ./bin or directly
NEW_BIN="$TARGET_DIR/bin/ollama"
if [ ! -x "$NEW_BIN" ] && [ -x "$TARGET_DIR/ollama" ]; then
  NEW_BIN="$TARGET_DIR/ollama"
fi
if [ ! -x "$NEW_BIN" ]; then
  # try to find it
  NEW_BIN="$(find "$TARGET_DIR" -type f -name ollama -perm -111 2>/dev/null | head -n1 || true)"
fi
if [ -z "$NEW_BIN" ] || [ ! -x "$NEW_BIN" ]; then
  echo "ERROR: ollama binary not found after extract" >&2
  if [ -n "$BACKUP" ] && [ -d "$BACKUP" ]; then
    echo "Restoring backup..."
    rm -rf "$TARGET_DIR"
    mv "$BACKUP" "$TARGET_DIR"
  fi
  exit 1
fi

chmod +x "$NEW_BIN" || true
echo "Installed: $($NEW_BIN --version 2>&1 | head -n1 || echo 'ok')"
echo "Models dir (unchanged): $OLLAMA_MODELS"

if [ -n "$BACKUP" ] && [ -d "$BACKUP" ] && [ "$KEEP_BACKUP" -eq 0 ]; then
  echo "Removing backup: $BACKUP"
  rm -rf "$BACKUP"
elif [ -n "$BACKUP" ] && [ -d "$BACKUP" ]; then
  echo "Backup kept: $BACKUP"
fi

echo "Done. Start with: linux/start.sh"