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
# The script exits non-zero, and prints the sqlcmd output, if session A cannot
# take the lock or any session fails. Samples are only collected for queries
# that Query Store admitted and Alloy tracks: see "Blocking and error
# scenarios" in sqlserver/README.md and check with blocking-admission.sql
# before the run you want to observe. Wait events are emitted when each wait
# ends, so hold the lock for at least 30 seconds.

set -eu

HOLD="${1:-30}"
: "${MSSQL_HOST:?set MSSQL_HOST}" "${MSSQL_USER:?set MSSQL_USER}" "${MSSQL_PASSWORD:?set MSSQL_PASSWORD}"
case "$HOLD" in '' | *[!0-9]*) echo "hold_seconds must be a whole number" >&2; exit 2 ;; esac
PORT="${MSSQL_PORT:-1433}"
UPDATE_SQL="UPDATE dbo.books_inventory SET stock_quantity = stock_quantity WHERE book_id = 1;"
DELAY="$(printf '%02d:%02d:%02d' $((HOLD / 3600)) $((HOLD % 3600 / 60)) $((HOLD % 60)))"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

# -b makes sqlcmd exit non-zero on any SQL error or failed connection. Always
# called in the background: exec makes $! the sqlcmd process itself, so wait
# returns its exit status and kill stops it.
run() {
  SQLCMDPASSWORD="$MSSQL_PASSWORD" exec sqlcmd -S "$MSSQL_HOST,$PORT" -U "$MSSQL_USER" \
    -d bookstore -C -b -l 20 -W "$@"
}

# Wait for one background session and show its output if it failed.
reap() { # name pid
  rc=0
  wait "$2" || rc=$?
  [ "$rc" -eq 0 ] && return 0
  echo "session $1 failed (exit $rc):" >&2
  sed 's/^/  /' "$OUT/$1.out" >&2
  return 1
}

# Session A: take the lock, announce it, hold it, then roll back.
run -Q "BEGIN TRAN;
$UPDATE_SQL
IF @@ROWCOUNT = 0 THROW 51001, 'Missing seed row: dbo.books_inventory needs book_id = 1. Run sqlserver/bookstore.sql first.', 1;
RAISERROR('lock-held', 0, 1) WITH NOWAIT;
WAITFOR DELAY '$DELAY';
ROLLBACK;" \
  > "$OUT/A.out" 2>&1 &
A_PID=$!

# The other sessions only block once A really holds the lock.
for _ in $(seq 1 30); do
  grep -q lock-held "$OUT/A.out" && break
  kill -0 "$A_PID" 2> /dev/null || break
  sleep 1
done
if ! grep -q lock-held "$OUT/A.out"; then
  kill "$A_PID" 2> /dev/null || true
  reap A "$A_PID" 2> /dev/null || true
  echo "session A did not take the row lock; nothing was blocked. Output:" >&2
  sed 's/^/  /' "$OUT/A.out" >&2
  exit 1
fi

PIDS=""
for n in B1 B2 B3; do
  run -Q "$UPDATE_SQL" > "$OUT/$n.out" 2>&1 &
  PIDS="$PIDS $n:$!"
  sleep 2
done

FAILED=0
for entry in $PIDS A:$A_PID; do
  reap "${entry%%:*}" "${entry##*:}" || FAILED=1
done
[ "$FAILED" -eq 0 ] || exit 1
echo "blocking scenario done (lock held ${HOLD}s)"
