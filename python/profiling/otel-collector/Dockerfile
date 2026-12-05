# Filtering variant of otel/opentelemetry-collector-ebpf-profiler:0.166.0.
# The published image has no filter processor, so it cannot drop profiles from
# processes outside the bookstore backends before export.
FROM golang:1.27@sha256:6c84d962396dfb090cedb41e7ec9e9f979888641bb159a317a2bcb11c4f99bd5 AS build
ARG OCB_VERSION=v0.166.0
RUN go install go.opentelemetry.io/collector/cmd/builder@${OCB_VERSION}
WORKDIR /src
COPY manifest.yaml .
RUN builder --config manifest.yaml --skip-compilation
WORKDIR /src/_build
RUN CGO_ENABLED=0 go build -trimpath -tags osusergo,netgo \
    -ldflags '-extldflags=-static' -o /otelcol-ebpf-profiler .

FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS certs
RUN apk --no-cache add ca-certificates

FROM scratch
# Requires root and a privileged host PID namespace to see every process.
USER 0:0
COPY --from=certs /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=build --chmod=755 /otelcol-ebpf-profiler /otelcol-ebpf-profiler
ENTRYPOINT ["/otelcol-ebpf-profiler"]
