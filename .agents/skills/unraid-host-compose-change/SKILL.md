---
name: unraid-host-compose-change
description: >-
  Add, change, or remove Unraid host Compose Manager projects, managed host
  files, or user-installed plugins using the repository's desired-state
  workflow: stacks.yaml inventory, config.yaml managed-file mappings,
  compose.yaml under unraid/apps/, plugins.yaml declarations reconciled by
  plugins.sh, moving image tags, icon pair, autostart, and the configure.sh
  check/apply drift contract. Use when the user says "add a Docker container
  on Unraid", "change the Unraid compose stack", "update a Compose Manager
  project", "install, change, or remove an Unraid plugin", "update Unraid host
  managed files", or "fix drift on the Unraid host". Do NOT use for
  Terraform-managed Unraid VMs or Kubernetes workloads.
---

# Unraid Host Compose Change

Read `unraid/AGENTS.md` and the repository root `AGENTS.md` first. Unraid
Compose projects are desired-state files reconciled by
`unraid/scripts/configure.sh`; Compose Manager starts and updates the
containers. Do not use DockerMan, manual `docker run`, or a separate deployment
framework.

## Source-of-truth files

| File | Role |
| --- | --- |
| `unraid/stacks.yaml` | Compose project inventory; every project lists `name` and `source` under `apps/`. |
| `unraid/config.yaml` | Maps each project's files to host paths under `/boot/config/plugins/compose.manager/projects/<name>/`; reconciled by `scripts/configure.sh`. |
| `unraid/plugins.yaml` | User-installed plugin manifest; reconciled by `scripts/plugins.sh`. Not part of a Compose change, but its apply is destructive (see below). |
| `unraid/apps/<app>/compose.yaml` | The Compose definition; keep Dockerfiles and app files together here. |
| `unraid/apps/<app>/runtime.sops.yaml` | Optional SOPS-encrypted runtime values referenced by `config.yaml` `sops_env`. |

## Workflow

1. **Classify the change**: new project, image update, mapping change, or
   removal. Container deployment does not authorize data migration, IP changes,
   or changes to the existing service beyond the request.
2. **Check the Community Applications template** before choosing an upstream
   image or declaring that no rolling tag exists.
3. **Edit the Compose definition** under `unraid/apps/<app>/`. Use
   publisher-supported moving image tags; do not pin release versions or
   digests unless explicitly requested. Do not invent a moving tag or silently
   switch publishers.
4. **Update `stacks.yaml`** when adding or removing a project.
5. **Update `config.yaml`** mappings for every file the project needs on the
   host: `compose.yaml`, `autostart`, `icon_url`, and optional `.env` via
   `sops_env`.

## Required per-project contract

Every Compose Manager project needs all of the following in `config.yaml`:

- `compose.yaml` source mapped to
  `/boot/config/plugins/compose.manager/projects/<name>/compose.yaml`;
- `autostart` with `content: "true"` (the literal string `true` **without** a
  trailing newline — Compose Manager stores it that way);
- `icon_url` with `content:` pointing at the publisher or Community
  Applications icon URL.

The Compose file itself must set the `net.unraid.docker.icon` label to the
same icon URL. Compose Manager does not fall back to the container label for
the stack icon — both the label and the `icon_url` file are required. Verify
both icons before completing deployment.

For environment substitution, use `sops_env` in `config.yaml` referencing
SOPS-encrypted sources (cluster identity, Authentik SSO secrets, app runtime
secrets). Never inline credentials in `compose.yaml`.

## Drift vs apply

```bash
# Read-only drift inspection (exit 2 means drift detected)
unraid/scripts/configure.sh check

# Scope to a single plugin while testing
unraid/scripts/plugins.sh check --only compose.manager

# Apply changes; repeated applies must report changed=0 once converged
unraid/scripts/configure.sh apply
```

`configure.sh check` never modifies the host; it compares managed files
(hashes, modes, ownership) against `config.yaml`. `configure.sh apply` deploys
those files only — it does not start, stop, or update containers. Container
start and update happen through Compose Manager, not DockerMan, so a
converged `check` does not prove the running stack matches the Compose
definition; verify the actual deployment in Compose Manager after apply.

`plugins.sh` reconciles `plugins.yaml` separately. Its manifest is
authoritative for user-installed plugins: an unscoped `plugins.sh apply`
**removes user-installed plugins absent from `plugins.yaml`** (stock plugins
are excluded; installed declared plugins are not upgraded). Use
`plugins.sh check --only <name>` for read-only inspection and run an apply
only when plugin changes are explicitly intended and authorized. A Compose
change never requires a plugins apply.

## Plugin workflow

1. **Inspect desired state**: read `unraid/plugins.yaml` and its sibling
   declarations; confirm the plugin's `filename`, `name`, HTTPS `source`, and
   `state`.
2. **Update the declaration**: add, change, or remove the desired entry in
   `unraid/plugins.yaml`; never edit the live host directly.
3. **Check scoped drift**: run
   `unraid/scripts/plugins.sh check --only <name-or-filename>`; exit 2 means
   drift.
4. **Apply only when authorized**: for an explicitly intended and authorized
   plugin change, run
   `unraid/scripts/plugins.sh apply --only <name-or-filename>`; do not use an
   unscoped apply for a scoped request.
5. **Verify**: confirm the requested installation, change, or removal on the
   host, then rerun the same scoped check and require `changed=0`.

## Image updates

Preserve the Unraid and Compose Manager image update workflow. Do not use
Renovate or repository version bumps for Unraid host images. Let Compose
Manager pull the image during deployment; do not pull it manually during
preparation.

## Validation

- Validate changed shell scripts with ShellCheck/shfmt and file-scoped
  pre-commit hooks.
- Use `configure.sh check` for drift detection; use `apply` only when an
  actual host change is intended and approved.
- Verify readiness in the rendered web UI using landmarks from that UI, not by
  assuming a label or treating a briefly blank frame as failure.
- For `junkerderprovinz/garage`, check the daemon with
  `docker exec garage garage -c /config/garage.toml status`.

## Anti-patterns

- Pinning image versions or digests instead of using moving tags.
- Setting only the container icon label without the `config.yaml` `icon_url`.
- Writing `autostart` as a newline-terminated file instead of `content: "true"`.
- Using DockerMan or manual `docker` commands instead of Compose Manager.
- Expanding a container change into data migration or IP changes.

## References

- `unraid/AGENTS.md`, repo root `AGENTS.md`
- `CONTRIBUTING.md` Unraid section
- `unraid/stacks.yaml`, `unraid/config.yaml`, `unraid/plugins.yaml`,
  `unraid/scripts/configure.sh`, `unraid/scripts/plugins.sh`
