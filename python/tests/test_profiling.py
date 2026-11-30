"""Exercise profiling selection at the native SDK boundary for both backends."""

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAPS = (
    ROOT / "python/docker-compose/services/common/pyroscope_setup.py",
    ROOT / "sqlserver/stacks/python/services/common/pyroscope_setup.py",
)


def load_bootstrap(path):
    spec = importlib.util.spec_from_file_location("profiling_bootstrap", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProfilingTests(unittest.TestCase):
    def configure(self, path, **environment):
        sdk = Mock()
        with (
            patch.dict(os.environ, environment, clear=True),
            patch.dict(sys.modules, {"pyroscope": sdk}),
            patch("atexit.register"),
        ):
            enabled = load_bootstrap(path).configure_profiling("products-service")
        return enabled, sdk

    def test_sdk_collects_memory_profiles(self):
        for path in BOOTSTRAPS:
            with self.subTest(path=str(path)):
                enabled, sdk = self.configure(
                    path, PYROSCOPE_SERVER_ADDRESS="http://alloy:9999"
                )
                self.assertTrue(enabled)
                self.assertTrue(
                    sdk.configure.call_args.kwargs.get("mem_enabled", False)
                )

    def test_ebpf_modes_leave_the_sdk_disabled(self):
        for path in BOOTSTRAPS:
            for mode in ("otel-ebpf", "alloy-ebpf"):
                with self.subTest(path=str(path), mode=mode):
                    enabled, sdk = self.configure(
                        path,
                        PYROSCOPE_SERVER_ADDRESS="http://alloy:9999",
                        PYROSCOPE_MODE=mode,
                    )
                    self.assertFalse(enabled)
                    sdk.configure.assert_not_called()

    def test_invalid_mode_is_rejected(self):
        for path in BOOTSTRAPS:
            with (
                self.subTest(path=str(path)),
                self.assertRaisesRegex(ValueError, "PYROSCOPE_MODE"),
            ):
                self.configure(path, PYROSCOPE_MODE="typo")


if __name__ == "__main__":
    unittest.main()
