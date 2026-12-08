#!/bin/bash
# Share the MedBridge running on this Mac at a public https link (free Cloudflare quick tunnel, no account).
# The link works only while this Mac is awake and this script is running. It changes every time you start it.
#
#   ./deploy/public_demo.sh          start (prints the public link)
#   ./deploy/public_demo.sh stop     stop the public server and the tunnel
#
# Anyone with the link can use the app (and your Groq key through it), so stop it after the demo.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT=8002
CACHE="$HOME/.cache/medbridge"
CF="$CACHE/cloudflared"
LOG="$CACHE/tunnel.log"
mkdir -p "$CACHE"

if [ "${1:-}" = "stop" ]; then
  pkill -f "cloudflared tunnel --no-autoupdate --url http://localhost:$PORT" && echo "Tunnel stopped." || echo "No tunnel running."
  lsof -ti tcp:$PORT -sTCP:LISTEN | xargs kill 2>/dev/null && echo "Public server stopped." || echo "No public server running."
  exit 0
fi

# 1. The screens, built to call the API on the same address (a phone cannot reach this Mac's localhost).
if [ ! -f "$ROOT/frontend/dist-public/index.html" ] || [ -n "$(find "$ROOT/frontend/src" -newer "$ROOT/frontend/dist-public/index.html" -print -quit)" ]; then
  echo "Building the app screens..."
  (cd "$ROOT/frontend" && VITE_API_URL="" npm run build -- --outDir "$ROOT/frontend/dist-public" >/dev/null)
fi

# 2. One server for screens and API.
if ! lsof -ti tcp:$PORT -sTCP:LISTEN >/dev/null; then
  echo "Starting the app on port $PORT..."
  (cd "$ROOT/backend" && MEDBRIDGE_STATIC="$ROOT/frontend/dist-public" nohup venv/bin/python -m uvicorn main:app --port $PORT \
    > "$CACHE/public_server.log" 2>&1 < /dev/null &)
  for _ in $(seq 1 60); do curl -s -o /dev/null "http://localhost:$PORT/api/auth/config" && break; sleep 2; done
fi

# 3. Cloudflare's tunnel tool (official release, checked to be signed by Cloudflare).
if [ ! -x "$CF" ]; then
  echo "Downloading cloudflared..."
  TMP="$(mktemp -d)"
  curl -fsSL -o "$TMP/cf.tgz" "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-$(uname -m | sed 's/x86_64/amd64/').tgz"
  tar -xzf "$TMP/cf.tgz" -C "$TMP"
  codesign -dv --verbose=2 "$TMP/cloudflared" 2>&1 | grep -q "Developer ID Application: Cloudflare Inc." \
    || { echo "cloudflared is not signed by Cloudflare; stopping."; exit 1; }
  mv "$TMP/cloudflared" "$CF"
fi

# 4. The tunnel.
pkill -f "cloudflared tunnel --no-autoupdate --url http://localhost:$PORT" 2>/dev/null || true
nohup "$CF" tunnel --no-autoupdate --url "http://localhost:$PORT" > "$LOG" 2>&1 < /dev/null &
URL=""
for _ in $(seq 1 40); do
  URL="$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$LOG" 2>/dev/null | head -1 || true)"  # empty until the tunnel is up
  [ -n "$URL" ] && break
  sleep 1
done
[ -n "${URL:-}" ] || { echo "No link yet; see $LOG"; exit 1; }
echo
echo "MedBridge is public at:  $URL"
echo "Demo sign-in: bob / 1357 (staff), alice / 2468 (reviewer)."
echo "Keep this Mac awake. Stop with: ./deploy/public_demo.sh stop"
