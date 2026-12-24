---
name: renovate-pr-triage
description: >-
  Triage Renovate dependency PRs, explain missing or delayed updates, review
  merge safety against this repository's effective renovate.json policy, and
  edit renovate.json configuration (customManagers, packageRules, matchStrings).
  Not for general PR review or non-Renovate dependency changes.
---

# Renovate PR Triage

Read [`renovate.json`](../../../renovate.json) and
[`REVIEW_GUIDELINES.md`](../../../REVIEW_GUIDELINES.md). For an open PR, get its
current diff and checks; scope the review to the changed files. For missing
updates, start at the dependency's exact tracked path and extracting manager.

## Determine bot eligibility

1. Identify manager, datasource, dependency and package names, registry, exact
   path, current and proposed versions, and update type. If a custom regex
   manager owns the entry, verify the functional comment and matching lines.
   Check suffix handling, digest opt-in, or Git-ref tracking only if that
   manager applies.
2. **Manager match (+/-)**: confirm the manager actually matches the file. A
   `customManagers` regex entry with `fileMatch` patterns only extracts
   dependencies from matching files. If a file was moved or renamed, the
   manager may no longer match — the dependency becomes invisible to Renovate.
   A new file matching an existing `fileMatch` pattern is tracked only when its
   `matchStrings` also match the file content.
3. Evaluate all matching package rules in order and use Renovate's option merge
   semantics. A rule description is not configuration. Check version constraints,
   enablement, grouping, release age, and effective automerge settings. A rule
   pointing to a moved workload does not apply to the current path.
4. Report bot eligibility as **automerge-eligible**, **manual**, or **blocked**,
   along with the matched rules and any pending bot gate. Check each update in a
   grouped PR rather than assuming one dependency's rules apply to the group.

## Config editing triggers

When editing `renovate.json` itself, validate the configuration with
`renovate-config-validator` — do not trigger a live Renovate bot run.
`renovate-config-validator` is a local prerequisite: install it locally (e.g.
via `npm install -g renovate` or `npx renovate-config-validator`) and run it
against the edited file. CI does not run this validator — the local run is the
only validation gate. Changes to `customManagers` `matchStrings` regex patterns
can silently stop tracking existing dependencies or start tracking unintended
files. A `fileMatch` pattern alone is insufficient: `matchStrings` must also
match the actual file content. After editing:

1. Validate the JSON syntax and configuration with `renovate-config-validator`
   locally.
2. Test `matchStrings` patterns against real file content with both positive
   cases (strings that should match) and negative cases (strings that should
   not match).
3. Check that every existing `# renovate:` comment still matches its intended
   manager.
4. Verify package rules still reference correct file paths after any workload
   moves.

## Policy validation

When reviewing a Renovate PR, validate the effective policy, not just the bot's
behavior:

- Does the automerge setting match the intended policy for this dependency type?
- Are grouped updates coupling dependencies that should move independently?
- Does `minimumReleaseAge` reflect an intentional stability policy?
- Are there `matchPaths` or `excludePaths` rules that should apply but don't?

## Review and report separately

- Check release notes, breaking changes, touched schemas and values, coupled
  versions, and required CI checks. Route LiteLLM image updates through
  `litellm-config-change` to review active patches. For Immich, confirm the
  matching server and ML versions move together when applicable — the
  `immich` category root owns both `immich-server` and `immich-machine-learning`
  and they share a coupled version contract. Check whether a Renovate grouping
  rule couples them or whether they arrive as separate PRs that must be
  evaluated together. Also verify VectorChord compatibility: discover the
  VectorChord image and version currently in use from its source — the
  `spec.imageName` field of the Immich CNPG cluster
  (`kubernetes/apps/apps/immich/cnpg-cluster.yaml`) — rather than assuming a
  fixed version, and check whether Immich server updates require a matching
  VectorChord image bump.
- Report dependency and `current -> proposed`, effective bot policy, and a
  separate review verdict (**approve** or **request changes**) with any concrete
  blocker. Include a recommended action and which checks actually passed.
- `minimumReleaseAge` is a bot gate, not a manual merge gate. If the user has
  authorized merging and compatibility review and required checks pass, honor
  explicit holds and branch protection; do not hold solely for release age.
