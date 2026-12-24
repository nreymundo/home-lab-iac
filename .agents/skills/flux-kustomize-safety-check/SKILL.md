---
name: flux-kustomize-safety-check
description: >-
  Validate and safely change this repository's Kubernetes desired state when
  manifests are not deploying or a Flux/Kustomize inclusion problem is
  suspected. Use for HelmRelease, Ingress, PVC, or CronJob edits; Kustomize
  render and schema checks; Flux spec.path, ordering, dependsOn, source-catalog,
  prune, and parent-kustomization questions; or when committed manifests do not
  appear in the cluster. Do NOT use for new-app onboarding, observability
  incidents, or cluster/PVC/database restore workflows; those belong to
  k8s-app-onboarding, kubernetes-observability-debugging, and
  cluster-bootstrap-restore respectively.
---

# Flux & Kustomize Safety Check

Trace each hand-authored manifest to the Flux `Kustomization` that reconciles
it. Committing the file alone is insufficient. Its local Kustomization parents
must render the resource, and a Flux `spec.path` target must reach it.

## When to use

- A Kubernetes manifest is committed but is not deploying or is missing from a
  rendered inventory.
- Editing an existing `HelmRelease`, `Ingress`, `PVC`, or `CronJob`.
- Changing a Kustomize resource/component, a parent `kustomization.yaml`, or a
  Flux Kustomization ordering/inclusion entry.
- Checking whether a service is included by Flux, whether its chart source is
  available, or whether a prune/PVC change is safe.
- Validating a narrow Kubernetes desired-state change before any live action.

## Do not use

- Do not use this as the primary workflow for onboarding a new application;
  use `k8s-app-onboarding`.
- Do not use it to diagnose centralized Grafana, Loki, Tempo, Alloy, OTel, or
  Prometheus incidents; use `kubernetes-observability-debugging`.
- Do not use it for a fresh-cluster bootstrap, PVC restore, or CNPG restore;
  use `cluster-bootstrap-restore` and its authoritative runbook.
- Do not turn a desired-state check into an imperative live repair.

## Source-of-truth and ownership pass

1. Read the repository `AGENTS.md`, then walk from every changed path toward the
   repository root and read each applicable nearest `AGENTS.md`. For Kubernetes
   work this normally includes `kubernetes/AGENTS.md` and, when relevant,
   `apps/`, `apps/storage/`, `infrastructure/`, `components/`, or
   `clusters/production/` guidance. Record which file owns the edit before
   changing it.
2. Treat hand-authored manifests and Kustomizations as source of truth. Never
   hand-edit generated Flux bootstrap output such as
   `kubernetes/clusters/production/flux-system/gotk-components.yaml` or
   `gotk-sync.yaml`; redirect routine changes to the owning manifest or
   `clusters/production/ks/` entry.
3. If a shared Kustomize component changes, search all consumers before editing
   and render representative consumers. Relative component paths are part of
   the contract, so a component change is not local merely because one file was
   changed.

## Trace the complete inclusion chain

Start with the changed object and document the chain, rather than assuming its
directory is active:

1. Find the nearest Kustomize `kustomization.yaml`. Follow every `resources:`
   and `components:` entry upward through its parent Kustomizations until the
   workload, storage domain, infrastructure aggregate, or cluster aggregate is
   reached. Check both sides of the app/storage split: workload manifests live
   under `kubernetes/apps/apps/`, while manually declared PVC catalogs live
   under `kubernetes/apps/storage/`.
2. For infrastructure changes, check the service's `install/` and `config/`
   Kustomizations and the shared catalog under
   `kubernetes/infrastructure/sources/`. Follow the HelmRelease's actual
   reference: `spec.chart.spec.sourceRef` for a chart source (including
   `HelmRepository` resources with `spec.type: oci`), or `spec.chartRef`
   for a direct chart reference. Do not duplicate a source the catalog owns.
3. Trace the parent production aggregators. Typical roots include
   `kubernetes/apps/production`, `kubernetes/apps/storage/production`,
   `kubernetes/infrastructure`, and the production cluster ordering layer, but
   follow the actual parent chain rather than assuming every path exists.
4. Inspect `kubernetes/clusters/production/ks/kustomization.yaml` and every
   relevant numbered `ks/*.yaml`. For each Flux `Kustomization`, record its
   `metadata.name`, `spec.path`, `spec.prune`, and `spec.dependsOn`. Numbered
   filenames communicate intended human ordering; `spec.dependsOn` is the
   authoritative reconciliation dependency graph. A wrong `spec.path`, missing
   `ks/kustomization.yaml` entry, or failed dependency means a valid leaf
   manifest still will not become active.

## Resource-specific safety checks

- **HelmRelease:** verify namespace, chart name/version, the complete
  `sourceRef` (kind, name, and namespace), values files/config references,
  referenced Secrets/ConfigMaps, and that all those inputs are rendered by the
  same or an intentionally earlier Flux path.
- **Ingress:** verify the backend Service and port, hostname expression, TLS
  and middleware references, namespace ownership, and inclusion of the parent
  Kustomization. Copy the complete matching sibling expression for
  parameterized hostnames; do not infer variable placement from a rendered
  hostname.
- **PVC:** identify whether the claim is manually cataloged under
  `apps/storage/` or controller-managed by a workload such as CNPG. Check the
  exact claim name used by consumers, storage class, access mode, size, and
  backup/retention contract. Treat a removed storage entry as destructive even
  when the workload file is unchanged.
- **CronJob:** verify schedule, namespace, service account, image, command,
  Secret/ConfigMap references, and inclusion in the rendered parent. Ensure a
  cleanup or rename is intentional rather than a prune side effect.

## Prune, PVC, and generated-boundary risks

Both `apps-storage` and `apps-manifests` use `prune: true`. Removing a resource
or a parent `resources:` entry can therefore delete its live object. Before
removing or renaming anything, identify the Flux owner, rendered object name,
and whether a PVC or dependent workload will be orphaned, recreated, or pointed
at empty storage. Read the closer storage `AGENTS.md`; `ssa: IfNotPresent` is a
create-only migration contract, not a default for new PVCs.

If a requested change appears to require editing `flux-system/` generated
output, stop and locate the hand-maintained `ks/` or source manifest that owns
the behavior. Do not hide a source, ordering, or path fix in generated
bootstrap content.

## Static validation (no cluster required)

Render the changed leaf first, then every relevant parent Kustomization discovered
in the inclusion trace. Use the load restrictor when a component or referenced
file is outside the Kustomization root:

```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone <changed-leaf-path> >/dev/null
kubectl kustomize --load-restrictor=LoadRestrictionsNone <parent-path> >/dev/null
```

Render the actual workload, storage, infrastructure, and ordering parents
found above as applicable. Inspect the rendered inventory for the expected
group/kind, namespace, and name (or expected absence for a removal); a
successful render alone does not prove inclusion. Do not dump Secret values.
Then run the repository's rendered schema check and applicable file hooks:

```bash
scripts/kubeconform.sh
pre-commit run --files <changed-file> [<additional-changed-file>...]
```

`scripts/kubeconform.sh` renders tracked Kustomizations and skips missing
schemas. Static rendering does not prove Flux substitution or decryption,
dependency readiness, or chart rendering. Hooks can rewrite files or stage
SOPS inputs; use the SOPS lifecycle skill when encrypted manifests are involved.

## Literal placeholders and substitution

Flux post-build substitution replaces `${VAR}` placeholders from ConfigMaps and
Secrets in `flux-system`. When editing manifests:

- Copy the complete `${VAR}` expression from a matching sibling. Do not infer
  variable names or placement from a rendered hostname.
- Trace the actual `postBuild.substituteFrom` on each Flux Kustomization in
  `kubernetes/clusters/production/ks/*.yaml`. Not every Kustomization opts in —
  some (for example `00-cluster-identity`, `80-nfd-install`, `83-gpu-plugin-install`)
  have no `postBuild` block, so `${VAR}` placeholders in their paths are never
  substituted. Verify the substitution source exists in
  `kubernetes/clusters/production/identity/cluster-identity.sops.yaml` or the
  relevant ConfigMap/Secret.
- Literal `$${VAR}` (double dollar) escapes substitution and renders as
  `${VAR}`. Use it when the literal string is intended.
- Rendering with `kubectl kustomize` does not perform Flux substitution —
  unresolved `${VAR}` placeholders in render output are normal, not an error.

## Pre/post resource identity

Before and after a change, render the affected parents and compare resource
identity as structured data, not text. Parse each rendered YAML document and
extract its full identity tuple: the API group taken from `apiVersion`, the
`kind`, `metadata.namespace` (recorded as absent when the field is unset), and
`metadata.name`. Compare the complete tuple sets per Flux owner before and
after the edit; line-based text filtering loses document boundaries and
identity fields, so do not rely on it for this comparison. Do not read or
compare Secret contents, and note that identity comparison does not detect
`spec` changes — review spec differences separately. Verify that only the
intended resources were added, removed, or modified. Unexpected differences
indicate a broken inclusion chain, an unintended prune, or a naming collision.
Pay special attention to resources with `prune: true` parents — a removed entry
deletes the live object.

## Targeted chart validation

For HelmRelease changes, rendering the Kustomization does not render the Helm
chart. Where feasible, render the actual matching chart to validate chart-level
changes:

1. Identify the chart source from `spec.chart.spec.sourceRef` or `spec.chartRef`.
2. Check the chart version against the source catalog in
   `kubernetes/infrastructure/sources/`.
3. Render the chart with the HelmRelease's effective values — the values that
   remain after applying the Kustomize components in the inclusion chain and
   resolving the HelmRelease's `valuesFrom` ConfigMap/Secret references —
   using safe substitute values for Secret-sourced keys instead of real secret
   material (for example via `helm template`), to catch values-schema or
   template errors that Kustomize rendering cannot see.
4. State the limitations of the render: it does not prove Flux post-build
   substitution, SOPS decryption, dependency readiness, or live cluster state.

## Failure triage

When a committed manifest does not appear in the cluster, classify the failure:

| Symptom | Likely cause | Check |
| --- | --- | --- |
| Resource missing from render | Not in any `kustomization.yaml` `resources:` | Trace leaf-to-parent inclusion chain. |
| Render succeeds but resource absent in cluster | Wrong Flux `spec.path` or missing `ks/` entry | Check `kubernetes/clusters/production/ks/kustomization.yaml`. |
| HelmRelease exists but not Ready | Chart source unavailable, values error, or dependency not met | `flux get helmreleases -A`; check `spec.dependsOn`. |
| Resource was deleted unexpectedly | Removed from a `prune: true` parent | Check Git history for the removal commit. |

## Read-only live validation

With an intended, reachable Kubernetes context, optionally pipe the parent
render to `kubectl apply --dry-run=client -f -`. It does not persist objects
but may need API discovery; keep it separate from offline checks. Never pass
decrypted Secret data into the dry run.

For an existing deployment that is not appearing, read live status without
mutating it:

```bash
flux get kustomizations
flux get helmreleases -A
```

Use those results to distinguish an unrendered object, wrong `spec.path`, failed
dependency, unavailable chart source, schema failure, and a pruned object. Do
not claim a Git-only fix is confirmed when live access is unavailable.

## Explicit live-action boundary

`flux reconcile kustomization flux-system --with-source` is an intentional live
mutation, not a validation command. Never run it automatically as part of this
skill. It may be offered only after the user explicitly approves that exact live
reconciliation and its expected rollout; otherwise leave it out and report the
read-only results.

## Expected report

Return the nearest `AGENTS.md` owner, the leaf-to-parent Kustomize/component
chain, the Flux `spec.path` and `dependsOn` chain, source-catalog references,
prune/PVC risks, rendered paths checked, and any validation failures. Clearly
separate read-only checks from the explicitly approved live reconciliation.

## References

- `AGENTS.md`, `kubernetes/AGENTS.md`
- `kubernetes/apps/AGENTS.md`, `kubernetes/infrastructure/AGENTS.md`,
  `kubernetes/components/AGENTS.md`, and the closest child `AGENTS.md`
- `kubernetes/clusters/production/AGENTS.md`
- `k8s-app-onboarding`, `kubernetes-observability-debugging`, and
  `cluster-bootstrap-restore` for their owned workflows
- `CONTRIBUTING.md` Kubernetes validation section
