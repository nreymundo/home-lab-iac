# Kubernetes App Storage Agent Notes

Read the repo root `AGENTS.md`, `kubernetes/AGENTS.md`, and `kubernetes/apps/AGENTS.md` first. This file only covers workload-persistence rules.

## What This Subtree Owns
- `kubernetes/apps/storage/` owns manually declared workload PVC catalogs and storage overlays.
- Group PVCs by workload domain. Keep storage manifests in their existing catalog and controller-managed storage with its workload in `kubernetes/apps/apps/`.

## Source Of Truth Boundaries
- Make the consuming workload clear in PVC names and filenames. The usual filename is `<app>-pvc.yaml`.
- Verify each PVC's `metadata.name` and namespace against every consuming workload `claimName`; filenames are not the binding contract.
- `kustomize.toolkit.fluxcd.io/ssa: IfNotPresent` tells Flux to create a missing PVC and skip updates to an existing one.
- Follow the domain catalog through `apps/storage/production` to `apps-storage`. Check the StorageClass reclaim policy and actual Longhorn recurring-job labels before assuming a claim is recoverable; see the [bootstrap runbook](../../../docs/kubernetes-bootstrap.md#pvc-restore-options).

## Local Anti-Patterns
- Do not add `ssa: IfNotPresent` to new PVCs unless you intentionally want create-only behavior for an existing-data or migration scenario.

## Validation
```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone kubernetes/apps/storage/pvcs/<domain> >/dev/null
```

- When changing app persistence, inspect both this subtree and the workload subtree; they are intentionally split.
- When changing a PVC that already has `ssa: IfNotPresent`, call out any required manual live step explicitly instead of presenting the Git change as self-sufficient.
- `ssa: IfNotPresent` does not prevent Flux pruning a PVC removed from the rendered inventory; treat removal from a storage Kustomization as a possible delete operation.
