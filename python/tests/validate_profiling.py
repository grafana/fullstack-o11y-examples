"""Validate profiling configurations with the exact shipped collector binaries."""

import io
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILING = ROOT / "python/profiling"
ALLOY = "grafana/alloy:v1.22.0@sha256:9acc2529bc1edb7f5b2bd801dd8334ebc80c158e3a9e5526ecd7c9a273d43189"
OTEL = "bookstore-otel-ebpf-profiler:0.166.0"


def validate_alloy():
    archive = io.BytesIO()
    paths = sorted(PROFILING.rglob("*.alloy"))
    with tarfile.open(fileobj=archive, mode="w") as output:
        for index, path in enumerate(paths):
            content = path.read_bytes()
            info = tarfile.TarInfo(f"{index}.alloy")
            info.size, info.mode = len(content), 0o644
            output.addfile(info, io.BytesIO(content))
    command = [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "-i",
        "--entrypoint",
        "/bin/sh",
    ]
    values = {
        "GCLOUD_PYROSCOPE_URL": "http://127.0.0.1:4040",
        "GCLOUD_PYROSCOPE_USERNAME": "validation",
        "GCLOUD_PYROSCOPE_PASSWORD": "validation",
        "ASSERTS_ENV": "test",
        "ASSERTS_SITE": "test",
        "NODE_NAME": "test-node",
        "COMPOSE_PROJECT_NAME": "validation",
    }
    for key, value in values.items():
        command.extend(["-e", f"{key}={value}"])
    script = (
        "mkdir /tmp/profiling && tar xf - -C /tmp/profiling && "
        "for config in /tmp/profiling/*.alloy; do "
        '/bin/alloy validate "$config" || exit 1; done'
    )
    subprocess.run(
        command + [ALLOY, "-c", script], input=archive.getvalue(), check=True
    )
    print(f"Validated {len(paths)} Alloy configurations", flush=True)


def validate_otel():
    subprocess.run(
        ["docker", "build", "-q", "-t", OTEL, str(PROFILING / "otel-collector")],
        check=True,
    )
    paths = [
        PROFILING / "otel-docker.yaml",
        PROFILING / "kubernetes/otel-ebpf/config.yaml",
    ]
    for path in paths:
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "-e",
                "PYROSCOPE_OTLP_ENDPOINT=127.0.0.1:4040",
                "-e",
                "PYROSCOPE_OTLP_TLS_INSECURE=true",
                "-v",
                f"{path}:/etc/otel/config.yaml:ro",
                OTEL,
                "validate",
                "--config=/etc/otel/config.yaml",
                "--feature-gates=service.profilesSupport",
            ],
            check=True,
        )
    print(f"Validated {len(paths)} OTel configurations", flush=True)


if __name__ == "__main__":
    validate_alloy()
    validate_otel()
