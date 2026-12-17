# Kubernetes Components Agent Notes

Read the repo root `AGENTS.md` and `kubernetes/AGENTS.md` first. This file only covers shared-component rules.

## What This Subtree Owns
- `kubernetes/components/` holds reusable Kustomize building blocks shared by multiple workloads or infrastructure manifests.
- Components are shared inputs, not complete applications or service roots.

## Source Of Truth Boundaries
- A component should own only the reusable fragment it was created for: defaults, shared ingress, shared storage policy, or shared scripts/config.

## Local Anti-Patterns
- Do not add app-specific business logic to a shared component.
- Preserve relative component paths. Downstream kustomizations reference them directly.
- Do not hide breaking changes inside a shared default layer without calling out the blast radius explicitly.

## Validation
- Before editing a shared component, inspect its downstream references in workload and infrastructure manifests.
- Render representative consumers and their production aggregator using `kubectl kustomize --load-restrictor=LoadRestrictionsNone <consumer-path>`; relative component paths can reach outside the consumer root.

## Notes
- All current active consumers live under `kubernetes/apps/apps/`; search workload and infrastructure manifests before assuming a component has no wider impact.
