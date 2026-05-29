#!/usr/bin/env bash
set -euo pipefail

CLIENTS=4
MATRIX_N=300
HOST=localhost
PORT=8765
STALE_SEC=10.0
SERVER=./server.py
CLIENT=./client.py

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Options:
  -n  NUMBER   Number of client workers  (default: $CLIENTS)
  -m  NUMBER   Matrix dimension NxN      (default: $MATRIX_N)
  -p  NUMBER   Server port               (default: $PORT)
  -s  NUMBER   Stale timeout in seconds  (default: $STALE_SEC)
  -h           Show this help
EOF
  exit 0
}

while getopts "n:m:p:s:h" opt; do
  case $opt in
    n) CLIENTS="$OPTARG" ;;
    m) MATRIX_N="$OPTARG" ;;
    p) PORT="$OPTARG" ;;
    s) STALE_SEC="$OPTARG" ;;
    h) usage ;;
    *) usage ;;
  esac
done

SERVER_PID=""
CLIENT_PIDS=()

cleanup() {
  echo ""
  echo "  Shutting down..."
  for pid in "${CLIENT_PIDS[@]+"${CLIENT_PIDS[@]}"}"; do
    kill "$pid" 2>/dev/null || true
  done
  if [[ -n "$SERVER_PID" ]]; then
    kill "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo ""
echo "  Starting server  (matrix=${MATRIX_N}x${MATRIX_N}, port=${PORT})"
python "$SERVER" \
  --host "$HOST" \
  --port "$PORT" \
  --matrix-n "$MATRIX_N" \
  --stale-sec "$STALE_SEC" &
SERVER_PID=$!

# Wait until the server socket is ready
echo "  Waiting for server..."
for i in $(seq 1 20); do
  if python -c "
import socket, sys
s = socket.socket()
s.settimeout(0.5)
code = s.connect_ex(('$HOST', $PORT))
s.close()
sys.exit(0 if code == 0 else 1)
" 2>/dev/null; then
    break
  fi
  sleep 0.2
  if [[ $i -eq 20 ]]; then
    echo "  Server did not start in time. Exiting."
    exit 1
  fi
done

echo "  Spawning $CLIENTS client(s)..."
echo ""

T_START=$(date +%s%N)   # nanoseconds

for i in $(seq 1 "$CLIENTS"); do
  python "$CLIENT" "ws://$HOST:$PORT" &
  CLIENT_PIDS+=($!)
done

for pid in "${CLIENT_PIDS[@]}"; do
  wait "$pid"
done

T_END=$(date +%s%N)

ELAPSED_MS=$(( (T_END - T_START) / 1000000 ))
echo ""
echo "  clients   : $CLIENTS"
echo "  matrix    : ${MATRIX_N}x${MATRIX_N}"
echo "  wall time : ${ELAPSED_MS}ms  (bash)"
echo ""

# Let the server finish printing its summary
wait "$SERVER_PID" 2>/dev/null || true
SERVER_PID=""