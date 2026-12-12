# Decisions and Trade-offs

This is the short record of durable control and automation decisions. Source
configuration remains authoritative; issues and PRs hold implementation evidence.

## Controls

GitHub Actions runs on pull requests, `master` pushes, and manual dispatches.
PRs and pushes select infrastructure jobs based on changed paths, including
Markdown under those paths. Manual dispatch runs all infrastructure checks.

| Control | Enforcement | Purpose |
| --- | --- | --- |
| Repository hygiene | Local pre-commit | Whitespace, line endings, YAML syntax, large files, and `yamllint`. |
| Layer lint and formatting | Local pre-commit | `ansible-lint`, Packer formatting, and Terraform formatting. |
| Secret guards | Local pre-commit | Block key material and plaintext Kubernetes Secrets; encrypt `*.sops.yaml`. |
| Kubeconform | Local pre-commit and CI | Render and statically validate Kubernetes manifests. |
| Trivy | Manual local hook and CI | Fail on HIGH/CRITICAL filesystem vulnerabilities and secrets. |
| Checkov | Path-filtered local pre-commit and CI | Enforce Terraform and Kubernetes policy from `.checkov.yaml`. |
| Commit messages | Local commit-msg hook and CI | Enforce the commit policy and block attribution trailers. |

`CONTRIBUTING.md`, `.pre-commit-config.yaml`, and `.github/workflows/ci.yml`
are the command and configuration references.

## Checkov exceptions

Prefer resource-local exceptions with an adjacent reason. Issue
[#676](https://github.com/nreymundo/home-lab-iac/issues/676) contains the
hardening history and validation evidence.

| Check or boundary | Reason | Revisit when |
| --- | --- | --- |
| `CKV_K8S_11` | CPU requests size scheduling, but hard CPU limits introduce throttling during bursts. | Cluster contention requires explicit CPU caps. |
| `CKV_K8S_43` | Version tags avoid high-churn digest-only Renovate updates; use specific versions or SHAs. | Digest updates become low-noise or supply-chain requirements change. |
| Generated Flux output and SOPS files | Generated output is not hand-edited; Checkov does not decrypt Secrets. | Ownership or safe encrypted-manifest scanning changes. |
| `CKV_K8S_35`: Renovate and Immich auto-stack | Upstream jobs require environment credentials. | Native file-backed input is supported. |
| `CKV_K8S_38`: Paperless | Supported in-pod backup/sync requires narrowly scoped namespace `pods` read and `pods/exec` access. | A reliable external interface or independent authentication exists. |
| `CKV_K8S_40` | Upstream UID `1000`, kubectl-job UID `1001`, and NFS UID/GID `99:100` are current compatibility contracts. | Image compatibility or NFS ownership/ACLs change. |

## Terraform automation

Terraform roots use an S3-compatible backend for remote state. Atlantis is not deployed: in this
public repository, exposing plan output and accepting Terraform interactions
through PR comments is not worth the added credentialed webhook service and
attack surface, even with strong controls. Reconsider only with a tightly
controlled review surface, restricted ingress and credentials, strict allowlists,
and explicit apply authorization.

## Backups

A successful backup Job proves authentication and archive creation;
`pg_restore --list` on a read-only NFS mount proves the archive is readable.
Periodically restore into a disposable PostgreSQL instance to prove recovery.

## AI gateway routing and cost

Clients use stable aliases from the [LiteLLM configuration](../kubernetes/apps/apps/ai/litellm/configmap.yaml)
rather than binding to a specific model release. `local/chat` uses the local
Qwen workhorse. Open WebUI transcription takes a different approach: `cloud/stt`
sends audio to OpenAI first and falls back to `local/stt-fast` (Whisper). It is
not a local-only route. Multiple local aliases share the llama-swap backend and
do not provide independent failover if that backend is unavailable.

Subscription model entries use estimated API-equivalent prices so proxy usage
can be compared across providers. These shadow prices are not charges from the
subscription provider.

[ComfyUI](../kubernetes/apps/apps/ai/litellm/models/comfyimage.yaml) uses the
generic OpenAI-compatible image API to avoid GPT Image-specific parameters.
[Venice](../kubernetes/apps/apps/ai/litellm/models/venice.yaml) uses low
moderation for unblurred output. Only named Venice models have configured
rates; check provider pricing for wildcard requests. Revisit these settings
when either provider changes its image API or pricing.

## Hindsight workload limits

The [Hindsight HelmRelease](../kubernetes/apps/apps/ai/hindsight/helmrelease.yaml)
defines four worker slots: one reserved each for retain, consolidation, and
mental-model refresh, plus one shared slot. Graph maintenance needs shared
capacity; reserving every slot prevents it from running even when the worker
is otherwise idle.

Both API and worker cap reranking at 100 candidates to reduce remote reranker
token-per-minute pressure. This trades retrieval coverage beyond the first
100 candidates for smaller requests; the reranker model and per-document token
limit remain unchanged.

Local coding-agent clients use `"reflectTimeoutMs": 60000` in
`~/.hindsight/coding-agent.json`. Persistent plugins pick up that setting in
their next session. The client deadline is separate from the server's
600-second reflect wall timeout.

Operation retention remains disabled. Historical failures are not automatically
replayed or deleted. Cancel only equivalent, parked duplicate refresh operations
through Hindsight's operations API, preserving running work and one pending
refresh per bank and mental model.

## Comment policy

Keep prose out of source, but retain machine-read directives and preserve
generated and SOPS ownership boundaries. ADRs are for durable rationale;
issues own implementation debt. Pre-commit and CI compare exact comment
occurrences by path against a shrinking baseline. This prevents a deletion
from paying for an unrelated addition. When the baseline reaches zero, keep
the check and remove its baseline bookkeeping.

Keep jCodeMunch's local MCP schema small and retain the core navigation tools.
Disable usage telemetry and remote AI summarization so repository indexing
remains local.

## Host provisioning and cloud boundaries

- **Base images:** Build through the [Packer wrappers](../packer/) so answer files receive
  public keys from the designated 1Password vault before serving. Each clone
  generates its own SSH host keys and machine ID, then preserves its SSH keys
  across cloud-init re-runs. Ubuntu clones refresh APT indexes on their first
  package task rather than inheriting the template cache. Revisit when switching
  image builders or changing cloud-init behavior.
- **Virtualization ownership:** [Terraform](../terraform/instances/) treats shared Unraid LXC templates as
  external inputs. It also must not reflash or manage HAOS's inherited boot
  disk as a new disk; building the immutable HAOS template is a separate step.
  Review these boundaries when migrating storage or rebuilding an image.
- **Public cloud:** Hetzner receives SSH keys and cloud-init on provisioning;
  bootstrap firewall attachments are managed separately afterward. NetBird mesh
  peers can originate anywhere, so direct peer UDP remains public independently
  of administrative SSH policy. Terraform external helpers return only the
  JSON result on stdout and never fall back to listing keys across vaults.
- **Development VMs:** Terraform creates the login identity; Ansible configures
  it. OpenCode uses npm tarball integrity and remains unpinned so Ansible does
  not undo user updates. uv uses the official installer for its initial install
  only and owns later updates; Ansible controls PATH. Prefer signed vendor APT
  keys and packages over inline installer pipelines.
- **Proxmox:** In the [host role](../ansible/roles/proxmox/), pmxcfs owns root's cluster keys and cluster-wide notification
  state, so Ansible does not replace the keys and runs notification changes once.
  Keep the disabled legacy matcher for rollback after migrating its jobs to SMTP.
  The managed Unraid NFS mount replaces only the former CIFS mount at that same
  path; the separate backup mount is out of scope. Use this ownership split when
  changing the host baseline or storage topology.
- **Host safety:** Clear stale cloud-init identity metadata when renaming a
  guest. Apply OpenSSH hardening in the lexically first drop-in because the
  first setting wins. K3s serial maintenance intentionally leaves a failed
  node cordoned and does not advance. K3s registry config preserves node-local
  authentication rather than importing credentials into Git. Revisit these
  choices only with a replacement ownership or recovery contract.

## Cluster operation and storage

- **Backups:** A CNPG clone restored for a workload migration gets an independent
  PVC and WAL archive; never let source and destination stream into the same
  archive. The Longhorn backup component targets `persistence.data`; other claim
  keys use explicit PVC recurring-job labels. Check restore and retention when
  changing those contracts.
- **Networking:** NetBird's cluster operator and service are intentionally
  disabled, not deleted. Re-enabling requires a working operator and webhook and
  explicit Flux/Traefik inclusion. ExternalDNS sync can remove managed records;
  review ownership and domain filters before widening scope. Traefik allows
  long registry reads because pull-through cache fills can outlast short timeouts.
- **Observability:** Alloy multiline processing is opt-in per pod to avoid joining
  unrelated streams. Keep collector health checks scoped to the pod, and use
  Flux escaping when forwarding `${env:MY_POD_IP}` to the collector. Keep Loki
  single-binary with small caches for the current workload; revisit on sustained
  volume growth.
- **Identity:** Authentik's [shared proxy outpost](../kubernetes/infrastructure/security/authentik/install/blueprint-bootstrap-cm.yaml) is declared after the providers
  because blueprints replace its provider list rather than merging it. Cookie
  domain changes require a managed outpost restart. LDAP TLS uses a replicated
  wildcard keypair and Authentik's discovered certificate path. Only trusted
  namespaces may push replicated secrets; CrowdSec agents use client certificates
  rather than sharing registration credentials. Recheck these choices on chart
  updates and changes to the namespace trust model.
- **Unraid:** [Stock plugins and user-installed manifests](../unraid/scripts/plugins.sh) have different ownership.
  Inspect all selected registrations before any mutation; a shadowing user
  manifest must not cause stock plugin removal. The native `plugin remove`
  expects registration, including for a boot-only user plugin. Kopia's unauthenticated
  status is a liveness check, not a backup or repository integrity check.

## Workload compatibility

- **MailFlow:** Keep a [single backend](../kubernetes/apps/apps/comms/mailflow/helmrelease.yaml) for IMAP connections and startup migrations.
  Caddy proxies to the colocated backend over loopback, with TLS terminated at
  Traefik. Check the process separately from the end-to-end `/api/health`
  readiness check. Valkey is ephemeral; do not casually rotate the database
  credential-encryption key, since existing stored credentials would become
  unreadable. Track UI-owned setup in
  [#1970](https://github.com/nreymundo/home-lab-iac/issues/1970).
- **OIDC:** Forgejo auto-links an imported username only through its restricted
  Authentik issuer. Nextcloud's reconcile job sends credentials via stdin and
  the OCC environment flag rather than arguments or logs. SparkyFitness needs
  direct or session-pooled PostgreSQL because initialization takes a session lock.
  Leave Traefik/Authentik authentication at the boundary for proxy-only apps.
- **Media:** Scrob starts as root to initialize and chown its data, then drops
  privileges with `PUID`/`PGID`. Tautulli uses request-side Basic auth overrides
  without overwriting existing PVC login settings. Jellyfin reconciliation
  preserves `LdapUsers` and unrelated Webhook settings to keep existing account
  links intact. Recheck upstream initialization behavior when upgrading.
- **AI:** Hindsight omits temperature for GPT reasoning models. Headroom only
  compresses/retrieves context; LiteLLM owns provider calls and preserves user
  instructions. Do not let ComfyUI discovery start the GPU backend; queue
  keepalives cover browser jobs that outlive the original HTTP request. A failed
  queue poll is not evidence that the worker is idle. Stop keepalives before
  deletion so they cannot trigger a fresh backend. Recheck when changing proxy
  or scheduler versions.
- **LiteLLM routing:** Explicit model calls do not fail over across providers;
  the service aliases carry that policy. Auto-router deployments declare context
  limits because they are not in the model catalog. Keep client compaction
  separate; direct calls may override reasoning but classified routes own it.
  Keep local Decisions and cloud fallback time budgets separate: too-short
  deadlines caused full batches to fail or fall back unnecessarily. The deployed
  build and client contracts determine when to revisit these choices.
- **Homepage:** The [chart configuration](../kubernetes/apps/apps/utils/homepage/helmrelease.yaml) uses `*String` values to preserve user-defined ordering when
  Helm's YAML conversion would sort mapping keys. Keep the allowed-host list
  explicit and consult upstream if the chart changes its rendering contract.
  Use the upstream project logo when there is no matching catalog icon.
- **BookOrbit:** The [declared library list](../kubernetes/apps/apps/media/bookorbit/reconcile.mjs) is authoritative; removing an entry
  also removes catalog data and may remove downloaded podcast media. Git pins
  plugin revisions and file hashes; disable moving update channels. Explicitly
  retry manager sync after reconciliation because create/update suppresses sync
  failures. Use Authentik's verified identity for account linking, and deploy
  the workload's email encryption key before provisioning SMTP credentials.
  The manager API stores API-key credentials in its password field. The
  metadata API merges settings; preserve providers and fields outside Git's
  declared scope. Keep personal settings tied to the authenticated user.
- **GPU sharing:** Device-plugin slots share one physical AMD GPU and do not
  reserve VRAM. Keep ComfyUI's ROCm wheels matched to its target hardware, and
  use the backend discovery route without allocating GPU resources. Revisit
  these choices before treating slots as independent scheduling guarantees.

## MailFlow post-deploy setup

The upstream application stores these settings in its own database. Until
[#1970](https://github.com/nreymundo/home-lab-iac/issues/1970) is resolved:

1. Register the initial administrator, then close open registration.
2. In SSO settings, configure the Authentik issuer
   `https://sso.${CLUSTER_DOMAIN}/application/o/mailflow/`, scopes
   `openid email profile groups`, and the strict callback
   `https://mail.${CLUSTER_DOMAIN}/auth/oidc/authentik/callback`. Use the
   Authentik-owned client credentials. Map the `groups` claim value
   `MailFlow Admins` to the admin role; `MailFlow Users` is admission only.
   Verify SSO before disabling password login.
3. If connecting to the in-cluster LiteLLM service, the app must allow private
   hosts. Review that trust boundary before enabling it. Set the OpenAI-compatible
   API base to `http://litellm-main.ai.svc.cluster.local:4000/v1`, select an existing
   routed model, and use a dedicated virtual key kept in encrypted MailFlow
   settings. Run the built-in connection test.
