#!/usr/bin/env bash
# Runs a private PostgreSQL cluster for FlowPilot development. It is owned by the
# current user, needs no sudo, and is separate from any system PostgreSQL server.
#
# Usage: scripts/dev-db.sh start | stop | status
set -euo pipefail

PORT=5433
ROOT="${FLOWPILOT_PG_HOME:-$HOME/.flowpilot}"
DATA="$ROOT/pgdata"
LOG="$ROOT/postgres.log"
# Local-only password, matching .env.example.
PASSWORD=flowpilot_local_dev

if command -v pg_ctl >/dev/null; then
  BIN="$(dirname "$(command -v pg_ctl)")"
else
  BIN="$(find /usr/lib/postgresql -maxdepth 2 -type d -name bin 2>/dev/null | sort -V | tail -1)"
fi
if [ -z "$BIN" ]; then
  echo "PostgreSQL is not installed (Ubuntu: sudo apt install postgresql)." >&2
  exit 1
fi

sql() { "$BIN/psql" -X -q -v ON_ERROR_STOP=1 -h "$ROOT" -p "$PORT" -d postgres "$@"; }

start() {
  if [ ! -f "$DATA/PG_VERSION" ]; then
    mkdir -p "$ROOT"
    chmod 700 "$ROOT"
    "$BIN/initdb" -D "$DATA" --encoding=UTF8 --locale=C.UTF-8 \
      --auth-local=peer --auth-host=scram-sha-256 >/dev/null
    cat >>"$DATA/postgresql.conf" <<CONF
listen_addresses = '127.0.0.1'
port = $PORT
unix_socket_directories = '$ROOT'
shared_buffers = 64MB
max_connections = 50
CONF
  fi

  if ! "$BIN/pg_ctl" -D "$DATA" status >/dev/null; then
    "$BIN/pg_ctl" -D "$DATA" -l "$LOG" -w start >/dev/null
  fi

  # Each step is checked separately, so an interrupted first run can be repeated.
  if [ -z "$(sql -At -c "SELECT 1 FROM pg_roles WHERE rolname = 'flowpilot'")" ]; then
    sql -c "CREATE ROLE flowpilot LOGIN PASSWORD '$PASSWORD'"
  fi
  for db in flowpilot flowpilot_test; do
    if [ -z "$(sql -At -c "SELECT 1 FROM pg_database WHERE datname = '$db'")" ]; then
      sql -c "CREATE DATABASE $db OWNER flowpilot"
    fi
  done
  echo "PostgreSQL is ready on 127.0.0.1:$PORT (databases: flowpilot, flowpilot_test)"
}

case "${1:-}" in
  start) start ;;
  stop) "$BIN/pg_ctl" -D "$DATA" -m fast stop ;;
  status) "$BIN/pg_ctl" -D "$DATA" status ;;
  *) echo "Usage: $0 start | stop | status" >&2; exit 2 ;;
esac
