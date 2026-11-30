"""Send synthetic SDK profiles to loopback and verify CPU/memory sample types."""

import importlib.util
import os
import threading
import time
import zlib
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {"cpu", "alloc_objects", "alloc_space", "inuse_objects", "inuse_space"}


class Ingest(BaseHTTPRequestHandler):
    received: ClassVar[list[tuple[str, bytes]]] = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.received.append((self.headers.get("Content-Type", ""), body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args):
        pass


def sample_types(received):
    found: set[str] = set()
    for content_type, body in received:
        payloads = [body]
        if content_type.startswith("multipart/"):
            header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n"
            message = BytesParser().parsebytes(header.encode() + body)
            payloads = [
                part.get_payload(decode=True)
                for part in message.walk()
                if not part.is_multipart()
            ]
        for payload in payloads:
            if not isinstance(payload, bytes):
                continue
            if payload.startswith(b"\x1f\x8b"):
                payload = zlib.decompress(payload, 31)
            found.update(name for name in EXPECTED if name.encode() in payload)
    return found


def workload():
    end = time.monotonic() + 14
    while time.monotonic() < end:
        allocations = [bytearray(1024) for _ in range(8192)]
        sum(value * value for value in range(100000))
        time.sleep(0.05)
        del allocations


def main():
    import pyroscope

    server = ThreadingHTTPServer(("127.0.0.1", 0), Ingest)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(
        {
            "PYROSCOPE_SERVER_ADDRESS": f"http://127.0.0.1:{server.server_port}",
            "PYROSCOPE_MODE": "sdk",
            "PYROSCOPE_LABELS": "",
            "PYROSCOPE_APPLICATION_NAME": "python-profiling-validation",
        }
    )
    path = ROOT / "python/docker-compose/services/common/pyroscope_setup.py"
    spec = importlib.util.spec_from_file_location("bootstrap", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        assert module.configure_profiling("python-profiling-validation")
        workload()
    finally:
        pyroscope.shutdown()
        server.shutdown()
        server.server_close()
    observed = sample_types(Ingest.received)
    assert EXPECTED <= observed, f"Missing sample types: {EXPECTED - observed}"
    print("Observed SDK profile types:", ", ".join(sorted(observed)))


if __name__ == "__main__":
    main()
