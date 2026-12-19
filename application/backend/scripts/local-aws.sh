#!/usr/bin/env bash
# Local stand-in for DynamoDB (moto server, in memory) so carts work without an AWS account.
#
#   scripts/local-aws.sh start|stop|status
#
# Carts are lost when it stops. Endpoint: http://localhost:54330 (DYNAMODB_ENDPOINT_URL in .env).
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${LOCAL_AWS_PORT:-54330}"
PID=.tools/moto.pid

running() { [[ -f "$PID" ]] && kill -0 "$(cat "$PID")" 2>/dev/null; }

case "${1:-start}" in
  start)
    if ! running; then
      .venv/bin/moto_server -H 127.0.0.1 -p "$PORT" >.tools/moto.log 2>&1 &
      echo $! >"$PID"
      for _ in $(seq 50); do curl -s "http://127.0.0.1:$PORT/moto-api/" >/dev/null && break; sleep 0.2; done
    fi
    DYNAMODB_ENDPOINT_URL="http://localhost:$PORT" .venv/bin/python -m app.cli create-cart-table
    echo "DynamoDB stand-in running on localhost:$PORT" ;;
  stop) running && kill "$(cat "$PID")"; rm -f "$PID" ;;
  status) running && echo "running (pid $(cat "$PID"))" || { echo "stopped"; exit 1; } ;;
  *) echo "usage: $0 start|stop|status" >&2; exit 2 ;;
esac
