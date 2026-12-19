#!/usr/bin/env bash
# Local PostgreSQL for development, using the binaries bundled in the pgserver package
# (installed by scripts/setup-dev.sh into .tools/pg). Data lives in .tools/pgdata.
#
#   scripts/local-db.sh start|stop|status|reset
#
# Connection: postgresql+psycopg://postgres@localhost:54329/foodfast
set -euo pipefail
cd "$(dirname "$0")/.."
BIN="$(ls -d .tools/pg/lib/python3*/site-packages/pgserver/pginstall/bin 2>/dev/null | head -1)"
[[ -n "$BIN" ]] || { echo "Postgres binaries not found. Run scripts/setup-dev.sh first." >&2; exit 1; }
DATA="$PWD/.tools/pgdata"
PORT="${LOCAL_DB_PORT:-54329}"

start() {
  if [[ ! -f "$DATA/PG_VERSION" ]]; then
    "$BIN/initdb" -D "$DATA" -U postgres -A trust -E UTF8 >/dev/null
  fi
  if ! "$BIN/pg_ctl" -D "$DATA" status >/dev/null 2>&1; then
    "$BIN/pg_ctl" -D "$DATA" -o "-p $PORT -k $DATA -c listen_addresses=localhost" -l "$DATA/server.log" -w start >/dev/null
  fi
  "$BIN/psql" -h localhost -p "$PORT" -U postgres -tAc "SELECT 1 FROM pg_database WHERE datname='foodfast'" | grep -q 1 \
    || "$BIN/createdb" -h localhost -p "$PORT" -U postgres foodfast
  echo "PostgreSQL running on localhost:$PORT (database foodfast)"
}

case "${1:-start}" in
  start) start ;;
  stop) "$BIN/pg_ctl" -D "$DATA" stop -m fast ;;
  status) "$BIN/pg_ctl" -D "$DATA" status ;;
  reset) "$BIN/pg_ctl" -D "$DATA" stop -m fast 2>/dev/null || true; rm -rf "$DATA"; start ;;
  *) echo "usage: $0 start|stop|status|reset" >&2; exit 2 ;;
esac
