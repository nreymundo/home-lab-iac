---
name: litellm-config-change
description: >-
  Inspect or change LiteLLM models, providers, credentials, routing, fallbacks,
  pricing, caching, guardrails, or Python compatibility patches under
  kubernetes/apps/apps/ai/litellm/. Image updates require manual review of active
  patches. Not for general app onboarding or unrelated gateways.
---

# LiteLLM Config Change

Read the nearest `AGENTS.md` and the installed image tag in
[`helmrelease.yaml`](../../../kubernetes/apps/apps/ai/litellm/helmrelease.yaml).
Verify behavior against that exact build; upstream docs may describe a different
version. The image is a manual review dependency under `renovate.json`.

## Trace source to activation

All paths below are relative to `kubernetes/apps/apps/ai/litellm/`.

- Read the embedded `config.yaml` in `configmap.yaml` **and** the files it
  includes from `models/`. Follow each include through `configMapGenerator.files`
  in `kustomization.yaml` into the stable `litellm-config` ConfigMap, then through
  the `subPath` mounts in `helmrelease.yaml`. Edit the owning file, not a
  duplicate model entry. Trace users of shared aliases, including Open WebUI
  and Hindsight, before changing them.
- Edit Python in `scripts/`, not embedded in a manifest. Trace each file through
  the same generator and mounts to `PYTHONPATH`, then to the configured callback
  or worker startup hook. Inspect `sitecustomize.py`, `litellm_startup.py`, and
  `LITELLM_WORKER_STARTUP_HOOKS`; a mounted module is not necessarily active.
  Keep startup patches idempotent and verify rollout/reload of mounted changes.
- Trace credentials through `helmrelease.yaml` to the owning Secret. Workload
  credentials and guardrail fingerprints are app-owned; Authentik SSO uses the
  replicated `litellm-sso-secret`. Use `kubernetes-sops-secret-lifecycle` for
  secret changes. Never print credentials, fingerprints, or prompt content.
- For model drift, check the installed version's effective precedence between
  `general_settings.store_model_in_db`, `STORE_MODEL_IN_DB`, and the database.
  Do not assume Git or the admin UI wins based on one setting.

## Select checks for the change

| Change | Verify |
| --- | --- |
| Aliases or fallbacks | Resolve aliases, default route, tiers, and fallback targets from the checked-out config. Test destination key access, modality/tool compatibility, and provider failure in isolation. Different models on one backend or quota are not independent failover. |
| Auto routes | Read the current classifier, tier defaults, and session settings from config; trace the request-normalization callback before changing effort precedence. Check chat and Responses, tool continuations with a stable session ID, fresh turns, image routing, and classifier versus inference failure. |
| Guardrails, caching, or pricing | Read the active callbacks and Helm environment overrides. Check cloud dispatch and cloud fallbacks, trusted-local behavior, streaming and non-streaming output, and content-free audit logs. If changing verdicts or reports, check persistence and worker/replica behavior. Use synthetic inputs, not production credentials or prompt data. |
| Image or Python patch | Read candidate release notes and compare the affected upstream APIs with each active patch. Import the full proxy and exercise affected hooks in a separate local runtime matching the candidate image with provider HTTP mocked. Never start a second test interpreter in the production pod; it shares the memory limit. |

## Evidence and rollout

For manifest changes, use `flux-kustomize-safety-check` on the LiteLLM workload
and its production parent. Include changed Python and model files in file-scoped
hooks. A successful render does not prove proxy compatibility or routing.
Documentation-only edits need no cluster or inference checks.

After an authorized rollout, check the HelmRelease, deployment readiness, and
sanitized startup logs. Use small requests against affected endpoints and record
which model actually served each routing check. Test failure paths in isolation,
not by forcing a production outage. Report runtime checks as unperformed when
access or approval is unavailable.

- [Official fallback reference](https://docs.litellm.ai/docs/proxy/reliability)
- [Official auto routing reference](https://docs.litellm.ai/docs/proxy/auto_routing)
