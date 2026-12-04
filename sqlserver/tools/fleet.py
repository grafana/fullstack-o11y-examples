"""Generate a self-contained Fleet pipeline without resolving credentials."""
import os
import sys

from common import ROOT, database_collectors

FLEET_ENVIRONMENT = ("GCLOUD_FM_URL", "GCLOUD_FM_USERNAME", "GCLOUD_RW_API_KEY",
                     "GCLOUD_FM_COLLECTOR_ID")


def fleet_pipeline(replacement):
    destinations = (ROOT / "sqlserver/alloy/fleet-destinations.alloy").read_text()
    collectors = database_collectors(replacement)
    return destinations + "\n" + collectors.replace(
        "loki.write.grafana_cloud", "loki.write.sqlserver_fleet").replace(
        "prometheus.remote_write.grafana_cloud", "prometheus.remote_write.sqlserver_fleet")


def write_fleet_pipeline(directory, replacement):
    path = directory / "fleet-pipeline.alloy"
    path.write_text(fleet_pipeline(replacement))
    os.chmod(path, 0o600)
    print(f"Fleet Management pipeline (upload separately): {path}", file=sys.stderr)
