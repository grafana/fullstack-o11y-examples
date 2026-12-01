"""Exercise the blocking CLI with a SQL client fake, without touching RDS."""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class BlockingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        fixture = ROOT / "sqlserver/tests/fixtures/sqlcmd.py"
        client = self.directory / "sqlcmd"
        client.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} "
                          f"{shlex.quote(str(fixture))} \"$@\"\n")
        client.chmod(0o700)
        sleeper = self.directory / "sleep"
        sleeper.write_text("#!/bin/sh\nexec /bin/sleep 0.05\n")
        sleeper.chmod(0o700)
        self.calls = self.directory / "calls.jsonl"

    def scenario(self, **overrides):
        environment = dict(os.environ, PATH=f"{self.directory}{os.pathsep}{os.environ['PATH']}",
                           MSSQL_HOST="example.invalid", MSSQL_USER="test",
                           MSSQL_PASSWORD="synthetic-test-value",
                           SQLCMD_TEST_CALLS=str(self.calls), **overrides)
        return subprocess.run([str(ROOT / "sqlserver/scenarios/blocking.sh"), "30"],
                              env=environment, check=False, capture_output=True,
                              text=True, timeout=10)

    def test_missing_seed_row_fails_before_launching_waiters(self):
        result = self.scenario(SQLCMD_TEST_ROWS="0")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("seed row", result.stderr)
        calls = [json.loads(line) for line in self.calls.read_text().splitlines()]
        self.assertEqual(len(calls), 1, "Waiters must not start without a locked seed row")
        self.assertNotIn("scenario done", result.stdout)

    def test_seeded_scenario_launches_all_waiters(self):
        result = self.scenario()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("scenario done", result.stdout)
        self.assertEqual(len(self.calls.read_text().splitlines()), 4)

    def test_connection_failure_stops_the_scenario(self):
        result = self.scenario(SQLCMD_TEST_FAILURE="connection")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("simulated SQL client failure", result.stderr)
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_waiter_failure_is_reported(self):
        result = self.scenario(SQLCMD_TEST_FAILURE="waiter")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("session B1 failed", result.stderr)
        self.assertIn("simulated SQL client failure", result.stderr)
        self.assertNotIn("scenario done", result.stdout)


if __name__ == "__main__":
    unittest.main()
