# Brief: abort a failed rebase between publish retries (ADO #3122 follow-up)

- Date: 2026-12-07
- Assigned role: `c6s-appdev-fstack`
- Branch: `fix/ado-3119-3122-fetch-hardening` (HEAD `821e463`)
- Source: finding 3 in `docs/status/agentdocs/2026-12-07-verify-3119-3122-report.md`. Owner approved the fix on 2026-12-07.

## Problem

In `.github/workflows/fetch-data.yml`, the publish retry loop (around line 96) runs `git pull --rebase` and
then publishes. If the rebase hits a conflict, the repo stays mid-rebase, so attempts 2 and 3 fail for the same
reason and the retries are wasted. The run still exits 1 correctly; this only makes the retries useful.

## Acceptance criteria

1. When the `git pull --rebase` in an attempt fails, the step runs `git rebase --abort` before the next attempt.
   Tolerate the abort itself failing (for example, a pull that failed before any rebase started) without tripping `bash -e`,
   for example `git rebase --abort 2>/dev/null || true`.
2. All existing behavior holds: commit before pull, 3 attempts, nonzero exit after the final failure, clean
   success when there is nothing to commit. Crons, triggers and the commit message are unchanged.
3. TDD: first add a failing test for the abort in `tests/test_fetch_hardening_3119_3122.py`, then fix.
   You may update `tests/test_verify_fetch_hardening_3119_3122.py` (written by qtest) only if one of its assertions has to change
   because of this fix. Explain any such change in the report.
4. Run `actionlint` and `shellcheck` on the step if available (qtest found both installed). The full suite stays green: use bare
   `pytest -q` (`python3 -m pytest` may resolve to an interpreter without pytest). Baseline is 233 passed, 0 failed, 12 skipped.

## Constraints

Same as `2026-12-07-fetch-hardening-3119-3122-brief.md`: no pushing, no `gh workflow` commands, no edits to
`data/` or front-end files, no GitHub issues. The push-guard hook matches the literal push command text, so use the Edit tool for the workflow.

## Deliverables

One commit, message `Abort failed rebase between publish retries (ADO #3122)`. Append a short "Follow-up" section to
`docs/status/agentdocs/2026-12-07-fetch-hardening-3119-3122-report.md`, and commit this brief together with it.
