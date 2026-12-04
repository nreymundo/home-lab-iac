---
name: renovate-pr-triage
description: >-
  Triage Renovate dependency PRs, explain missing or delayed updates, and review
  merge safety against this repository's effective renovate.json policy. Not
  for general PR review or non-Renovate dependency changes.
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
2. Evaluate all matching package rules in order and use Renovate's option merge
   semantics. A rule description is not configuration. Check version constraints,
   enablement, grouping, release age, and effective automerge settings. A rule
   pointing to a moved workload does not apply to the current path.
3. Report bot eligibility as **automerge-eligible**, **manual**, or **blocked**,
   along with the matched rules and any pending bot gate. Check each update in a
   grouped PR rather than assuming one dependency's rules apply to the group.

## Review and report separately

- Check release notes, breaking changes, touched schemas and values, coupled
  versions, and required CI checks. Route LiteLLM image updates through
  `litellm-config-change` to review active patches. For Immich, confirm the
  matching server and ML versions move together when applicable.
- Report dependency and `current -> proposed`, effective bot policy, and a
  separate review verdict (**approve** or **request changes**) with any concrete
  blocker. Include a recommended action and which checks actually passed.
- `minimumReleaseAge` is a bot gate, not a manual merge gate. If the user has
  authorized merging and compatibility review and required checks pass, honor
  explicit holds and branch protection; do not hold solely for release age.
