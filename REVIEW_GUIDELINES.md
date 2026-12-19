# Review Guidelines

Human and AI reviewers must read these rules before reviewing a PR.
Contributor rules are in `AGENTS.md`.

## Accepted Design Choices

These patterns are deliberate. Do not flag them as findings without new, specific evidence:

- **Privileged containers inside isolated VMs.** Sandbox/DinD-style runners may run privileged when the VM itself is the isolation boundary. Privileged-in-isolated-VM is not privileged-on-host.
- **Moving image tags (`:latest`, major tags).** Do not recommend digest pinning solely because a tag moves. Renovate manages tracked dependencies according to [`renovate.json`](renovate.json), including intentional digest pins for selected Kubernetes jobs. Unraid stacks are updated through Compose Manager, not Renovate.
- **Internal-network endpoints without TLS verification.** Proxmox/LiteLLM/other LAN APIs skip TLS verification by design; the network is the trust boundary.
- **VLAN assignments.** Service VLAN placement is deliberate per-network design, not "default/shared by accident."
- **Authentik blueprint authority.** Repository blueprints are the source of truth for the Authentik configuration and group membership they declare. Reapplication overwrites out-of-band changes to those managed fields; `state: present` with `attrs.users` intentionally replaces the membership list. Make changes in the blueprint, not the UI. Do not recommend `state: created` to preserve out-of-band membership changes.

Deviations from these are design questions to ask, not blockers to raise.

## Review Discipline

- Review and summarize only changed files. Tie each finding to the diff or new, specific evidence. A missing pattern from elsewhere in the repo is insufficient.
- Verdicts are binary: approve (no blockers) or request changes (at least one blocker). Minor findings and notes never block approval.
- For an open dependency PR the user authorizes you to merge after review, do not treat Renovate's `minimumReleaseAge` as a manual merge gate. Merge once compatibility review and required checks pass, unless there is a concrete blocker or an explicit hold. Do not bypass branch protection.
- Report only actionable findings. If nothing needs to change, say so.
- Treat previously accepted patterns as settled on later PRs.
- New Authentik group names use lowercase words separated by hyphens (for example, `continuwuity-users`). Do not require renaming existing groups unless an explicit migration is requested.
