# Filtering variant of otel/opentelemetry-collector-ebpf-profiler:0.166.0.
# The published image has no filter processor, so it cannot drop profiles from
# processes outside the bookstore backends before export.
FROM golang:1.26@sha256:dd1390438221f8eeb6ac8d2c298a22a55a7212a09d2e66bee100f6103e036d62 AS build
ARG OCB_VERSION=v0.166.0
RUN go install go.opentelemetry.io/collector/cmd/builder@${OCB_VERSION}
WORKDIR /src
COPY manifest.yaml .
RUN builder --config manifest.yaml --skip-compilation
WORKDIR /src/_build
RUN CGO_ENABLED=0 go build -trimpath -tags osusergo,netgo \
    -ldflags '-extldflags=-static' -o /otelcol-ebpf-profiler .

FROM alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f AS certs
RUN apk --no-cache add ca-certificates

FROM scratch
# Requires root and a privileged host PID namespace to see every process.
USER 0:0
COPY --from=certs /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=build --chmod=755 /otelcol-ebpf-profiler /otelcol-ebpf-profiler
ENTRYPOINT ["/otelcol-ebpf-profiler"]
