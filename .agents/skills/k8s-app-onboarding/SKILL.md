---
name: k8s-app-onboarding
description: >-
  Scaffold a new Kubernetes app or add a sidecar, database, or backup resource
  that changes an existing app's resource shape. Covers app-template, storage,
  ingress, and workload inclusion. Use flux-kustomize-safety-check for routine
  edits and authentik-oidc-app-change for identity changes. Not for cluster
  infrastructure services or external-proxy direct YAML.
---

# Kubernetes App Onboarding

This repo's workloads follow a dominant shape, with documented exceptions. Use
the closest working sibling and trace every inclusion boundary so a new app
reconciles cleanly through Flux without silently creating or deleting resources.

## When to use

- New deployable workload under `kubernetes/apps/apps/<category>/<app>/`.
- Adding a sidecar HelmRelease, CNPG cluster, or backup job to an existing app.
- Wiring the workload side of authentication as part of the scaffold; use
  `authentik-oidc-app-change` for the identity and ingress-auth contract.

Do not use for `kubernetes/infrastructure/` services or `external-proxy/`; those
have different contracts (see `kubernetes/infrastructure/AGENTS.md` and
`kubernetes/apps/apps/AGENTS.md`).

## Inputs to confirm before writing

Ask only what is not obvious from the request:

- app name (lowercase, DNS-safe)
- category: an existing dir under `kubernetes/apps/apps/` (e.g. `ai`, `media`,
  `utils`, `storage`, `automation`, `development`)
- image `repository` and `tag`, plus the upstream registry it comes from
  (docker.io, ghcr.io, lscr.io, quay.io, gitea). Pulls resolve through the K3s
  embedded registry peer cache, then direct
  upstream. `docker.io` images may need per-node Docker Hub auth, which is a
  manual post-Ansible step (see `docs/kubernetes-bootstrap.md`).
- port + health/readiness path
- persistence needs: none / existing shared PVC / new manually declared PVC /
  controller-managed (CNPG, Longhorn via spec)
- authentication: none, native OIDC, or Authentik forward-auth; use the
  Authentik skill to choose the mode before creating any credentials.
- DB-backed? (per-app CNPG `Cluster` in `cnpg-cluster.yaml`)
- DNS name (default `<app>.lan.${CLUSTER_DOMAIN}`)

## Reference shape

Clone the closest sibling by complexity. Two good references:

- HTTP app with CNPG and a manually declared PVC: `kubernetes/apps/apps/lifestyle/airtrail/`
  and `kubernetes/apps/storage/pvcs/lifestyle/airtrail-pvc.yaml`.
- ConfigMap-mounted Python, Valkey controller, and Headroom sidecar:
  `kubernetes/apps/apps/ai/litellm/`.

### Standard files

```
kubernetes/apps/apps/<category>/<app>/
  helmrelease.yaml        # apiVersion helm.toolkit.fluxcd.io/v2, chart: app-template
  kustomization.yaml      # components: bjw-s-defaults + ingress/traefik-base
  <app>-secrets.sops.yaml # SOPS-encrypted, never plaintext
  cnpg-cluster.yaml       # only if DB-backed (controller-managed storage stays here)
```

### HelmRelease and workload checklist

- For an image tracked by Renovate's comment-based manager, use
  `# renovate: datasource=docker depName=<image> registryUrl=<registry>` directly
  above the adjacent `repository:` and `tag:` pair. Check `renovate.json` for
  exceptions rather than assuming every image uses the same manager.
- For ingress, copy the complete hostname expression from a matching sibling.
  AirTrail, for example, uses `airtrail.lan.${CLUSTER_DOMAIN}`.
- `persistence.<name>` referencing the PVC `claimName` when a manually declared
  PVC is used.
- Probes (liveness/readiness/startup) — match the sibling's shape.

### `kustomization.yaml` template

The minimal template:

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
components:
  - ../../../../components/bjw-s-defaults
  - ../../../../components/ingress/traefik-base
resources:
  - helmrelease.yaml
```

Add to `resources:` based on what the app actually owns. Every workload-local
SOPS file the HelmRelease consumes via `secretKeyRef` / `envFrom` must be
listed here, as must every sidecar manifest. An Authentik SSO Secret is instead
listed under the Authentik install Kustomization and replicated to this
namespace. Cross-check against a real sibling's `kustomization.yaml` — typical
conditional entries:

- `- <app>-secrets.sops.yaml` — always, when the HelmRelease reads app secrets.
- Do not add a local `<app>-oidc-secrets.sops.yaml` for a native Authentik OIDC
  client; consume the replicated `<app>-sso-secret` instead. Add an app-local
  OIDC-named Secret only when the chosen sibling proves it is needed for
  app-owned or transformed values, and never copy the Authentik client keys.
- `- <app>-db-secrets.sops.yaml` — when DB-backed (consumed by CNPG or app).
- `- <app>-credentials.sops.yaml` — when the app needs provider API keys.
- `- cnpg-cluster.yaml` — **when DB-backed**; every DB-backed app in the repo
  includes this (omitting it leaves the `Cluster` unrendered and the app
  deploys without its database).
- `- backup-job.yaml` — when a per-app backup `CronJob` is wanted.

Add `storage/backup-policy` to `components:` only when Longhorn backup labels
are wanted and the workload owns its own PVC semantics.

## Storage split (do not get this wrong)

- Controller-managed storage (e.g. CNPG `Cluster.spec.storage`): stays in the
  app dir, e.g. `cnpg-cluster.yaml`.
- Manually declared PVC for the app: goes in
  `kubernetes/apps/storage/pvcs/<domain>/<app>-pvc.yaml`, named `<app>-pvc.yaml`,
  wired into that domain's parent `kustomization.yaml`. The HelmRelease
  references it by `claimName`.
- Do NOT add `ssa: IfNotPresent` to a new PVC. That annotation is a create-only
  migration contract, not a default (see
  `kubernetes/apps/storage/AGENTS.md`).

## Workload authentication wiring

Follow `authentik-oidc-app-change` for mode selection, provider and policy
wiring, and login verification. The workload consumes the native OIDC
`<app>-sso-secret` replica directly via `secretKeyRef` (or a projected Secret
for a runtime job); do not duplicate `CLIENT_ID` or `CLIENT_SECRET`. For
forward-auth only, reference the established middleware chain without
creating OIDC credentials. Use `kubernetes-sops-secret-lifecycle` for any
app-owned secrets.

### Runtime-reconciliation exception

This is an implementation exception, not a third authentication mechanism. Use
it only when the application exposes no declarative/idempotent config path and a
small workload-local Job/CronJob must reconcile state after the controller is
running. `kubernetes/apps/apps/nextcloud/oidc-reconcile-cronjob.yaml` is the
reference: it still consumes the replicated `nextcloud-sso-secret`, uses narrow
namespace RBAC, and is included by the app Kustomization. Document the reason,
retry/idempotency behavior, secret delivery, and exact owning resource; never
turn a runtime job into a substitute for the Git source of truth.

## Shared cluster contracts

- **Source catalog:** shared `HelmRepository` definitions are owned by
  `kubernetes/infrastructure/sources/` and referenced from `flux-system`. Search
  that catalog before adding a source; do not duplicate a repository in an app
  directory. App-template defaults come from the existing `bjw-s` source and
  `bjw-s-defaults` component.
- **NetworkPolicy:** there is no default app NetworkPolicy pattern in
  `kubernetes/apps/apps/`. Do not invent one in every new scaffold. Add a policy
  only for an explicit workload requirement, copying a close security/infrastructure
  sibling and including it in the correct Kustomization.
- **TLS:** standard app ingress uses the shared Traefik component and cluster
  behavior: HTTP redirects to `websecure`, TLS is enabled there, and Traefik's
  default TLSStore in
  `kubernetes/infrastructure/networking/traefik/config/tls-store.yaml` serves
  `wildcard-cluster-domain-tls`. Do not add per-app `tls` blocks or certificates
  unless the app has a documented certificate or hostname exception.
- **Backups:** no persistence means no app backup resource. For a CNPG-backed
  database, keep the `Cluster` local and follow the sibling's CNPG object-store
  backup/PITR configuration. For a Longhorn PVC, use the
  `storage/backup-policy` component only when the primary key is `persistence.data`;
  non-standard keys need explicit labels copied from a sibling. Add a per-app
  backup CronJob only when the app needs an export/filesystem backup that volume
  snapshots or CNPG do not provide. Do not add every backup mechanism by default.
- **Homepage:** the source of truth for cards is
  `kubernetes/apps/apps/utils/homepage/helmrelease.yaml` under
  `config.services`. Add or update the card, compare the complete card-name set
  before and after, and choose an icon per `kubernetes/apps/apps/AGENTS.md`.
  Do not add `gethomepage.dev/*` discovery annotations.

## Exceptional app shapes

- `kubernetes/apps/apps/external-proxy/` is direct YAML, not the normal
  app-template HelmRelease shape; do not scaffold it here.
- Category-level roots such as `immich`, `nextcloud`, and `paperless` can own
  sidecars, CNPG resources, export/backup Jobs, or runtime reconciliation. App
  variants such as `discord-presence/main` and `alternate` also need their local
  parent wiring checked.
- Multi-controller apps (for example a main service plus a database/search/
  browser sidecar) need separate services, probes, persistence mounts, and
  resource entries copied from a matching sibling rather than the minimal
  single-container template.

## Production inclusion and validation

- Add the app to `kubernetes/apps/production/kustomization.yaml`, which
  `apps-manifests` reconciles. Follow the actual parent chain for nested
  variants. A normal app does not need a new `ks/*.yaml` entry.
- For manual storage, include the claim in its PVC domain and trace that domain
  through `kubernetes/apps/storage/production` and `apps-storage`. Both the app
  and storage inventories prune; verify any intended removals or renames.
- Follow `flux-kustomize-safety-check` for rendering, inventory proof, schema
  validation, and file-scoped hooks. Include the app, production parent, storage
  domain and parent if applicable, and any changed Authentik or Traefik roots.
  Follow the SOPS skill's staging precautions before running hooks.

## Anti-patterns

- Adding an app directory without wiring the parent `kustomization.yaml` (file
  presence alone is not active state).
- Putting a manually declared PVC inside the app dir instead of
  `kubernetes/apps/storage/pvcs/<domain>/`.
- Committing plaintext Secrets or relying on a filename or hook result as
  proof of encryption. Follow the SOPS lifecycle skill.
- Forgetting the `# renovate: datasource=...` comment, which silently leaves the
  image tag untracked.
- Adding a `ks/*.yaml` ordering entry for a normal app (not needed).
- Forgetting the external-dns hostname or the central Homepage card.

## References

- `CONTRIBUTING.md` Kubernetes section (components, naming, Homepage)
- `kubernetes/apps/apps/AGENTS.md`, `kubernetes/apps/AGENTS.md`,
  `kubernetes/apps/storage/AGENTS.md`,
  `kubernetes/infrastructure/security/authentik/AGENTS.md`,
  `kubernetes/components/AGENTS.md`
- `renovate.json` `customManagers` (renovate comment contract)
