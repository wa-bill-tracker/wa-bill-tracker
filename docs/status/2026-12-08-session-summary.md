# Session summary: 2026-12-08 (first 2027 bills live)

This continues `2026-12-07-session-summary.md`.

## Done

| Item | Result |
|---|---|
| #3451 fetch crashed at its final step | `data/sync-log.json` was a bare list after the switchover. Fixed in PR #88. |
| First 2027 data | The full fetch on 2026-12-08 03:43 UTC published 47 prefiled bills. An incremental run confirmed that the prior-year roster is skipped (#3073). By 2026-12-09, scheduled runs had raised the count to **90 bills**, all biennium 2027-28 and session 2027. |
| #3098 re-enable fetch | Closed. The workflow is active. |
| #3123 session dates | Parsed as local calendar dates. The session stays open through the evening of its last day. PR #89. |
| #3125 search label | Real visible `<label for>` above the input, with no overlap. PR #89. |
| #3126 320px reflow | No horizontal overflow on the main, empty-state and archive views. PR #89. |
| #3127 tracker panel | Moved into page flow, so it no longer covers content. The notes toggle has a name, `aria-expanded` and `aria-controls`. A skip link moves focus to the panel. PR #89. |
| #3460 / #3463 (this branch) | Tests no longer depend on live `data/`: 8 Playwright specs use a fixture and a fixed clock, and a manifest consistency check replaces the manifest-absent check. `deploy.yml` now fails when pytest fails. pytest 254/0/12, Playwright Chromium 74/0/11. |

## Open

1. **Merge this branch** (#3460, #3463). Until then, main has 1 failing pytest and 8 failing Playwright specs, and CI does not show it.
2. **#3464, before 2027-01-11:** specs that wait for "Days Until Session" without pinning the clock will fail when the session convenes.
3. Accessibility follow-ups:
   - #3459: Refresh button contrast 1.95:1 (critical).
   - #3461: sticky header height. Includes partial focus obscuring of the tracker panel at 320px.
   - #3462: the "Loaded N bills" toast overlays cards.
4. #3450: public-repo content cleanup.
5. Watch the scheduled fetch runs. Disable the workflow after sine die (2027-04-25).
