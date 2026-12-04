"""Exercise the optional Fleet Management deployment through the swap launcher."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sqlserver/tools"))
from cli import parser
from compose import swap_model
from kubernetes import render_kubernetes


class FleetTests(unittest.TestCase):
    def test_compose_accepts_fleet_before_language(self):
        args = parser().parse_args([
            "compose", "--alloy-config", "fleet", "python", "both", "up", "-d"])
        self.assertEqual(args.alloy_config, "fleet")
        self.assertEqual(args.command, ["up", "-d"])

    def test_launcher_renders_fleet_without_resolving_credentials(self):
        result = subprocess.run([
            str(ROOT / "scripts/swap-db"), "compose", "--env-file",
            str(ROOT / "sqlserver/compose/.env.example"), "--alloy-config", "fleet",
            "python", "both", "config", "--no-interpolate", "--format", "json"],
            check=True, capture_output=True, text=True)
        alloy = json.loads(result.stdout)["services"]["alloy"]
        self.assertIn("${GCLOUD_RW_API_KEY:?", alloy["environment"]["GCLOUD_RW_API_KEY"])
        self.assertIn("compose-fleet", next(v["source"] for v in alloy["volumes"]
                                           if v["target"] == "/etc/alloy/config.alloy"))

    def test_compose_fleet_leaves_sqlserver_collection_to_remote_pipeline(self):
        result = subprocess.run([
            "docker", "compose", "-f", str(ROOT / "python/docker-compose/docker-compose.yml"),
            "config", "--no-interpolate", "--format", "json"],
            check=True, capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as directory:
            model = swap_model(json.loads(result.stdout), "python", "mysql", Path(directory),
                               alloy_config="fleet")
            alloy = model["services"]["alloy"]
            config = Path(next(v["source"] for v in alloy["volumes"]
                               if v["target"] == "/etc/alloy/config.alloy")).read_text()
            self.assertIn("remotecfg {", config)
            self.assertNotIn('database_observability.sql_server "', config)
            self.assertIn('database_observability.postgres "', config)
            pipeline = (Path(directory) / "fleet-pipeline.alloy").read_text()
            self.assertIn('database_observability.sql_server "sqlserver_bookstore"', pipeline)
            self.assertNotIn('"sqlserver_shipping"', pipeline)
            self.assertIn('loki.write "sqlserver_fleet"', pipeline)
            self.assertIn('prometheus.remote_write "sqlserver_fleet"', pipeline)
            self.assertIn("${GCLOUD_FM_URL:?", alloy["environment"]["GCLOUD_FM_URL"])
            self.assertNotIn("GCLOUD_RW_API_KEY", model["services"]["products"]["environment"])

    def test_kubernetes_fleet_injects_bootstrap_credentials_into_alloy(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "deployment.yaml"
            args = parser().parse_args([
                "kubernetes", "go", "both", "--alloy-config", "fleet", "--output", str(path)])
            args.tag = "test"
            render_kubernetes(args)
            documents = list(yaml.safe_load_all(path.read_text()))
            config = next(d["data"]["config.alloy"] for d in documents
                          if d["kind"] == "ConfigMap" and d["metadata"]["name"] == "alloy-config")
            self.assertIn("remotecfg {", config)
            self.assertNotIn('database_observability.sql_server "', config)
            alloy = next(d for d in documents
                         if d["kind"] == "Deployment" and d["metadata"]["name"] == "alloy")
            container = alloy["spec"]["template"]["spec"]["containers"][0]
            token = next(v for v in container["env"] if v["name"] == "GCLOUD_RW_API_KEY")
            self.assertEqual(token["valueFrom"]["secretKeyRef"],
                             {"name": "bookstore-sqlserver", "key": "GCLOUD_RW_API_KEY"})


if __name__ == "__main__":
    unittest.main()
