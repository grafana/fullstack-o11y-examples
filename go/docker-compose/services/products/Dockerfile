# Build context is ./services (single Go module for all three services).
FROM golang:1.27@sha256:d5a38a76c1e316c313b425959e05794b58b1c801efd690a5c423f830e7a3e964 AS build
WORKDIR /src
COPY . .
RUN CGO_ENABLED=0 go build -o /bin/app ./products

FROM gcr.io/distroless/static-debian12@sha256:6447365a6337c3732f412d1b74357b30a633831955b2bc45552b0086be907687
COPY --from=build /bin/app /app
EXPOSE 8001
ENTRYPOINT ["/app"]
