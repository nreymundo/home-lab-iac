---
name: renovate-pr-triage
description: >-
  Triage and review Renovate dependency PRs against this repo's `renovate.json`
  policy. Use when the user says "review pending dependency PRs", "which
  Renovate PRs are safe to merge", "why didn't immich/jellyfin/litellm update",
  "is this chore(deps) PR safe", or when triaging a batch of `chore(deps):`
  PRs/commits. Produces per-PR verdicts (automerge-eligible / manual / blocked)
  grounded in the actual package rules and custom regex managers. Do NOT use for
  general PR code review (use `code-review`/`code-reviewer`) or for non-Renovate
  dependency changes.
---

# Renovate PR Triage

This repo has a non-trivial `renovate.json` with per-image version policies,
grouping, manual-review gates, and custom regex managers. Dependency churn is
~40%+ of recent history, so triage benefits from grounding in the actual rules
rather than guessing.

## When to use

- Triaging open `chore(deps):` PRs (single or batch).
- "Why didn't X update?" or "why is this PR stuck?"
- Deciding automerge eligibility for a pending PR.
- Reviewing a major or 0.x bump.

Do not use for general PR review or for hand-rolled dependency changes.

## Inputs

- PR list (`gh pr list --label dependencies --label renovate --state open`)
  or a single PR number and diff.
- Optional: the user's risk appetite for a specific image.

## Workflow

1. Read `renovate.json` end to end before classifying anything.
2. For each dependency and file, evaluate all matching rules in order,
   including datasource, dependency/package name, file path, current version,
   and update type. Later matching rules can override earlier settings.
3. Classify the effective result:
   - **automerge-eligible**: automerge is enabled, the release-age requirement
     is satisfied, and applicable PR checks pass. Kubernetes 0.x minor,
     patch, and digest updates can qualify after five days.
   - **manual**: automerge is not enabled or an explicit rule disables it,
     as with Kubernetes major updates and LiteLLM image updates.
   - **blocked / wrong**: the update is disabled or the proposed tag violates
     an applicable constraint, such as Lidarr leaving the 3.x release line.
4. Flag custom-regex-managed updates: `# renovate: datasource=...` comments in
   YAML, including the `-openvino` suffix manager.
5. Note grouping: observability (`loki`, `alloy`, `kube-prometheus-stack`) and
   networking (`traefik`, `metallb`, `external-dns`) land as grouped PRs.

Renovate's `minimumReleaseAge` controls bot behavior, not manual merges.
When the user asks to merge an open PR if safe, merge after compatibility
review and required checks pass. Do not recommend waiting solely because of
release age. Honor explicit holds and required branch protection checks.

## This repo's specific rules (verify against current `renovate.json`)

Stable-semver pinning (regex-enforced, a non-matching tag is a policy bug):

- `linuxserver/jellyfin` — `^\d{1,2}\.\d+\.\d+$`
- `linuxserver/tautulli` — `^\d+\.\d+\.\d+$`
- `linuxserver/lidarr` — `^3\.\d+\.\d+$`
- `library/alpine`, `library/busybox` — `^\d+\.\d+\.\d+$`
- `apache/tika` — `^\d+\.\d+\.\d+\.\d+$`
- `blakeblackshear/frigate` — `^\d+\.\d+\.\d+$`
- `fscorrupt/posterizarr` — `^\d+\.\d+\.\d+$`
- Immich server and machine-learning images share the `github-releases`
  dependency `immich-app/immich` and the `^v\d+\.\d+\.\d+$` constraint.

Update-type behavior:

- Minor/patch/digest of stable (`matchCurrentVersion: !/^0/`): automerge after
  `minimumReleaseAge: 5 days`.
- 0.x Kubernetes updates: automerge after 5 days stability.
- Major updates: 5-day wait, then manual review. Kubernetes majors never
  automerge.
- LiteLLM (`berriai/litellm` at `kubernetes/apps/apps/ai/litellm/helmrelease.yaml`):
  **always manual** while local monkey-patches are active. Bumping the image is
  not a routine chore here — route to `litellm-config-change`.
- n8n main image updates are disabled; check the path-specific rule rather
  than assuming it also disables updates to n8n backup jobs.
- Dawarich's manual gate currently matches the old `utils/dawarich` path;
  the tracked workload is under `lifestyle/dawarich`. Do not count that gate
  as effective for PRs against the current HelmRelease.

Custom regex managers (verify the `# renovate:` comment is present and correct):

- `-openvino` suffix tag manager (strips suffix for lookup, re-appends on
  update).
- Generic `# renovate: datasource=... depName=... [registryUrl=...]` comment
  manager (applies to `repository:`/`tag:` pairs).
- Helm chart version tracking in `helmrelease.yaml` and
  `kubernetes/components/bjw-s-defaults/kustomization.yaml`.

`lockFileMaintenance` is enabled and auto-merges.

## Output to produce

Per PR:

- **Image/chart** + current → proposed version.
- **Matched rule** (quote the `description` from `renovate.json`).
- **Verdict**: automerge-eligible / manual / blocked, with one-line reason.
- **Risk flags**: major, 0.x, breaking schema (CRDs, Helm values), known-fragile
  component (LiteLLM, Immich ML with VectorChord).
- **Suggested action**: merge, hold for a concrete blocker, or close and rerun
  if the proposed update violates policy.

## Common gotchas

- An open PR for a `-rc` or unstable tag against a stable-semver image is almost
  always a regex violation or a missing `allowedVersions` rule; do not merge it.
- A LiteLLM `chore(deps)` PR is expected to be manual; verify the local patches
  still apply before merging (see `litellm-config-change`).
- Renovate custom-regex managers depend on the literal `# renovate:` comment
  format. If a PR is missing the version bump entirely, the comment is likely
  malformed.
- Immich server + ML must move together (grouped); a lone PR for one half is
  suspicious.

## References

- `renovate.json` (authoritative — re-read before each triage)
- `kubernetes/apps/apps/ai/litellm/helmrelease.yaml` (LiteLLM manual gate path)
- `.github/workflows/ci.yml` (CI gates that must pass before merge)
