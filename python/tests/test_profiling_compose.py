"""Render the profiling launch commands without reading local credentials."""

import json
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
STACK = ROOT / "python/docker-compose"


class ProfilingComposeTests(unittest.TestCase):
    def render(self, mode, override=None):
        command = [
            "docker",
            "compose",
            "--env-file",
            "/dev/null",
            "--project-directory",
            str(STACK),
            "-f",
            str(STACK / "docker-compose.yml"),
        ]
        if mode != "sdk":
            command.extend(["-f", str(STACK / f"compose.{mode}.yaml")])
        if override:
            command.extend(["-f", str(STACK / override)])
        result = subprocess.run(
            command + ["config", "--no-interpolate", "--format", "json"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        services = json.loads(result.stdout)["services"]
        for service in services.values():
            environment = service.get("environment", {})
            if isinstance(environment, list):
                service["environment"] = dict(
                    item.split("=", 1) for item in environment
                )
        return services

    def test_alloy_mode_disables_the_sdk_for_every_backend(self):
        services = self.render("alloy-ebpf")
        for name in ("products", "checkout", "shipping"):
            self.assertEqual(
                services[name]["environment"]["PYROSCOPE_MODE"], "alloy-ebpf"
            )
        self.assertEqual(services["python-profiler"]["pid"], "host")
        self.assertTrue(services["python-profiler"]["privileged"])

    def test_alloy_discovery_follows_the_effective_project_name(self):
        config = (ROOT / "python/profiling/alloy-docker.alloy").read_text()
        self.assertIn('sys.env("COMPOSE_PROJECT_NAME")', config)
        self.assertNotIn("bookstore-o11y-python", config)
        result = subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                "/dev/null",
                "--project-directory",
                str(STACK),
                "-p",
                "bookstore-review",
                "-f",
                str(STACK / "docker-compose.yml"),
                "-f",
                str(STACK / "compose.alloy-ebpf.yaml"),
                "config",
                "--format",
                "json",
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        profiler = json.loads(result.stdout)["services"]["python-profiler"]
        self.assertEqual(
            profiler["environment"]["COMPOSE_PROJECT_NAME"], "bookstore-review"
        )

    def test_otel_mode_uses_a_separate_profiles_collector(self):
        services = self.render("otel-ebpf")
        for name in ("products", "checkout", "shipping"):
            self.assertEqual(
                services[name]["environment"]["PYROSCOPE_MODE"], "otel-ebpf"
            )
        profiler = services["python-profiler"]
        self.assertIn("otel-ebpf-profiler", profiler["image"])
        self.assertIn("otel-collector", profiler["build"]["context"])
        self.assertIn("profiles-pyroscope", services)
        self.assertIn("profiles-grafana", services)

    def test_otel_config_drops_profiles_outside_the_bookstore_services(self):
        config = yaml.safe_load((ROOT / "python/profiling/otel-docker.yaml").read_text())
        self.assertEqual(
            config["service"]["pipelines"]["profiles"]["processors"],
            ["filter/bookstore"],
        )
        conditions = config["processors"]["filter/bookstore"][
            "profile_conditions"
        ]
        for name in ("products", "checkout", "shipping"):
            self.assertTrue(any(f'"{name}-service"' in item for item in conditions))

    def test_arm64_crypto_workaround_uses_native_openssl_fallback(self):
        services = self.render(
            "sdk", "docker-compose.arm64-cryptography-workaround.yml"
        )
        for name in ("products", "checkout"):
            with self.subTest(service=name):
                self.assertEqual(
                    services[name]["environment"].get("OPENSSL_armcap"), "0"
                )
                self.assertNotIn("platform", services[name])


if __name__ == "__main__":
    unittest.main()
