"""Guard the Python stacks' SQLCommenter prerequisites.

opentelemetry-instrumentation-sqlalchemy declares sqlalchemy < 2.1.0. When the
installed SQLAlchemy is 2.1 or newer, the instrumentor logs a DependencyConflict
and skips instrumentation without failing, so SQL Server never receives the
traceparent comment that links traces to query samples. This applies to the SQL
Server stack and the MySQL/PostgreSQL stack alike.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE_REQUIREMENTS = (
    "sqlserver/stacks/python/services/common/base-requirements.txt",
    "python/docker-compose/services/common/base-requirements.txt",
)


def pinned_version(path, package):
    match = re.search(rf"^{package}==(\d+)\.(\d+)", (ROOT / path).read_text(), re.M | re.I)
    if match is None:
        raise AssertionError(f"{package} is not pinned with == in {path}")
    return int(match.group(1)), int(match.group(2))


class PythonSqlCommenterTests(unittest.TestCase):
    def test_sqlalchemy_stays_within_the_instrumentation_range(self):
        for path in BASE_REQUIREMENTS:
            with self.subTest(path=path):
                self.assertLess(pinned_version(path, "SQLAlchemy"), (2, 1), "SQLAlchemy must stay < 2.1")


if __name__ == "__main__":
    unittest.main()
