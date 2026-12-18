# Kubernetes Agent Notes

Read the repo root `AGENTS.md` first, then the nearest `AGENTS.md` under `clusters/production/`, `infrastructure/`, `apps/`, or `components/` before editing there.

## Source Of Truth Boundaries
- Edit hand-authored manifests, not generated `flux-system` bootstrap output.
- Trace active desired state from Flux `spec.path` through the `resources` and `components` in each `kustomization.yaml`. File presence alone does not make an object active.
- Shared Helm/OCI source definitions belong in `kubernetes/infrastructure/sources/` unless a child subtree documents a real exception.
- `*.sops.yaml` is the normal committed form for Kubernetes secrets in this repo.

## Editor Schema Metadata
- For new or materially modified custom-resource manifests, add a maintained `yaml-language-server` schema directive when one is available.
- Schema directives are editor-only aids; they do not replace repo validation (`kubectl kustomize` dry-run, kubeconform).
- Do not blanket-annotate manifests or pin static lists of remote schema URLs; omit the directive when no maintained schema exists.

## Kubernetes-Wide Anti-Patterns
- Do not use live reconciliation as validation. Use `kubectl --dry-run=client` or `flux get` first; `flux reconcile` is a live mutation requiring explicit approval.
- Do not scatter new source definitions, secrets, or app wiring outside the subtree that already owns them.

## Validation
```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone <path> >/dev/null
flux get all -A
flux get helmreleases -A
```

Render the actual Flux target as well as the leaf; render-only checks do not
test Flux decryption, substitutions, dependency readiness, or chart rendering.
The `flux get` commands are read-only live status checks, not offline validation.

- Treat `flux reconcile kustomization flux-system --with-source` as an intentional live reconciliation of committed state, not local validation.
