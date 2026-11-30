"""Optional Pyroscope continuous profiling for the bookstore services.

The SDK pushes CPU and memory profiles to Alloy. The eBPF modes leave the SDK
disabled and collect CPU profiles outside the application. An unset or empty
``PYROSCOPE_SERVER_ADDRESS`` also disables the SDK. Call after the last fork;
the Gunicorn commands intentionally omit --preload.
"""

import atexit
import logging
import os

logger = logging.getLogger(__name__)


def _parse_labels() -> dict:
    """Parse PYROSCOPE_LABELS ("k=v,k2=v2", the Pyroscope Java agent's format)
    so labels come from docker-compose.yml instead of being hardcoded here."""
    tags = {}
    for pair in os.environ.get("PYROSCOPE_LABELS", "").split(","):
        key, sep, value = pair.strip().partition("=")
        if sep and key:
            tags[key] = value
    return tags


def configure_profiling(service_name: str) -> bool:
    """Start CPU/memory SDK profiling; return whether to install its span processor."""
    mode = os.environ.get("PYROSCOPE_MODE", "sdk")
    if mode not in ("sdk", "otel-ebpf", "alloy-ebpf"):
        raise ValueError("PYROSCOPE_MODE must be sdk, otel-ebpf, or alloy-ebpf")
    if mode != "sdk":
        return False
    server_address = os.environ.get("PYROSCOPE_SERVER_ADDRESS", "")
    if not server_address:
        logger.info("PYROSCOPE_SERVER_ADDRESS not set; continuous profiling disabled")
        return False

    # Imported lazily so disabled runs never load the native sampler extension.
    import pyroscope

    # application_name must match the OTel service name so profiles and traces
    # correlate on service_name in Grafana Cloud.
    pyroscope.configure(
        application_name=os.environ.get("PYROSCOPE_APPLICATION_NAME", service_name),
        server_address=server_address,
        mem_enabled=True,
        tags=_parse_labels(),
    )
    # Flush the in-flight profile when the worker exits.
    atexit.register(pyroscope.shutdown)
    return True
