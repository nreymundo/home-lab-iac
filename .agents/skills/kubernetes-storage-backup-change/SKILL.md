---
name: kubernetes-storage-backup-change
description: >-
  Change storage or backup configuration for a Kubernetes workload: manually
  declared PVCs under apps/storage/, CNPG clusters and ScheduledBackups,
  Longhorn recurring-job labels, the storage/backup-policy component, or
  per-app backup CronJobs. Use when the user says "add a PVC", "change the
  database backup schedule", "enable Longhorn backups for this volume", "fix
  the CNPG backup target", or "add a backup job". Not for cluster-level
  restore — use cluster-bootstrap-restore for that.
---

# Kubernetes Storage & Backup Change

Read the root `AGENTS.md`, `kubernetes/AGENTS.md`, `kubernetes/apps/AGENTS.md`,
and `kubernetes/apps/storage/AGENTS.md` first. Storage is intentionally split:
manually declared PVCs live under `kubernetes/apps/storage/pvcs/<domain>/`,
while controller-managed storage (CNPG `Cluster.spec.storage`) stays with the
workload under `kubernetes/apps/apps/`.

## Storage type classification

Classify the storage before editing:

| Type | Location | Backup mechanism |
| --- | --- | --- |
| Manually declared PVC | `kubernetes/apps/storage/pvcs/<domain>/<app>-pvc.yaml` | Longhorn recurring-job labels placed directly on the PVC `metadata.labels`. |
| CNPG cluster | `kubernetes/apps/apps/<category>/<app>/cnpg-cluster.yaml` | barmanObjectStore to S3 + `ScheduledBackup` resource. |
| Embedded DB (e.g. SQLite) | File on a manually declared PVC | Longhorn volume backups cover the file. |
| App export backup | `backup-job.yaml` CronJob in the app dir | App-specific export to a backup target. |

## Manually declared PVCs

1. Create `<app>-pvc.yaml` under `kubernetes/apps/storage/pvcs/<domain>/`.
2. Wire it into that domain's parent `kustomization.yaml`.
3. Match the consuming chart. For app-template with `type: custom` use
   `spec.values.persistence.<name>.volumeSpec.persistentVolumeClaim.claimName`
   and verify the claim name and namespace against the catalog PVC.
4. Trace the domain through `kubernetes/apps/storage/production` to the
   `apps-storage` Flux Kustomization.

Do NOT add `ssa: IfNotPresent` to a new PVC. That annotation is a create-only
migration contract for existing-data scenarios, not a default. Treat removal of
a storage entry as a potential delete operation — both `apps-storage` and
`apps-manifests` prune.

## Longhorn backup labels

Longhorn recurring-job labels must land on the PVC that actually holds the
data. How they get there depends on who creates the claim:

- **Manually declared PVC** (under `kubernetes/apps/storage/pvcs/<domain>/`):
  place the labels directly on the PVC `metadata.labels`. No component or
  HelmRelease patch can label an existing manual claim — even one named
  `data`. Reference: `kubernetes/apps/storage/pvcs/media/sonarr-pvc.yaml`.
- **Chart-created claim** (app-template creates the PVC from HelmRelease
  values): the `storage/backup-policy` component
  (`kubernetes/components/storage/backup-policy/`) patches HelmRelease
  `spec.values.persistence.data.labels`. This only works when the chart
  creates the claim; it is a no-op for a `type: custom` persistence entry
  that references an external `claimName`.
- **CNPG cluster**: labels go on `Cluster.spec.inheritedMetadata.labels`,
  which the CNPG operator propagates to the PVCs it creates. The
  `storage/backup-policy` component also patches this path.

The label set is:

```yaml
recurring-job.longhorn.io/source: enabled
recurring-job.longhorn.io/backup-daily: enabled
recurring-job.longhorn.io/backup-weekly: enabled
```

The Sonarr manifests are the reference for a manual claim bound through
app-template: the HelmRelease uses `type: custom` under
`spec.values.persistence.data` with
`volumeSpec.persistentVolumeClaim.claimName: sonarr`, and the PVC lives in
`kubernetes/apps/storage/pvcs/media/sonarr-pvc.yaml` with the labels on its
own `metadata.labels`. Verify the actual namespace and name match between the
PVC and every consumer `claimName`. Do not copy the `ssa: IfNotPresent`
annotation from the Sonarr PVC — that is a create-only migration contract,
not a default.

Verify the actual Longhorn `RecurringJob` definitions in
`kubernetes/infrastructure/storage/longhorn/config/recurring-backup-jobs.yaml`
for current schedules and retention — do not assume fixed values.

## CNPG backup configuration

A CNPG `Cluster` with backup enabled needs:

1. `spec.backup.barmanObjectStore` with `destinationPath`, `endpointURL`, and
   `s3Credentials` referencing the shared `cnpg-backup-s3` Secret:
   ```yaml
   s3Credentials:
     accessKeyId:
       name: cnpg-backup-s3
       key: ACCESS_KEY_ID
     secretAccessKey:
       name: cnpg-backup-s3
       key: ACCESS_SECRET_KEY
     region:
       name: cnpg-backup-s3
       key: AWS_DEFAULT_REGION
   ```
2. A `ScheduledBackup` resource with a six-field `schedule` (seconds, minute,
   hour, day-of-month, month, day-of-week — e.g. `"0 0 0 * * 0"`),
   `backupOwnerReference: self`, `cluster.name`, and `method: barmanObjectStore`.
3. `spec.postgresql.parameters` with `wal_level: "replica"`, `archive_mode: "on"`,
   and `archive_timeout` for WAL archiving. Quote all parameter values.
4. `spec.backup.retentionPolicy` (sibling of `barmanObjectStore` under
   `spec.backup`, e.g. `"21d"`).

The `cnpg-backup-s3` Secret is owned by
`kubernetes/infrastructure/database/cloudnative-pg/install/cnpg-backup-s3.sops.yaml`
and must be replicated to the workload namespace. Verify the replica exists
before relying on it. `apps-manifests` does not depend directly on
`cnpg-install`; check the Cluster and ScheduledBackup independently.

The `serverName` field (separate from `destinationPath` inside
`barmanObjectStore`) identifies the backup archive. Changing it orphans
previous backups — treat it as an identity change requiring explicit migration
planning.

## Per-app backup CronJobs

Add a `backup-job.yaml` CronJob only when the app needs an export or filesystem
backup that volume snapshots or CNPG do not provide (e.g. Paperless document
export). Copy the hardened pattern from a sibling: non-root UID, dropped
capabilities, read-only root filesystem, namespace-scoped RBAC, and
`concurrencyPolicy: Forbid`.

## Storage safety

- Never remove a PVC or CNPG Cluster as a side effect of a workload change.
  Separate state removal into its own reviewed phase.
- Check the StorageClass reclaim policy before assuming a deleted PVC is
  recoverable.
- `ssa: IfNotPresent` does not prevent Flux from pruning a PVC removed from the
  rendered inventory.
- When changing a PVC that already has `ssa: IfNotPresent`, call out any
  required manual live step explicitly.

## Validation

```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/storage/pvcs/<domain> >/dev/null
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/apps/<category>/<app> >/dev/null
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/storage/production >/dev/null
scripts/kubeconform.sh
pre-commit run --files <changed-files>
```

For CNPG changes, verify the `Cluster` and `ScheduledBackup` render correctly
and the `cnpg-backup-s3` replica exists in the workload namespace. Rendering
does not prove backups are running — check live backup status separately.

## Recovery handoff

For restore procedures (PVC restore, CNPG PITR, full cluster rebuild), hand off
to `cluster-bootstrap-restore` and its authoritative runbook at
`docs/kubernetes-bootstrap.md`. Do not improvise recovery steps in this skill.

## Anti-patterns

- Adding `ssa: IfNotPresent` to a new PVC.
- Putting a manually declared PVC inside the app dir instead of
  `apps/storage/pvcs/<domain>/`.
- Changing the CNPG `serverName` without planning archive migration.
- Adding every backup mechanism by default — match the mechanism to the storage
  type.
- Treating a removed storage entry as non-destructive when `prune: true` is set.

## References

- `kubernetes/apps/storage/AGENTS.md`, `kubernetes/apps/AGENTS.md`
- `kubernetes/components/storage/backup-policy/kustomization.yaml`
- `kubernetes/infrastructure/storage/longhorn/config/recurring-backup-jobs.yaml`
- `kubernetes/infrastructure/database/cloudnative-pg/install/cnpg-backup-s3.sops.yaml`
- `cluster-bootstrap-restore` for recovery procedures
- `flux-kustomize-safety-check` for inclusion and prune safety
