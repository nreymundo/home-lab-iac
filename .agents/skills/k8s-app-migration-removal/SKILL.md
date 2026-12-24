---
name: k8s-app-migration-removal
description: >-
  Move, disable, or retire a Kubernetes application workload in this repo:
  relocate between categories, shift between cluster and external-proxy, or
  remove entirely. Covers pre/post inventory comparison, prune safety, state
  retention decisions, and phased rollout. Use when the user says "move app X",
  "retire app Y", "disable this workload", or "migrate from Kubernetes to
  Unraid". Do NOT use for infrastructure or node removal (PVE, VMs, hosts) —
  those are explicitly out of scope. Use k8s-app-onboarding for new apps and
  flux-kustomize-safety-check for routine edits.
---

# Kubernetes App Migration & Removal

Read the root `AGENTS.md`, `kubernetes/AGENTS.md`, `kubernetes/apps/AGENTS.md`,
and `kubernetes/apps/apps/AGENTS.md` first. Both `apps-storage` and
`apps-manifests` Flux Kustomizations use `prune: true` — removing a resource or
a parent `resources:` entry deletes its live object. Treat every removal as a
potential delete operation.

## Workflows

### Temporary disable

Never prune, remove, or comment out the inclusion. Use the supported
Git-managed controls instead: set `replicas: 0` on the workload (Deployment,
StatefulSet) or `suspend: true` on its CronJob, per sibling pattern. Keep the
full inventory intact — no direct mutation of live objects.

### Same-identity reparent (atomic)

Atomic only within the SAME Flux owner (same parent Kustomization). Capture the
pre-change inventory first (render the parent before editing), then add the
resource to the target and remove it from the source in the same commit, then
render the post-change inventory and compare: the structured identity set must
be identical between pre and post. Across different Flux owners, a separate
safe handoff is required — do not attempt an atomic move.

### Stateful move

Stop writers via Git (scale to zero / suspend) before touching data. Explicitly
transfer or restore data only if authorized, then verify at the target before
cutover. Retain source state unless explicit deletion approval is given.

### Retirement

Keep the leaf wired if it owns retained state — remove only the exclusive
workload references, not the whole app parent blindly. Retain all data unless
explicit deletion approval is given. Do not assume backups continue; verify the
actual backup jobs still run.

## Inventory comparison

Before and after any change, render both the apps and storage inventories and
compare the structured YAML document identities — api group, kind,
`metadata.namespace` (including absent), `metadata.name` — as prose, not raw
diff. Every unexpected addition or removal indicates a broken inclusion chain
or an unintended prune. Do not render to a removed leaf path — render the
parent that still includes the affected resources.

## Reference cleanup

For Authentik cleanup, follow the `authentik-oidc-app-change` skill — do not
duplicate its instructions here. Preserve shared references (Homepage cards,
Authentik groups/policies, DNS entries, middleware chains) that other apps
still use.

## Validation

Use `flux-kustomize-safety-check` for rendering, inclusion tracing, and schema
validation. Run file-scoped pre-commit hooks on all changed files. Report which
live checks were performed and which remain unperformed.

## References

- `kubernetes/AGENTS.md`, `kubernetes/apps/AGENTS.md`,
  `kubernetes/apps/apps/AGENTS.md`, `kubernetes/apps/storage/AGENTS.md`
- `flux-kustomize-safety-check` for inclusion and prune safety
- `authentik-oidc-app-change` for Authentik cleanup contract
- `kubernetes-storage-backup-change` for state retention decisions
- `cluster-bootstrap-restore` for PVC/CNPG restore procedures
- `REVIEW_GUIDELINES.md` for group naming and accepted design choices
