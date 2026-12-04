# SQL Server collection: local or Fleet Management

Choose how Alloy receives its SQL Server Database Observability configuration:

| Option | Launcher argument | SQL Server collection |
| --- | --- | --- |
| Local (default) | `--alloy-config local`, or omit it | Starts from `database.alloy` with Alloy |
| Fleet Management | `--alloy-config fleet` | Starts only after Fleet assigns the SQL Server pipeline |

Both options keep the existing app telemetry, profiling, and collectors for any
retained MySQL or PostgreSQL database. Fleet controls SQL Server collection only.
Both require the SQL grants, monitoring DSNs, RDS CA bundle, and Alloy 1.22.0
described in the [SQL Server setup](../README.md).

## Configure Fleet credentials

Add these four settings to your existing Compose env file. The tracked
`sqlserver/compose/.env.example` includes empty entries; existing private env
files need these entries added separately:

```dotenv
GCLOUD_FM_URL=https://COPY_THE_EXACT_FLEET_MANAGEMENT_URL
GCLOUD_FM_USERNAME=YOUR_FLEET_INSTANCE_ID
GCLOUD_RW_API_KEY=YOUR_COLLECTOR_SETUP_TOKEN
GCLOUD_FM_COLLECTOR_ID=bookstore-python-sqlserver-demo-01
```

Copy the URL and instance ID from **Connections > Fleet Management > API**.
Create a token through **Connections > Collector Setup** with
`set:alloy-data-write`, following the
[onboarding instructions](https://grafana.com/docs/grafana-cloud/send-data/fleet-management/set-up/onboard-collectors/standalone-alloy/).
This token also supports Fleet's generated self-monitoring pipelines.
SQL Server telemetry continues using the existing `GCLOUD_PROMETHEUS_*` and
`GCLOUD_LOKI_*` credentials, with `metrics:write` and `logs:write` respectively.

Give every independently running collector a unique ID and keep that ID stable
across its restarts. This example runs one Alloy per stack; it does not configure
HA or sharding. Store tokens and database passwords in your local secret store.
The generated Fleet pipeline contains environment references, not resolved secrets.

## Run with Docker Compose

From the repository root, pass launcher options **before** the language and
database selection. Options after the selection are Docker Compose arguments:

```sh
./scripts/swap-db compose \
  --env-file sqlserver/compose/.env \
  --alloy-config fleet python both up -d --build
```

For a 1Password-backed env file:

```sh
op run --env-file=sqlserver/compose/.env.wcalldemo -- \
  ./scripts/swap-db compose \
  --env-file sqlserver/compose/.env.wcalldemo \
  --alloy-config fleet python both up -d --build
```

Use `go`, `nodejs`, `java`, or `ruby` in place of `python`, and `mysql` or
`postgres` in place of `both`, as needed. The launcher writes:

- `.sqlserver/python/both/compose-fleet/config.alloy`: app telemetry, any retained
  native database collectors, and the `remotecfg.alloy` bootstrap.
- `.sqlserver/python/both/compose-fleet/fleet-pipeline.alloy`: the complete SQL
  Server pipeline to paste into Fleet Management.

No SQL Server collector runs from the local Fleet config. The bootstrap polls
Fleet every minute and starts with the attribute `db_o11y=disabled`.
Fleet credentials and the monitoring DSNs are passed only to Alloy.

## Run with Kubernetes

Build the images and create the normal Secrets as in the SQL Server setup. Add
the four `GCLOUD_*` Fleet settings above to the **bookstore-sqlserver** Secret;
`sqlserver/.env.example` includes the keys. The existing **grafana-cloud** Secret
still supplies the telemetry destinations and their credentials.

```sh
./scripts/swap-db kubernetes python both --alloy-config fleet \
  --registry ghcr.io/YOUR_ORG --tag YOUR_BUILT_TAG \
  --output /tmp/bookstore-python-fleet.yaml
kubectl apply -f /tmp/bookstore-python-fleet.yaml
kubectl -n bookstore rollout restart deployment/alloy
kubectl -n bookstore rollout status deployment/alloy
```

The pipeline to upload is
`.sqlserver/python/both/kubernetes-fleet/fleet-pipeline.alloy`.
Regenerate the Secret and restart Alloy after changing its credentials.

## Assign the pipeline and toggle collection

1. Open **Connections > Fleet Management > Inventory** and find your collector
   by `GCLOUD_FM_COLLECTOR_ID`.
2. Create a **Custom configuration** pipeline in the **Remote configuration**
   tab. Paste the generated `fleet-pipeline.alloy` content into its Alloy editor.
   Follow the [custom pipeline instructions](https://grafana.com/docs/grafana-cloud/send-data/fleet-management/set-up/configuration-pipelines/create-custom-alloy-pipeline/).
3. Match `app=bookstore`, `group=sqlserver`, `database_selection=both`, and
   `db_o11y=enabled`. Change the selection matcher for a mixed database stack.
   Also match your collector ID (`collector.ID`) to target this specific demo.
4. Test and save the pipeline. Keep it assigned only to the intended collector;
   assigning the same databases to independent collectors duplicates telemetry.
5. To **enable**, edit the collector's **remote attributes** in Inventory and set
   `db_o11y=enabled`. Remote attributes override the bootstrap's disabled value.
   Wait for the next successful poll, normally within one minute.
6. To **disable**, set that remote attribute to `db_o11y=disabled`. Fleet returns
   a configuration without the SQL Server pipeline, stopping its collectors.
   App telemetry and any retained native database collection continue running.

Do not assign a second pipeline collecting these same SQL Server databases.
Keep pipeline matchers aligned with the deployed database selection. Disabling
does not remove data already stored in Grafana Cloud, and queued writes may drain.
A Fleet connectivity or authentication failure is not a disable action: Alloy
can retain its last successfully loaded configuration until a valid update arrives.

The generated pipeline combines `database.alloy` for the selected databases
with `fleet-destinations.alloy`. It includes its own Loki and Prometheus writers
because Fleet pipelines are self-contained. Review query sampling and redaction
settings before uploading. Changes to `database.alloy` require regenerating and
updating the Fleet pipeline; a local file edit does not update Fleet automatically.

## Verify the result

Check the Alloy UI at <http://localhost:12345> (or port-forward its service for
Kubernetes). SQL Server components appear in the remote configuration graph when
enabled and disappear after a successful disabled update. Native components
remain in the local configuration graph.

```sh
curl -fsS http://localhost:12345/metrics | grep '^remotecfg_'
docker logs --since 5m bookstore-alloy 2>&1 | \
  grep -Ei 'remotecfg|sqlserver|error|warn'
```

Fleet should show the collector online and the expected pipeline assignment.
Expect `remotecfg_last_load_successful 1` after applying a valid update.
`remotecfg_load_failures_total` should stop increasing. The
`remotecfg_load_attempts_total` counter alone does not prove a successful load.
For `401`/`403`, check the Fleet instance ID and token scope; for missing
collectors, check the matchers and remote attribute. For SQL permission failures,
run `sqlserver/verify.sql` as the monitoring login.

With traffic running, verify new SQL Server metrics and logs in Database
Observability using `job="integrations/db-o11y"`, the RDS host as `instance`, and
the selected `database` label in logs. Disabling should stop new SQL Server
samples after collection and ingestion buffers drain.

## Return to local configuration

Use the same launcher command with `--alloy-config local`. For a running Compose
stack, force recreation of Alloy so it mounts the local config:

```sh
./scripts/swap-db compose --env-file sqlserver/compose/.env \
  --alloy-config local python both up -d --build --force-recreate alloy
```

For Kubernetes, render with `--alloy-config local`, apply the result, and restart
Alloy. Local mode does not enroll with Fleet and starts the SQL Server collectors
directly from the existing `database.alloy` template.
