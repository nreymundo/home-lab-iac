---
name: k8s-external-proxy-change
description: >-
  Add, change, or remove an off-cluster backend exposed through
  kubernetes/apps/apps/external-proxy/ using direct YAML: selectorless Service,
  manual EndpointSlice, Ingress, external-dns hostname, and Traefik middleware.
  Use when the user says "expose the Unraid service in Kubernetes", "add an
  external backend to the cluster ingress", "point a cluster hostname at an
  off-cluster host", or "fix the external-proxy entry for X". Not for
  app-template HelmRelease workloads — use k8s-app-onboarding for those.
---

# Kubernetes External Proxy Change

Read the root `AGENTS.md`, `kubernetes/AGENTS.md`, and
`kubernetes/apps/apps/AGENTS.md` first. Off-cluster backends are exposed through
direct Service, EndpointSlice, and Ingress YAML — not app-template HelmReleases.

Two patterns exist in this repo:

- **Standalone entries** in `kubernetes/apps/apps/external-proxy/` — each file
  contains a Service, EndpointSlice, and Ingress in the `external-proxy`
  namespace, wired into that directory's `kustomization.yaml`.
- **App-local entries** such as `kubernetes/apps/apps/media/plex/unraid-backend.yaml`
  and `kubernetes/apps/apps/media/jellyfin/unraid-backend.yaml` — the same
  three-resource pattern but colocated with the app in its own namespace and
  wired into the app's `kustomization.yaml`.

Both patterns are owned by the `apps-manifests` Flux Kustomization. Check which
pattern the closest sibling uses before adding a new entry.

## When to use

- Add a new off-cluster backend (Unraid host service, Proxmox host, VM, etc.).
- Change the backend IP, port, hostname, or middleware of an existing entry.
- Remove an external-proxy entry when the backend moves into the cluster or is
  retired.

## Anatomy of an entry

Each entry contains three resources in a single YAML document stream: a
selectorless Service, a manual EndpointSlice, and an Ingress. Copy the complete
structure from the closest sibling — do not construct from memory.

Key fields to copy exactly from a sibling:

- **Service**: no `selector:` field. The EndpointSlice manually provides the
  backend addresses.
- **EndpointSlice**: the `kubernetes.io/service-name` label must match the
  Service name exactly. The `endpointslice.kubernetes.io/managed-by: fluxcd.io`
  label tells the endpoint controller not to overwrite it. Backend IPs use
  Flux post-build substitution variables sourced from
  `kubernetes/clusters/production/identity/cluster-identity.sops.yaml`.
- **Ingress hostname**: copy the complete hostname expression from a matching
  sibling. Hostnames are app-specific (e.g. `todo.${CLUSTER_DOMAIN}`,
  `code.${CLUSTER_DOMAIN}`, `plex.${CLUSTER_DOMAIN}`) — never infer or guess
  the DNS label. Check that the hostname does not collide with an existing
  Ingress anywhere in the cluster.
- **Middleware**: copy the complete middleware chain from a sibling. Common
  chains include `traefik-default-chain@kubernetescrd`,
  `traefik-lan-allowlist@kubernetescrd`, and app-specific chains defined as
  Middleware resources in the same file.
- **DNS**: the `external-dns.kubernetes.io/hostname` annotation must match the
  Ingress `host:` exactly.

## Sibling references

- **Vikunja** (`kubernetes/apps/apps/external-proxy/vikunja.yaml`): simple
  single-backend proxy to Unraid with default chain. Good minimal reference for
  standalone entries.
- **T3 Code** (`kubernetes/apps/apps/external-proxy/t3code.yaml`): adds a custom
  Middleware resource for `X-Forwarded-Proto` header and uses the LAN allowlist
  chain. Reference for apps needing custom headers or restricted access.
- **Plex** (`kubernetes/apps/apps/media/plex/unraid-backend.yaml`) and
  **Jellyfin** (`kubernetes/apps/apps/media/jellyfin/unraid-backend.yaml`):
  app-local pattern — same three resources but in the app's own namespace and
  Kustomization.

## Adding a new entry

1. Choose the backend IP substitution variable from
   `kubernetes/clusters/production/identity/cluster-identity.sops.yaml` or add
   a new one there if needed.
2. Decide the pattern: standalone in `external-proxy/` or app-local alongside
   the app. Copy the closest sibling's pattern.
3. Create the YAML file with the Service, EndpointSlice, and Ingress copied
   from that sibling.
4. Add the file to the owning `kustomization.yaml` (either
   `kubernetes/apps/apps/external-proxy/kustomization.yaml` or the app's own).
5. If the app needs a custom middleware, define it as a Middleware resource in
   the same file and reference it in the Ingress annotation.
6. Verify the chosen hostname does not duplicate an existing Ingress host
   anywhere in the cluster.

## Removing an entry

1. Remove the file from its owning `kustomization.yaml`.
2. Delete the YAML file.
3. Verify the rendered inventory no longer contains the Service, EndpointSlice,
   and Ingress. The `apps-manifests` Kustomization prunes removed resources.

## Validation

```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/apps/external-proxy >/dev/null
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/production >/dev/null
scripts/kubeconform.sh
pre-commit run --files <changed-files>
```

Verify the rendered output contains the expected Service, EndpointSlice, and
Ingress with correct names, namespaces, and substitution variables. Rendering
does not prove the backend is reachable — that requires a live check.

## Anti-patterns

- Adding a `selector:` to the Service (it must be selectorless).
- Omitting the `endpointslice.kubernetes.io/managed-by: fluxcd.io` label.
- Mismatching the EndpointSlice `kubernetes.io/service-name` label and the
  Service name.
- Inferring or guessing the hostname pattern instead of copying a sibling.
- Creating a duplicate hostname that collides with an existing Ingress.
- Forgetting to add the file to the owning `kustomization.yaml`.
- Building the YAML from memory instead of copying a complete sibling.

## References

- `kubernetes/apps/apps/AGENTS.md` (direct-YAML exception note)
- `kubernetes/apps/apps/external-proxy/vikunja.yaml` (minimal standalone sibling)
- `kubernetes/apps/apps/external-proxy/t3code.yaml` (middleware standalone sibling)
- `kubernetes/apps/apps/media/plex/unraid-backend.yaml` (app-local sibling)
- `flux-kustomize-safety-check` for inclusion and rendering
- `kubernetes/clusters/production/identity/cluster-identity.sops.yaml` for
  substitution variables
