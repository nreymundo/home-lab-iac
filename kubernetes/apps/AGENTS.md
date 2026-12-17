# Kubernetes Apps Agent Notes

Read the repo root `AGENTS.md` and `kubernetes/AGENTS.md` first. This file only covers workload-layer composition rules.

## What This Subtree Owns
- `kubernetes/apps/` owns workload overlays, deployable applications, and manually declared PVC manifests that support those workloads.
- `apps/apps/` holds workload manifests. `apps/storage/` holds PVC catalogs and storage overlays.

## Source Of Truth Boundaries
- Workload membership is controlled by the relevant parent `kustomization.yaml`, not by file presence alone.
- Most app-level secrets should stay SOPS-encrypted and colocated with the app or storage object that consumes them.
- Controller-managed storage such as `CNPG Cluster.spec.storage` stays with the workload. `kubernetes/apps/apps/storage/` is a workload category, not the PVC catalog.
- In `clusters/production/ks/`, `90-storage.yaml` reconciles `apps/storage/production` as `apps-storage` (depends on identity and Longhorn config). `91-apps.yaml` reconciles `apps/production` as `apps-manifests` (depends on identity, app storage, and Traefik config). These gates do not guarantee CNPG, Authentik, replicated credentials, or device-plugin readiness.
- Both Flux Kustomizations use `prune: true`; removing an inclusion can delete its rendered resources.

## Local Anti-Patterns
- Do not add an app directory without wiring it into the relevant parent `kustomization.yaml`.
- Do not put manually declared PVC catalogs beside workload manifests when `apps/storage/` already owns that persistence layer.
- See `apps/apps/AGENTS.md` for workload rules and `apps/storage/AGENTS.md` for persistence rules.

## Validation
```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone kubernetes/apps/production >/dev/null
kubectl kustomize --load-restrictor=LoadRestrictionsNone kubernetes/apps/storage/production >/dev/null
```

- For app changes that use manually declared PVCs, verify both the workload manifest path and the storage inclusion path before claiming the change is complete.
