# Report: fetch-pipeline hardening (ADO #3119-#3122)

Branch `fix/ado-3119-3122-fetch-hardening`. Fix commit a8a5865. Role: c6s-appdev-fstack. Confidence: 90%.

## Changes
- #3119: `scripts/fetch_bills_incremental.py:305-309`. Tier 2 limit now writes a sync log
  ("error: too many API failures (stale refresh)"), does not save, exits 1 (same as Tier 1, lines 286-290).
- #3120: `fetch_bills_incremental.py:58` adds `MAX_CONSECUTIVE_ERRORS = 50`; counter renamed
  `consecutive_errors` (line 265), reset to 0 on every success (lines 283, 311); both checks use the constant.
- #3121: new helper `get_prior_session()` at `scripts/fetch_all_bills.py:53-55` (`SESSION.get("priorSession") or {}`),
  used at `fetch_all_bills.py:708` and `:950`. In `fetch_bills_incremental.py:124` the inline
  `(SESSION.get("priorSession") or {})` is used instead, because existing tests patch `inc.SESSION`
  and the helper reads `fab.SESSION`.
- #3122: `.github/workflows/fetch-data.yml` adds workflow-level `concurrency` (group `fetch-data`,
  `cancel-in-progress: false`, line 25) and a 3-attempt loop of `git pull --rebase` then publish with backoff
  (line ~97). Commit message, schedule and triggers unchanged.

## Tests
New `tests/test_fetch_hardening_3119_3122.py` (11 tests): Tier 2 abort; constant and no literal 50;
scattered failures do not abort; failures reset across tiers; null priorSession in incremental and in the
helper; no remaining `get("priorSession", {})` sites; workflow concurrency block, rebase before publish
with retry loop, commit message/triggers preserved (text assertions, PyYAML not installed).
Red phase confirmed (8 failing) before fixes. No existing tests edited.

## Counts
Before: 207 passed, 0 failed, 12 skipped. After: 218 passed, 0 failed, 12 skipped.

## Open concerns
- The workflow loop is only statically tested, not run. The `exit 0` inside the loop ends the step on success.
- With 50+ consecutive stale failures the whole run now fails and discards successful Tier 1/2 fetches; this is
  per the acceptance criteria.
- Environment note: `python3` intermittently resolved to a pytest-less 3.15 right after a Python heredoc in the
  shell; a retry resolved to the Homebrew interpreter with pytest. Not a repo issue.

## Follow-up: abort failed rebase between publish retries (ADO #3122)

Source: finding 3 in the qtest verify report; owner approved 2026-12-07.
- `.github/workflows/fetch-data.yml`: after a failed attempt in the publish loop, runs
  `git rebase --abort 2>/dev/null || true` before the sleep, so attempts 2 and 3 do not start mid-rebase.
  The abort is tolerant (no rebase in progress is not an error under `bash -e`). Loop, 3 attempts,
  final `exit 1`, commit-before-pull and commit message unchanged.
- Test added first (red, then green): `test_failed_rebase_aborted_between_retries` in
  `tests/test_fetch_hardening_3119_3122.py`. qtest's tests were not edited.
- Counts: before 233 passed, 12 skipped; after 234 passed, 12 skipped (bare `pytest -q`).
- Lint: `actionlint` clean (exit 0); `shellcheck` clean on the extracted step run under `set -e` (exit 0).
