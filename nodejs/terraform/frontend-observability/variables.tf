variable "grafana_url" {
  description = "Grafana Cloud stack URL, for example https://<your-stack>.grafana.net/."
  type        = string
}

variable "grafana_auth" {
  description = <<-EOT
    Grafana Cloud auth token for your stack, with alerting-rule
    write scope (needed to create grafana_rule_group / grafana_folder
    resources). Never set a default or write this to a file — supply it via
    the TF_VAR_grafana_auth environment variable at plan/apply time, e.g.:

      export TF_VAR_grafana_auth=$(grep '^GRAFANA_SERVICE_ACCOUNT_TOKEN=' \
        ../../docker-compose/.env | cut -d= -f2-)
  EOT
  type        = string
  sensitive   = true
}

variable "faro_app_id" {
  description = "Bookstore FaroApp id in your Grafana Cloud stack (gcx frontend apps list --context <your-stack>)."
  type        = string
}

variable "faro_app_name" {
  description = <<-EOT
    Bookstore FaroApp name in your Grafana Cloud stack. Matches the `service_name` Loki
    label on Faro logs and the `client` / `asserts_relation_src_service`
    label on the traces_service_graph_request_total metric.
  EOT
  type        = string
  default     = "Bookstore"
}
