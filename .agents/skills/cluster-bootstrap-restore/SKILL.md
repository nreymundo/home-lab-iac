---
name: cluster-bootstrap-restore
description: >-
  Use the repository recovery runbook for fresh K3s and Flux bootstrap, registry
  pull failures during recovery, Longhorn PVC restores, and CloudNativePG restores
  or point-in-time recovery. Not for routine workload changes or reconciliation.
---

# Cluster Bootstrap & Restore

Read the [bootstrap runbook](../../../docs/kubernetes-bootstrap.md) and the
nearest `AGENTS.md` before planning commands. Use the runbook for procedures;
read current manifests for dependencies, storage classes, and backup settings.
Label each step as a Git change, a read-only live check, or a live mutation.
Confirm the target cluster and get explicit approval before mutations.

| Scenario | Start here |
| --- | --- |
| Fresh cluster or image pulls failing | [Registry bring-up](../../../docs/kubernetes-bootstrap.md#registry-embedded-peer-sharing-and-direct-upstream) and [K3s provisioning](../../../docs/k3s-provisioning.md). Select a real server from current inventory for node probes. |
| Fresh Flux install or partial rebuild | [Bootstrap Flux and sequence recovery](../../../docs/kubernetes-bootstrap.md#bootstrap-flux-and-sequence-recovery). A root reconcile is not a bootstrap command. |
| Missing, damaged, or partially restored files | [PVC restore options](../../../docs/kubernetes-bootstrap.md#pvc-restore-options). Choose full rebuild, temporary-volume copy, or claim replacement; check the actual storage class and reclaim policy. |
| Database restore or PITR | [CNPG restore options](../../../docs/kubernetes-bootstrap.md#cnpg-restore-options). Trace the original archive from the owning `Cluster`; recover into a new cluster and validate before cutover. |

## Recovery gates

- Before allowing Flux to reconcile during a full restore, suspend `apps-storage`
  and `apps-manifests` in Git. For Authentik database recovery, gate
  `authentik-install` separately. Do not remove entries from the production
  Kustomization to pause them: pruning can delete resources.
- Read actual `spec.dependsOn`, `wait`, and `healthChecks` in
  `kubernetes/clusters/production/ks/`. Filename order is not rollout order.
  Verify required backup access, storage binding, operators, and replicated
  Secrets before releasing consumers. Keep credentials out of output.
- Keep consumers stopped while replacing or copying data. Verify claims bind to
  restored volumes, not newly provisioned empty ones. Check restored database
  and file data before resuming traffic, and follow the runbook for any
  `ssa: IfNotPresent` migration annotation.
- Report the restore scenario, gates, recovery point, checks completed, and
  which live changes still require approval. Do not run reconciliation as a
  validation step.
