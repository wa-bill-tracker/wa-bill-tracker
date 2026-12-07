# Brief: fetch-pipeline hardening before re-enabling Fetch Bill Data (ADO #3119-#3122)

- Date: 2026-12-07 (2027 prefiling opened today)
- Assigned role: `c6s-appdev-fstack`
- Branch: `fix/ado-3119-3122-fetch-hardening` (already created from `main` at 12d9b8d; work only here)
- Parent: ADO #3098 (re-enable the static "Fetch Bill Data" workflow). All four items are civic-tech, Related to #3098.

## Objective

Land the fixes that must come before the owner re-enables the paused `Fetch Bill Data` workflow (#3098).
As of 2026-12-07 19:56 UTC the WSL API still returns 0 bills for 2027-28, so there is a short window before bills appear.

## Work items and acceptance criteria

| ADO | Problem | Acceptance criteria |
|---|---|---|
| #3119 (P2) | `scripts/fetch_bills_incremental.py` `run_incremental()` Tier 2 (stale refresh, ~line 301): when the error limit trips it logs and `break`s, then the run saves and exits 0. A Tier 2 outage stays green. | When the limit trips in Tier 2: write a sync log whose status contains "error", do NOT save bills, and `sys.exit(1)`, the same as the Tier 1 abort (~line 282). |
| #3120 (P3) | `errors` is a running total across Tier 1 and Tier 2 but is logged as "consecutive". | Count consecutive failures: reset the counter to 0 on each success. Use one named constant (for example `MAX_CONSECUTIVE_ERRORS = 50`) instead of the literal `50` in both places. Log messages match the behavior. |
| #3121 (P3) | `"priorSession": null` in `data/session.json` crashes the scripts: `SESSION.get("priorSession", {})` returns `None`, then `.get` raises. Sites: `fetch_all_bills.py:703`, `fetch_all_bills.py:945`, `fetch_bills_incremental.py:121`. | Use `SESSION.get("priorSession") or {}` (or an equivalent shared helper) at every site. A null or missing `priorSession` is treated as "no prior session in this biennium". |
| #3122 (P2) | `.github/workflows/fetch-data.yml` has no concurrency group and runs a plain push with no rebase. Overlapping runs (scheduled plus manual dispatch) can collide on push. | Add a workflow-level `concurrency:` block (group `fetch-data`, `cancel-in-progress: false` so a running fetch is never killed mid-commit). Before pushing, run `git pull --rebase` (with a retry loop of up to 3 attempts is fine). Keep the existing commit message format. Do not change the schedule or triggers. |

## Method

- TDD (`c6s-tdd`): write failing tests first, then the fix. Follow the style of
  `tests/test_incremental_biennium_3073.py` (unittest, `patch.object` on module globals, all network mocked).
  Add a new file such as `tests/test_fetch_hardening_3119_3122.py`.
- #3122 test: a static test that loads `fetch-data.yml` (PyYAML if available, otherwise text assertions) and checks
  for the concurrency group and the rebase before the push.
- Baseline before changes: `python3 -m pytest -q` gives 207 passed, 0 failed, 12 skipped. Finish with the full suite green and no new skips.

## Constraints

- Do NOT push, merge, open PRs, or run `gh workflow enable` / `gh workflow run`. The owner does all of those.
- Do NOT edit `data/` (the bill data or session.json) or anything under `js/`, `index.html`, `styles.css`.
- Do not touch any other ADO items (#3123-#3133 are out of scope).
- Do not file GitHub issues. If you find a new defect, write it up in your report and the main session will file it in ADO civic-tech.
- Commit on the branch, one commit per work item or one combined commit. Reference items as `(ADO #3119)` etc., matching recent history.
- The repo push-guard hook matches the literal text of the git push command even inside grep or sed patterns. Rephrase searches (for example grep for `push$`) rather than typing it.

## Deliverables

1. Commits on `fix/ado-3119-3122-fetch-hardening`.
2. A report at `docs/status/agentdocs/2026-12-07-fetch-hardening-3119-3122-report.md`: what changed per item
   (file:line), the tests added, before and after pytest counts, and anything you could not resolve.
3. Commit the report too.

## Ownership

You own the two scripts, the workflow file, and new test files on this branch only. The main session will run an
independent `c6s-appdev-qtest` verification afterwards. Do not edit existing tests except where a test's expectation
has to change because of the fix; explain any such change in the report.
