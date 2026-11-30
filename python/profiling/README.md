# Python profiling options

Choose one profiling route for products, checkout, and shipping. The HTTP,
database, trace, log, and metric instrumentation stays enabled in every mode.

| Option | Collector | Profile types | Destination |
| --- | --- | --- | --- |
| A: `sdk` | Python `pyroscope-io` SDK in each worker | CPU, allocated objects/bytes, live objects/bytes | SDK → Alloy → Grafana Cloud Profiles |
| B: `otel-ebpf` | OpenTelemetry eBPF profiler on each Linux host/node | CPU | OTLP Profiles → local Pyroscope; local Grafana for queries |
| C: `alloy-ebpf` | Alloy `pyroscope.ebpf` on each Linux host/node | CPU | Alloy → Grafana Cloud Profiles |

The Python SDK **pushes** profiles; it does not expose a pull endpoint. This
stack pins `pyroscope-io` 1.4.0 and enables memory with `mem_enabled=True`.
The SDK starts when Gunicorn imports the application after forking; keep
`--preload` disabled. Free-threaded Python builds do not support this memory
profiler. CPU span profiles retain the existing `pyroscope-otel` integration;
memory profiles and the eBPF routes do not promise the same span correlation.

The eBPF routes require a compatible **Linux** kernel, host PID access, root,
and privileged collectors. Run Compose on a Linux Docker host or use Linux
Kubernetes nodes. macOS cannot run these profilers natively; Docker Desktop or
Podman VM kernels may lack required eBPF features. The collector configurations
include the required host mounts. Applications themselves remain unprivileged.

## Docker Compose

Configure the existing `.env`, including `GCLOUD_PYROSCOPE_URL`,
`GCLOUD_PYROSCOPE_USERNAME`, and `GCLOUD_PYROSCOPE_PASSWORD` for A/C.
Run the following commands from `python/docker-compose`.

### A. SDK CPU and memory profiles (default)

```bash
docker compose up -d --build --remove-orphans
```

`PYROSCOPE_MODE=sdk` starts both samplers and pushes to `http://alloy:9999`.
An empty `PYROSCOPE_SERVER_ADDRESS` disables the SDK if you run the images
outside this Compose configuration.

### B. OpenTelemetry eBPF CPU profiles

```bash
docker compose -f docker-compose.yml -f compose.otel-ebpf.yaml \
  up -d --build --remove-orphans
```

This selects `PYROSCOPE_MODE=otel-ebpf`, disables the in-process SDK, and starts
the OTel profiler (built from [`otel-collector/`](otel-collector/Dockerfile), the
upstream 0.166.0 profiler plus a filter processor), Pyroscope 2.4.4, and Grafana
13.3.2. Open
<http://localhost:3001/explore> and select **Python OTel Profiles**. These local
profiles are separate from Grafana Cloud. Pyroscope is bound to loopback port
4040 and Grafana to loopback port 3001; the Compose profile data volume persists
when containers are recreated.

The OTel profiler samples every process on the Docker host, but its filter
processor drops everything except `products-service`, `checkout-service`, and
`shipping-service` (matched on `service.name` from the applications'
`OTEL_SERVICE_NAME`) before export. Processes with other or missing service
names are dropped. Containers in another Compose project that use one of these
three names can also appear in Pyroscope; the Java example, for instance, sets
`OTEL_SERVICE_NAME=products-service`, so its profiles pass this filter when both
stacks run on the same host.
It does not use the third-party Docker-to-Kubernetes metadata shim from the
upstream Docker example.

`PYROSCOPE_OTLP_ENDPOINT` defaults to `profiles-pyroscope:4040` and
`PYROSCOPE_OTLP_TLS_INSECURE` to `true` for this local connection. To target a
different compatible Pyroscope OTLP gRPC receiver, override the host:port and
set the TLS setting appropriately. Configure any destination authentication in
[`otel-docker.yaml`](otel-docker.yaml). The OTel Profiles protocol is still
evolving, so update profiler and backend versions together.

The ordinary `OTEL_EXPORTER_OTLP_ENDPOINT` is for traces, metrics, and logs;
neither that endpoint nor Alloy's `pyroscope.receive_http` endpoint accepts this
OTLP Profiles stream. Do not substitute a Grafana Cloud traces gateway URL.

### C. Alloy eBPF CPU profiles

```bash
docker compose -f docker-compose.yml -f compose.alloy-ebpf.yaml \
  up -d --build --remove-orphans
```

This selects `PYROSCOPE_MODE=alloy-ebpf`, disables the SDK, and starts a dedicated
Alloy profiler. Docker discovery selects only the three opted-in backends in
the active Compose project (`bookstore-o11y-python` by default, or the `-p` /
`COMPOSE_PROJECT_NAME` value you launch with). Their container labels set
`service_name` to match their trace service names. Profiles go to Grafana Cloud
using the existing `GCLOUD_PYROSCOPE_*` settings.

Both eBPF overrides use the same `python-profiler` service, so switching between
B and C recreates that collector. Use `--remove-orphans` when switching routes
to remove unused collectors/backends. Do not combine both override files.

### 1Password environment files

If your environment file contains `op://` references, resolve them with
`op run`; passing that file directly to Compose leaves literal references in
the containers. For example, from `python/docker-compose`:

```bash
op run --env-file=../../sqlserver/compose/.env.ep-amer -- \
  docker compose -f docker-compose.yml -f compose.alloy-ebpf.yaml \
  up -d --build --remove-orphans
```

### SQL Server variants

The SQL Server Python images use the same SDK version and mode selection. From
the repository root, pass the override through the existing launcher:

```bash
./scripts/swap-db compose python postgres -- \
  -f compose.alloy-ebpf.yaml up -d --build --remove-orphans
```

Use `compose.otel-ebpf.yaml` for B or omit the override for A. Keep using your
normal `--env-file`/`BOOKSTORE_ENV_FILE` and `op run` setup for credentials.

## Kubernetes

First deploy the Python stack using [`../k8s/README.md`](../k8s/README.md), or
render/deploy its SQL Server variant. Rebuild the backend images to include
SDK 1.4.0 and this bootstrap. For A/C, populate the three `GCLOUD_PYROSCOPE_*`
keys in the `bookstore/grafana-cloud` Secret. Commands below run from the
repository root and install profiling resources into `bookstore` only.

Before switching routes, stop the previous collector without deleting the
application or database resources:

```bash
kubectl -n bookstore delete daemonset python-profiler --ignore-not-found
kubectl -n bookstore delete deployment python-profile-receiver --ignore-not-found
```

### A. SDK CPU and memory profiles

```bash
kubectl apply -k python/profiling/kubernetes/sdk
kubectl -n bookstore set env deployment/products deployment/checkout deployment/shipping \
  PYROSCOPE_MODE=sdk PYROSCOPE_SERVER_ADDRESS=http://python-profile-receiver:9999 \
  PYROSCOPE_LABELS=namespace=bookstore
```

The dedicated Alloy receiver forwards SDK profiles to Grafana Cloud. No host
PID namespace or privileged collector is needed for this option.

### B. OpenTelemetry eBPF CPU profiles

The filter needs a collector image with the filter processor, which the
published profiler image lacks. Build it from
[`otel-collector/`](otel-collector/Dockerfile) and push it to a registry your
nodes can pull from, then point Kustomize at it. Grafana requires a login; its
admin password comes from a Secret you create (nothing is committed):

```bash
IMAGE=<your-registry>/bookstore-otel-ebpf-profiler:0.166.0
docker build -t "$IMAGE" python/profiling/otel-collector && docker push "$IMAGE"
(cd python/profiling/kubernetes/otel-ebpf && \
  kustomize edit set image "bookstore-otel-ebpf-profiler=$IMAGE")
kubectl -n bookstore create secret generic profiles-grafana-admin \
  --from-literal=password="$(openssl rand -base64 24)"
kubectl apply -k python/profiling/kubernetes/otel-ebpf
kubectl -n bookstore set env deployment/products deployment/checkout deployment/shipping \
  PYROSCOPE_MODE=otel-ebpf
kubectl -n bookstore port-forward svc/profiles-grafana 3001:3000
```

Open <http://localhost:3001/explore>, sign in as `admin` with the password from
the Secret created below, and select **Python OTel Profiles**. The DaemonSet
runs on Linux nodes, enriches profiles with pod/container/deployment metadata,
and exports to the included Pyroscope Service. The eBPF receiver samples every
process on the node, so the collector's filter processor drops profiles unless
they come from the `products`, `checkout`, or `shipping` Deployments in the
`bookstore` namespace; workloads in other namespaces and host processes never
reach Pyroscope. Its namespace Role
grants pod and ReplicaSet discovery. The local Kubernetes backend uses
`emptyDir`: profile data is lost when its pod is replaced. This is a demo
backend, not a persistent production installation.

Change `PYROSCOPE_OTLP_ENDPOINT` and `PYROSCOPE_OTLP_TLS_INSECURE` in
[`collector.yaml`](kubernetes/otel-ebpf/collector.yaml) to use another compatible
backend. Add any required exporter authentication in the collector config.

### C. Alloy eBPF CPU profiles

```bash
kubectl apply -k python/profiling/kubernetes/alloy-ebpf
kubectl -n bookstore set env deployment/products deployment/checkout deployment/shipping \
  PYROSCOPE_MODE=alloy-ebpf
```

The DaemonSet discovers only products/checkout/shipping pods in `bookstore` on
its own node. It preserves the application's `*-service` profile names and
forwards CPU profiles to Grafana Cloud.

The `set env` commands roll the backend Deployments without changing their
images or database configuration. Keep these environment values in your own
deployment overlays if you later reapply the base manifests. When leaving B,
its `profiles-pyroscope` and `profiles-grafana` Deployments can be deleted after
you finish querying the local profiles.

## Verify and test

Generate traffic with [`../../k6`](../../k6/README.md). In Grafana Cloud Profiles
for A/C, select `products-service`, `checkout-service`, or `shipping-service`.
For A, verify CPU plus allocated/live objects and bytes. For B, use the local
Grafana datasource. B/C expose CPU profiles, not Python heap profiles.

From the repository root:

```bash
python -m pip install -r sqlserver/tests/requirements.txt pyroscope-io==1.4.0
python -m unittest discover -s python/tests -p 'test_*.py'
python python/tests/validate_profiling.py
python python/tests/smoke_sdk_profiles.py
```

The unit/configuration tests render all three modes. The validator builds the filtering
collector image and runs it and the pinned Alloy binary without host privileges
or network access (this checks config and filter syntax, not live filtering). The
14-second SDK smoke test generates synthetic allocations and verifies actual
CPU and all four memory profile sample types against a loopback receiver.
Live eBPF collection additionally requires a compatible Linux host/node.

## References

- [Pyroscope Python SDK and memory profiling](https://grafana.com/docs/pyroscope/latest/configure-client/language-sdks/python/)
- [OpenTelemetry eBPF profiler](https://grafana.com/docs/pyroscope/latest/configure-client/opentelemetry/ebpf-profiler/)
- [Alloy eBPF on Docker](https://grafana.com/docs/pyroscope/latest/configure-client/grafana-alloy/ebpf/setup-docker/)
- [Alloy eBPF on Kubernetes](https://grafana.com/docs/pyroscope/latest/configure-client/grafana-alloy/ebpf/setup-kubernetes/)
- [Upstream OTel eBPF examples](https://github.com/grafana/pyroscope/tree/main/examples/otel-collector/ebpf)
