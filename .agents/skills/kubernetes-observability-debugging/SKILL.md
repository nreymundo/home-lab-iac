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
