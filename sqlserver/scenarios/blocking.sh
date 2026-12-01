#!/bin/sh
# Lock blocking scenario for the bookstore database, run end to end.
#
# Session A takes a row lock and holds it; three sessions then update the same
# row and wait until A rolls back. No data changes: the UPDATE assigns
# stock_quantity to itself and session A rolls back. It produces the same waits
# as blocking.sql without needing two interactive sqlcmd windows.
#
# usage: blocking.sh [hold_seconds]     (default 30)
#
# Reads MSSQL_HOST, MSSQL_PORT (default 1433), MSSQL_USER and MSSQL_PASSWORD,
# the application login. If they come from 1Password, run through op run:
#   op run --env-file=sqlserver/compose/.env.<name> -- sqlserver/scenarios/blocking.sh 90
#
# Database Observability only samples queries that Query Store already tracks,
# so run this twice a few minutes apart (flush with sp_query_store_flush_db to
# speed up the first run's registration). Wait events are emitted when each wait
# ends, so hold the lock for at least 30 seconds.

set -eu

HOLD="${1:-30}"
: "${MSSQL_HOST:?set MSSQL_HOST}" "${MSSQL_USER:?set MSSQL_USER}" "${MSSQL_PASSWORD:?set MSSQL_PASSWORD}"
PORT="${MSSQL_PORT:-1433}"
LOCK_SQL="UPDATE dbo.books_inventory SET stock_quantity = stock_quantity WHERE book_id = 1;"

run() {
  SQLCMDPASSWORD="$MSSQL_PASSWORD" sqlcmd -S "$MSSQL_HOST,$PORT" -U "$MSSQL_USER" \
    -d bookstore -C -l 20 -W "$@"
}

# Session A: take the row lock, keep the connection open, then roll back.
(
  printf 'BEGIN TRAN;\n%s\nGO\n' "$LOCK_SQL"
  sleep "$HOLD"
  printf 'ROLLBACK;\nGO\n'
) | run > /dev/null 2>&1 &
sleep 4

# Sessions B: each one blocks on the same row until A rolls back.
for _ in 1 2 3; do
  run -Q "$LOCK_SQL" > /dev/null 2>&1 &
  sleep 2
done

wait
echo "blocking scenario done (lock held ${HOLD}s)"
