ARG ALLOY_IMAGE=grafana/alloy:v1.23.0@sha256:b209f37fad4426ba7ce4bc9911a5b4db3d369502543558845c7d3699fd48fb74
FROM ${ALLOY_IMAGE}
# SQL Server client connections verify the Amazon RDS certificate chain.
ADD --chmod=0644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /etc/ssl/certs/rds-ca-bundle.pem
