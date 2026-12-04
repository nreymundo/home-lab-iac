---
name: delete-comment
description: >-
  Audit code comments, delete redundant or stale ones, file implementation debt,
  move decisions into ADRs, and shrink the comment ratchet. Use for /delete-comment,
  a repository comment cleanup, or a comment-ratchet failure.
---

# Delete Comment

1. Scope the audit to the supplied paths or to tracked sources if none are given.
   Read the owning layer instructions first. Inspect actual comment tokens,
   including inline comments, templates, and code embedded in YAML. Do not treat
   marker characters inside strings as comments. Keep machine-read directives
   such as shebangs, schema hints, lint controls, and Renovate metadata. Do not
   hand-edit generated files, patch context, or SOPS-encrypted files.
   Use `pre-commit run list-comments --hook-stage manual --all-files` to list
   the ratchet's current findings and their source locations.
2. Read the surrounding implementation before classifying each prose comment:
   - **Tautology:** repeats code. Delete it.
   - **Stale:** describes obsolete behavior, dead examples, or abandoned options.
     Delete it without reactivating the old code.
   - **Excuse:** justifies a workaround that should be replaced. Check for an
     existing issue, then file or reuse one before deleting the comment. Include
     the source path, concrete problem, and acceptance criteria. Exclude secrets
     and do not change runtime behavior in the cleanup.
   - **Decision Record:** explains a current, non-obvious constraint or trade-off.
     Move the rationale, consequences, and revisit trigger to the relevant ADR
     in `docs/decisions-and-tradeoffs.md`. Link the owning source and merge with
     existing records instead of repeating them. Delete the original comment.
3. Keep each batch easy to verify. Leave unresolved comments on the existing
   baseline rather than guessing, and report which paths were deferred. Remove
   whole comment-only lines when safe; trim inline prose without changing its
   code. Preserve template whitespace, patch applicability, and literal payloads.
4. From the repository root, run:

   ```bash
   pre-commit run prune-comment-baseline --hook-stage manual --all-files
   pre-commit run comment-ratchet --all-files
   ```

   The prune hook edits the baseline and pre-commit may report that as a file
   modification. Never add baseline entries. Run the affected layers' static
   checks; compare parsed configuration and rendered output when possible. No
   live operations are needed for comment cleanup.
5. Report comment-only lines removed, inline comments deleted, remaining
   comment-only lines, ADRs, issue links, and checks actually run. Count lines
   of source removed, not added ADR or baseline lines.
