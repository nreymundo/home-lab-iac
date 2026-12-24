---
name: llama-swap-model-change
description: >-
  Add, change, or remove a model backend in the llama-swap configuration under
  kubernetes/apps/apps/ai/llama-swap/. Covers model artifacts, backend images,
  version pins, group membership, preload hooks, TTL/residency, concurrency,
  configMapGenerator mounts, NetworkPolicy clients, and the LiteLLM handoff.
  Use when the user says "add a model to llama-swap", "change the GPU backend
  image", "adjust model groups or preload", or "fix a llama-swap backend".
  Not for LiteLLM proxy config — use litellm-config-change for that.
---

# llama-swap Model Change

Read the root `AGENTS.md`, `kubernetes/AGENTS.md`, and
`kubernetes/apps/apps/AGENTS.md` first. llama-swap manages on-demand GPU
backends: it starts backend pods via `kubeswap` or the `gufo.py` launch
wrapper when a model is requested and stops them after a TTL. The proxy
itself is lightweight; the actual inference runs in separately launched
backend pods in the `ai-backends` namespace.

## Source files

| File | Role |
| --- | --- |
| `config.yaml` | Model definitions, groups, macros, hooks, global settings. |
| `helmrelease.yaml` | Proxy deployment; image pin, probes, ConfigMap mount. |
| `ingress.yaml` | Ingress resource for the proxy hostname with Traefik middleware annotations. |
| `kustomization.yaml` | `configMapGenerator` assembling `llama-swap-config` from `config.yaml`, `start.py`, `gufo.py`, `audio-higgs.json`, and `audio-chatterbox.json`. |
| `networkpolicy.yaml` | Ingress allowlist for Traefik, LiteLLM, and SillyTavern. |
| `rbac.yaml` | ServiceAccount and Role for `kubeswap` backend lifecycle. |
| `start.py`, `gufo.py` | Python launch wrappers invoked by model `cmd` entries. |
| `Dockerfile.gufo` | Container image build for the Gufo launch wrapper backend. |
| `audio-higgs.json`, `audio-chatterbox.json` | Audio backend configs referenced via macros and env substitution. |

## Model definition anatomy

Each entry under `models:` in `config.yaml` defines:

- `name`, `description`: human-readable identity.
- `cmd`: the launch command. Current backends differ — most use
  `kubeswap serve`, Gufo models use `python3 /etc/llama-swap/gufo.py`, and
  audio models use a macro with env-substituted config. Copy the complete
  `cmd` of the closest sibling backend rather than assembling one from
  scratch. The command specifies the backend image, GPU resource
  (`--gpu devic.es/amd-gpu=1`), node selector, memory requests/limits,
  hostPath volume mounts for model artifacts, and the inference server
  arguments.
- `cmdStop`: how to stop the backend (typically
  `kubeswap delete --namespace ai-backends --model <name> --wait 60s`).
- `proxy`: where the proxy forwards requests (usually
  `http://127.0.0.1:${PORT}` for local backends or a cluster service URL).
- `checkEndpoint`: health check path for readiness.
- `ttl`: per-model seconds before an idle backend is unloaded; the proxy also
  has a `globalTTL`. Verify the effective unload behavior for the specific
  model instead of assuming the group or global default applies.
- `capabilities`: input/output modalities, context size, tool support.
- `aliases`: alternative names clients can use.
- `useModelName`: the name the backend reports; may differ from the map key.

## Groups and preload

Groups in `config.yaml` control residency behavior:

- `swap: true` — only one member loaded at a time; loading a new member unloads
  the previous one.
- `exclusive: false` — members can coexist with other groups.
- `persistent: true` — members are not unloaded by TTL.
- `hooks.on_startup.preload` — models loaded when the proxy starts.

Group membership, per-model `ttl`, and backend concurrency are independent
settings — verify each one separately when adding or changing a model. Group
`persistent` interacts with the model's own `ttl`; concurrency is set in the
backend `cmd` (for example `--parallel` / `--sessions` flags), not in the
group. Current groups include `always-on` (persistent), several
`*-on-demand` groups with `swap: false`, and `on-demand` with `swap: true`.
When adding a model, decide its group based on memory pressure and usage
pattern by comparing with sibling members, not by assuming a group default.

## Backend images and artifacts

- Current backends reference their images by digest in the `cmd` (for example
  `ghcr.io/ggml-org/llama.cpp:server-vulkan@sha256:...`). Follow the existing
  sibling entries for the backend type you are editing rather than applying a
  blanket tag or pin rule; update a digest deliberately and verify the new
  image actually supports the launch flags used.
- Model artifacts are mounted via `--volume hostpath:/srv/ai/models:/opt/ai/models:ro`.
  The host path is on the GPU node (`steadfast`). Verify the artifact file
exists at the expected path before referencing it.
- The proxy image in `helmrelease.yaml` carries its own tag/digest with a
  Renovate comment. The `kubeswap` CLI version must be compatible with the
  backend launch flags.

## ConfigMap generator and mounts

Changes to `config.yaml`, `start.py`, `gufo.py`, or the `audio-*.json` files
must be listed in `kustomization.yaml` under `configMapGenerator.files`. The
generator sets `kustomize.toolkit.fluxcd.io/substitute: disabled`, so
placeholders such as `${PORT}` in `config.yaml` reach the pod literally —
preserve that annotation; removing it would let Flux substitution corrupt the
config. The generated ConfigMap is mounted read-only at `/etc/llama-swap`
via a `globalMounts` persistence entry in `helmrelease.yaml`, and the
container command is `python3 /etc/llama-swap/start.py`. The
`reloader.stakater.com/auto: "true"` annotation on the controller triggers a
rollout when the ConfigMap changes.

## NetworkPolicy and clients

The `llama-swap-ingress` NetworkPolicy allows ingress from Traefik (cross-namespace),
LiteLLM, and SillyTavern pods. When adding a new client that calls llama-swap
directly, add its pod selector to the NetworkPolicy; when removing a client,
remove only the selectors that are actually affected.

LiteLLM consumes llama-swap models through the `litellm_credential_name:
llama-swap` credential and model entries in
`kubernetes/apps/apps/ai/litellm/models/llama-swap.yaml`. When adding or
renaming a llama-swap model, update only the LiteLLM entries that reference
the affected model. Use `litellm-config-change` for the LiteLLM side.

## Validation

```bash
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/apps/ai/llama-swap >/dev/null
kubectl kustomize --load-restrictor=LoadRestrictionsNone \
  kubernetes/apps/production >/dev/null
scripts/kubeconform.sh
pre-commit run --files kubernetes/apps/apps/ai/llama-swap/config.yaml \
  kubernetes/apps/apps/ai/llama-swap/kustomization.yaml
```

Verify the rendered ConfigMap contains the updated files. A successful render
does not prove the backend launches — that requires a live inference request
against the model endpoint.

## Anti-patterns

- Inventing a backend `cmd` from scratch instead of copying the closest
  sibling backend's complete entry.
- Adding a model to `config.yaml` without listing changed files in
  `kustomization.yaml` `configMapGenerator`.
- Removing the `substitute: disabled` generator annotation, which would let
  Flux substitution corrupt `${PORT}` placeholders.
- Forgetting to update the affected LiteLLM model entries when adding or
  renaming a model.
- Assuming group membership alone determines unload behavior without checking
  the model's own `ttl` and the backend's concurrency flags.
- Referencing a hostPath artifact that does not exist on the GPU node.

## References

- `kubernetes/apps/apps/ai/llama-swap/config.yaml` (model definitions)
- `kubernetes/apps/apps/ai/llama-swap/kustomization.yaml` (generator contract)
- `kubernetes/apps/apps/ai/litellm/models/llama-swap.yaml` (LiteLLM consumer)
- `litellm-config-change` for the LiteLLM proxy side
- `flux-kustomize-safety-check` for inclusion and rendering
