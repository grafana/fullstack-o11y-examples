"""SQL client boundary fake for the blocking scenario's process tests."""
import json
import os
import re
import sys
from pathlib import Path


def main():
    query = sys.argv[sys.argv.index("-Q") + 1]
    with Path(os.environ["SQLCMD_TEST_CALLS"]).open("a") as calls:
        calls.write(json.dumps(query) + "\n")
    holder = "BEGIN TRAN" in query
    failure = os.environ.get("SQLCMD_TEST_FAILURE")
    if failure == "connection" or (failure == "waiter" and not holder):
        print("simulated SQL client failure", file=sys.stderr)
        return 1
    rows = int(os.environ.get("SQLCMD_TEST_ROWS", "1"))
    for statement in query.split(";"):
        # Emulate the SQL Server row-count conditional and THROW at the client
        # boundary; no live database or application data is needed.
        guard = re.match(
            r"\s*IF\s+@@ROWCOUNT\s*=\s*0\s+THROW\s+\d+,\s*'([^']+)'",
            statement, re.IGNORECASE,
        )
        if guard and rows == 0:
            print(guard.group(1), file=sys.stderr)
            return 1 if "-b" in sys.argv else 0
        if "RAISERROR('lock-held'" in statement:
            print("lock-held", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
