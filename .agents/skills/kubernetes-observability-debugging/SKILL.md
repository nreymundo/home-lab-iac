---
name: kubernetes-observability-debugging
description: >-
  Debug and configure this repo's centralized observability stack under
  `kubernetes/infrastructure/observability/` — kube-prometheus-stack
  (Prometheus + Grafana), Loki, Tempo, Alloy, Alloy-syslog,
  OpenTelemetry Collector, and metrics-server. Use when the user says
  "Grafana datasource is missing/broken", "Loki/Tempo logs/traces not flowing",
  "Prometheus target down", "ServiceMonitor not scraped", "Alloy/OTel pipeline
  failing", or "Grafana provisioning reset/lost". Especially relevant for
  Grafana datasource UID stability, startup provisioning, and signal routing
  through the collectors and backends. Not for app-level logging questions,
  alerts outside this stack, or general workload onboarding.
---

# Kubernetes Observability Debugging

Trace each signal independently. For OTLP input, the OpenTelemetry Collector
exports traces to Tempo, logs to Loki, and metrics to Prometheus. Alloy also
collects signals; follow its configured destinations. Grafana queries the
backends and can link traces to Loki logs; it is not an ingestion hop.

## When to use

- Grafana datasource missing, duplicated, or wrong UID.
- Logs/traces/metrics not flowing through the central pipeline.
- ServiceMonitor / PodMonitor not scraped by Prometheus.
- OTel Collector or Alloy pipeline errors.
- Grafana resources (dashboards, datasources) disappeared after a restart.
- Reset or re-shape Grafana provisioning.

Do not use for app-specific log volume questions, alert authoring outside this
stack, or workload onboarding.

## Stack layout

```
kubernetes/infrastructure/observability/
  kube-prometheus-stack/install/   # Prometheus, Alertmanager, Grafana, operator
  loki/install/                    # log storage + gateway
  tempo/install/                   # trace storage
  alloy/install/                   # log/metric collection
  alloy-syslog/install/            # syslog ingestion
  opentelemetry-collector/install/ # centralized OTel ingestion
  metrics-server/install/          # kube resource metrics
```

Kube-prometheus-stack also has a separate `config/` Kustomization. Follow
the relevant Flux `spec.path`; the infrastructure root does not aggregate
the observability install and config trees.

## High-signal debugging sequence

1. **Direction first**: identify which leg is broken — collection (Alloy/OTel),
   storage (Loki/Tempo/Prometheus), or visualization (Grafana).
2. **Collection**:
   - `kubectl -n observability get pods -l app.kubernetes.io/name=alloy`
   - `kubectl -n observability logs <alloy-pod>`
   - OTel: `kubectl -n observability get pods -l app.kubernetes.io/name=opentelemetry-collector`
     and check the collector's telemetry/exporter logs.
3. **Storage**:
   - Loki: `kubectl -n observability get pods -l app.kubernetes.io/name=loki`;
     verify the gateway and backend pods are ready.
   - Tempo: same pattern; trace ingestion depends on OTel exporter config.
   - Prometheus: `kubectl get prometheus,podmonitor,servicemonitor -A`
     (cluster-wide; these CRs may live in any namespace).
4. **Visualization**: check the owning Grafana provisioning configuration below.
5. **End-to-end**: confirm a known-good query for the affected signal returns
   data in Grafana before declaring that path healthy.

## Grafana provisioning

Read `grafana.sidecar` and `grafana.additionalDataSources` in the
kube-prometheus-stack install HelmRelease before changing provisioning:

- Preserve existing datasource **UIDs**; dashboards and cross-datasource links
  such as Tempo's `tracesToLogsV2` reference them rather than display names.
- Prefer **provision at startup** over imperative creation so a Grafana restart
  returns to a known state. If a datasource keeps "disappearing", it is usually
  a provisioning-vs-runtime conflict.
- Keep Tempo and Loki provisioning **decoupled** so a failure in one does not
  block the other.
- Compare the collector's exporter with the backend's ingestion endpoint and
  the Grafana datasource with its query endpoint; the protocols and ports can
  differ even when the service name is identical.

## Alerts in the stack

Alert rules come from two places:

1. **Stack rules**: `additionalPrometheusRulesMap` in the kube-prometheus-stack
   install `helmrelease.yaml` (for example the `memory-failover` group), plus
   the chart's default rules (`defaultRules.disabled` lists opt-outs).
2. **App rules**: `PrometheusRule` resources that live in the app's own
   namespace (for example `kubernetes/apps/apps/utils/photon/prometheusrule.yaml`
   in `utils`) and are selected by the `release: observability-kube-prometheus-stack`
   label, not by living under the observability tree.

When debugging alerting:

1. Find the owning rule group — check both the install HelmRelease values and
   `kubectl get prometheusrule -A` for app-namespace rules.
2. Verify the rule's `expr` references metrics that actually exist — a rule
   querying a non-existent metric fires never or always. Note that expressions
   may reference recording rules from the chart defaults (for example
   `namespace_memory:kube_pod_container_resource_requests:sum`).
3. Check the effective Alertmanager configuration if one is configured — the
   stack deploys Alertmanager via `alertmanager.alertmanagerSpec`, but routing,
   inhibition, and silence behavior depends on the actual Alertmanager config,
   which may be chart defaults when no `AlertmanagerConfig` resources exist.
4. Alerts route through the kube-prometheus-stack Alertmanager, not through
   Alloy or OTel Collector. Do not look for alert pipelines in the collector
   config.

## Transformations

Raw signals are transformed at two layers before storage or alerting:

1. **Prometheus rules**: `PrometheusRule` `spec.groups[].rules[]` entries use
   either a `record` field (recording rule, creates a derived metric) or an
   `alert` field (alerting rule). The repo's own rules (stack
   `additionalPrometheusRulesMap`, app rules like photon) are alerting rules;
   derived metrics they reference come from the chart's default recording
   rules. Check scrape config `metricRelabelings` and `relabelings` in the
   Prometheus or Alloy config for dropped or renamed metrics.
2. **OTel Collector processors**: the collector's pipelines apply
   `resource/common` (upserts `deployment.environment.name` and
   `k8s.cluster.name`), `transform/metric_cardinality` (OTTL `delete_key`
   statements dropping `session.id`, `message.id`, `request.id`, `trace.id`,
   `span.id` from metric datapoints), and `deltatocumulative` before export.
   Metrics export to Prometheus's OTLP endpoint, logs to the Loki gateway
   `/otlp` path, traces to Tempo on 4317 — each pipeline has its own processor
   chain, so a transformation may affect one signal but not another.

Trace the transformation chain from raw signal to displayed value before
concluding the source data is wrong.

## Dashboard datasource references

Dashboards are ConfigMaps labeled `grafana_dashboard: "1"` under
`kube-prometheus-stack/config/`, loaded by the Grafana sidecar
(`sidecar.dashboards.enabled`). Two reference styles coexist — do not conflate
them:

- **Literal stable UIDs**: datasources provisioned via `additionalDataSources`
  in the install HelmRelease use literal UIDs (`loki`, `tempo`), and
  cross-datasource links reference them directly — Tempo's `tracesToLogsV2`
  uses `datasourceUid: loki`. Preserve these UIDs; dashboards and links
  reference them rather than display names.
- **Dashboard template variable**: panels in dashboards such as
  `grafana-dashboard-k8s-views-global.yaml` use `"uid": "$${datasource}"`.
  The `$$` is a Flux post-build substitution escape, so the ConfigMap contains
  the literal `${datasource}`, which Grafana resolves against the dashboard's
  own `templating` variable named `datasource` (type `datasource`). This is
  not a provisioning-time placeholder. When editing dashboard JSON, keep the
  `$${datasource}` escape intact and keep the templating variable definition
  in sync — renaming the variable or hardcoding a UID in its place breaks
  every panel that uses it.

A dashboard that renders in one environment but shows "datasource not found"
in another usually has a mismatched templating variable or a changed literal
UID, not a missing datasource.

## Validation

Use `flux-kustomize-safety-check` for the affected install/config roots and
their parent paths. Check live status separately, using the intended context
and avoiding sensitive log payloads:

```bash
kubectl -n observability get pods
kubectl get prometheus,servicemonitor,podmonitor -A
flux get helmreleases -A | grep -E 'loki|tempo|alloy|kube-prometheus|opentelemetry'
```

## Anti-patterns

- Changing a datasource `uid` without auditing dashboard references.
- Imperatively creating datasources that the provisioning layer will then
  conflict with on next restart.
- Treating an OTel or Alloy config change as local — verify the downstream
  storage and Grafana datasource still match.
- Using a live mutation to test an issue that local rendering or read-only
  status can explain.

## References

- `kubernetes/infrastructure/AGENTS.md`, `kubernetes/AGENTS.md`
- `kubernetes/infrastructure/observability/*/install/`
- `kubernetes/clusters/production/ks/` (reconciliation order)
