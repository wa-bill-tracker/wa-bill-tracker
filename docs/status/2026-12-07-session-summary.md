# Session summary: 2026-12-07 (2027 prefiling opens)

This continues `2026-11-18-session-summary.md`.

## Done this session

| Item | Result |
|---|---|
| WSL API probe, 19:56 UTC | `GetPreFiledLegislationInfo?biennium=2027-28` and `GetLegislationByYear?year=2027` both HTTP 200 with **0 bills**. The owner expects prefiled bills to appear after tonight. |
| #3119 Tier 2 error limit exits 0 | Fixed (`a8a5865`): writes an error sync log, skips the save, exits 1 |
| #3120 cumulative error counter | Fixed (`a8a5865`): `MAX_CONSECUTIVE_ERRORS = 50`, resets on success. The 51st consecutive failure aborts, and a streak carries from Tier 1 into Tier 2. |
| #3121 `priorSession: null` crash | Fixed (`a8a5865`): `get_prior_session()` in fetch_all_bills.py, inline `or {}` in incremental |
| #3122 no concurrency or rebase | Fixed (`a8a5865`, `46fb2bc`): concurrency group `fetch-data` (never cancels), commit then up to 3 attempts of pull with rebase and publish, `git rebase --abort` between attempts, exit 1 after the last |
| Independent verification | `c6s-appdev-qtest`: GO, no blockers (`821e463`). actionlint and shellcheck clean. |
| Tests | 207 -> 234 passed, 0 failed, 12 skipped |

How the work was split: `c6s-appdev-fstack` implemented, and `c6s-appdev-qtest` verified independently. The briefs and
reports are in `agentdocs/2026-12-07-*`. The qtest role's hook blocked its own commit, so the main session committed
its files with the owner's approval.

## Readiness facts checked (for re-enabling #3098)

- The 2025-26 archive tab reads `data/archive/2026-bills.json`, not `bills.json`, so the first 2027 fetch replacing
  `bills.json` (currently 3,757 bills from 2025-26) does not affect it.
- A full fetch that finds 0 bills exits 1 before saving ("No bills fetched"), so nothing is overwritten. An early
  enable only costs a red run.
- No `manifest.json` exists yet, so the first incremental run falls back to a full fetch automatically.

## Open items / next steps

1. **Owner:** push `fix/ado-3119-3122-fetch-hardening`, open the PR, and merge it.
2. **Owner:** `gh workflow enable "Fetch Bill Data"`, either tonight (the 6 AM PT run picks up bills, and the 6 PM run may go red harmlessly)
   or tomorrow after a probe shows bills, followed by `gh workflow run "Fetch Bill Data" -f mode=full`.
3. **2026-12-08:** probe the API, then check the commit (biennium 2027-28, sessionYear 2027, no bills tagged 2026), run one
   `mode=incremental` dispatch (#3073 proof), and check the live site. Then close #3098 and #3119-#3122.
4. **Before 2027-01-11:** #3123 (sessionStart parsed as UTC), plus the critical accessibility bugs #3125-#3127.
5. Carried over: #3129 and #3133 (owner), re-check cutoffs once both chambers adopt the calendar, the 12 date-gated skips.
