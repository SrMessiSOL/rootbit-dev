# Cross-session development coordination

GitHub is the shared baseline for pushed work. CONTINUE.md remains the compiler checkpoint; AGENTS.md remains the review policy. This document does not override either.

## Before editing

1. Fetch the target repository and pin its current full commit ID. Inspect open issues, PRs, branches and recent commits; inspect local uncommitted work when available.
2. Search existing implementations and active tasks before claiming a new task. Use a repository-local issue for each task, with scope, baseline SHA, branch, expected tests and an explicit session identifier. Do not disclose private work in public issues.
3. Re-read the issue and competing branches before editing. If another session claims overlapping scope, coordinate or select disjoint work. Issue comments are not atomic locks; do not assume exclusive ownership when claims conflict.
4. Use a dedicated branch and isolated checkout. Never overwrite another session's branch or unpublished work. Follow AGENTS.md for all external review and independent implementation.

## Before handoff

Record the branch, full head SHA, files changed, tests actually run, remaining blockers and next action in the task issue. Update CONTINUE.md only when advancing the private compiler checkpoint. Keep private benchmark artifacts and unpublished optimizations private. Submit a dedicated PR; do not merge automatically. Recheck the target head and overlapping work before integration.

## Current baseline

At initial inspection on 2026-12-22, the private default branch is private/optimize17 and CONTINUE.md records compiler commit 96ad09a4a445caaccff39a4136c6896076805c4f. Treat that document as the authoritative checkpoint, not this historical note. Private CI is disabled according to CONTINUE.md; record local test evidence rather than assuming CI coverage.
