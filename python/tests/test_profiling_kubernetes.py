"""Render optional collectors without connecting to or changing a cluster."""

import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OVERLAYS = ROOT / "python/profiling/kubernetes"


class ProfilingKubernetesTests(unittest.TestCase):
    def render(self, mode):
        result = subprocess.run(
            ["kubectl", "kustomize", str(OVERLAYS / mode)],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return list(yaml.safe_load_all(result.stdout))

    def test_sdk_receiver_exposes_the_profile_ingest_port(self):
        resources = self.render("sdk")
        service = next(item for item in resources if item["kind"] == "Service")
        self.assertEqual(service["spec"]["ports"][0]["port"], 9999)
        deployment = next(item for item in resources if item["kind"] == "Deployment")
        self.assertEqual(
            service["spec"]["selector"], deployment["spec"]["selector"]["matchLabels"]
        )

    def test_alloy_profiler_runs_in_the_linux_host_pid_namespace(self):
        resources = self.render("alloy-ebpf")
        daemon = next(item for item in resources if item["kind"] == "DaemonSet")
        pod = daemon["spec"]["template"]["spec"]
        self.assertTrue(pod["hostPID"])
        self.assertEqual(pod["nodeSelector"]["kubernetes.io/os"], "linux")
        self.assertTrue(pod["containers"][0]["securityContext"]["privileged"])

    def test_otel_profiler_exports_to_the_local_profiles_backend(self):
        resources = self.render("otel-ebpf")
        daemon = next(item for item in resources if item["kind"] == "DaemonSet")
        pod = daemon["spec"]["template"]["spec"]
        self.assertTrue(pod["hostPID"])
        self.assertIn("otel-ebpf-profiler", pod["containers"][0]["image"])
        names = {
            item["metadata"]["name"] for item in resources if item["kind"] == "Service"
        }
        self.assertIn("profiles-pyroscope", names)
        self.assertIn("profiles-grafana", names)

    def test_otel_profiles_are_filtered_and_grafana_requires_login(self):
        config = yaml.safe_load(
            (OVERLAYS / "otel-ebpf/config.yaml").read_text()
        )
        pipeline = config["service"]["pipelines"]["profiles"]
        self.assertEqual(
            pipeline["processors"], ["k8s_attributes/profiles", "filter/bookstore"]
        )
        conditions = config["processors"]["filter/bookstore"][
            "profile_conditions"
        ]
        self.assertTrue(any('"bookstore"' in item for item in conditions))
        for name in ("products", "checkout", "shipping"):
            self.assertTrue(any(f'"{name}"' in item for item in conditions))
        grafana = next(
            item
            for item in self.render("otel-ebpf")
            if item["kind"] == "Deployment"
            and item["metadata"]["name"] == "profiles-grafana"
        )
        env = {
            item["name"]: item
            for item in grafana["spec"]["template"]["spec"]["containers"][0]["env"]
        }
        self.assertEqual(env["GF_AUTH_ANONYMOUS_ENABLED"]["value"], "false")
        self.assertNotIn("GF_AUTH_DISABLE_LOGIN_FORM", env)
        self.assertIn("secretKeyRef", env["GF_SECURITY_ADMIN_PASSWORD"]["valueFrom"])


if __name__ == "__main__":
    unittest.main()
