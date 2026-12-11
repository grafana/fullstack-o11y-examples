# Filtering variant of otel/opentelemetry-collector-ebpf-profiler:0.166.0.
# The published image has no filter processor, so it cannot drop profiles from
# processes outside the bookstore backends before export.
FROM golang:1.26 AS build
ARG OCB_VERSION=v0.166.0
RUN go install go.opentelemetry.io/collector/cmd/builder@${OCB_VERSION}
WORKDIR /src
COPY manifest.yaml .
RUN builder --config manifest.yaml --skip-compilation
WORKDIR /src/_build
RUN CGO_ENABLED=0 go build -trimpath -tags osusergo,netgo \
    -ldflags '-extldflags=-static' -o /otelcol-ebpf-profiler .

FROM alpine:3.25@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc AS certs
RUN apk --no-cache add ca-certificates

FROM scratch
# Requires root and a privileged host PID namespace to see every process.
USER 0:0
COPY --from=certs /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=build --chmod=755 /otelcol-ebpf-profiler /otelcol-ebpf-profiler
ENTRYPOINT ["/otelcol-ebpf-profiler"]
