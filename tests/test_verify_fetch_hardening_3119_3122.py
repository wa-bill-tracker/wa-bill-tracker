#!/usr/bin/env python3
"""Independent verification tests for ADO #3119-#3122.

Adds what the developer tests do not: exact off-by-one at the error limit,
Tier 1 abort behavior, Tier 1 success then Tier 2 outage, null priorSession
through build_bill_dict and the full-fetch roster path, and a behavioral
run of the workflow publish step under `bash -e` with stub git/sleep.
No network. No real git commands are executed.
"""

import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import scripts.fetch_all_bills as fab
import scripts.fetch_bills_incremental as inc

WORKFLOW = ROOT / ".github" / "workflows" / "fetch-data.yml"
LIMIT = inc.MAX_CONSECUTIVE_ERRORS
OK = {"id": "x", "status": "s", "historyLine": "", "introducedDate": "", "sponsor": ""}


def _run(new_numbers=(), stale_ids=(), details=None, by_id=None):
    manifest = {"bills": {"HB1": {"status": "committee"}}}
    with patch.object(inc, "load_manifest", return_value=manifest), \
         patch.object(inc, "load_existing_bills", return_value=[{"id": "HB1"}]), \
         patch.object(inc, "ensure_dirs"), \
         patch.object(inc, "REQUEST_DELAY", 0), \
         patch.object(inc, "find_new_bill_numbers", return_value=list(new_numbers)), \
         patch.object(inc, "select_bills_for_refresh", return_value=list(stale_ids)), \
         patch.object(inc, "get_legislation_details", side_effect=details or (lambda *a: None)), \
         patch.object(inc, "fetch_bill_by_id", side_effect=by_id or (lambda b: None)), \
         patch.object(inc, "fetch_hearings_for_bills"), \
         patch.object(inc, "create_stats_file"), \
         patch.object(inc, "save_manifest"), \
         patch.object(inc, "create_sync_log") as sync_log, \
         patch.object(inc, "save_bills_data") as save:
        try:
            inc.run_incremental()
            code = None
        except SystemExit as e:
            code = e.code
    return code, sync_log, save


class TestErrorLimitBoundary(unittest.TestCase):
    def test_exactly_limit_failures_in_tier2_does_not_abort(self):
        code, _, _ = _run(stale_ids=[f"HB{i}" for i in range(LIMIT)])
        self.assertIsNone(code)

    def test_limit_plus_one_failures_in_tier2_aborts_nonzero(self):
        code, sync_log, save = _run(stale_ids=[f"HB{i}" for i in range(LIMIT + 1)])
        self.assertEqual(code, 1)
        save.assert_not_called()
        self.assertIn("error", sync_log.call_args[0][1])

    def test_exactly_limit_failures_in_tier1_does_not_abort(self):
        code, _, _ = _run(new_numbers=range(LIMIT))
        self.assertIsNone(code)

    def test_limit_plus_one_failures_in_tier1_aborts_nonzero(self):
        code, sync_log, save = _run(new_numbers=range(LIMIT + 1))
        self.assertEqual(code, 1)
        save.assert_not_called()
        self.assertIn("error", sync_log.call_args[0][1])

    def test_tier1_success_then_tier2_outage_aborts_without_saving(self):
        def details(*a):
            return {"bill_id": "HB 9001", "status": "x", "history_line": ""}

        with patch.object(inc, "build_bill_dict", return_value={"id": "HB9001"}):
            code, sync_log, save = _run(
                new_numbers=[9001], details=details,
                stale_ids=[f"HB{i}" for i in range(LIMIT + 1)])
        self.assertEqual(code, 1)
        save.assert_not_called()

    def test_tier1_failures_carry_into_tier2_streak(self):
        # 30 consecutive Tier 1 failures then 21 Tier 2 failures = 51 in a row.
        code, _, save = _run(new_numbers=range(30),
                             stale_ids=[f"HB{i}" for i in range(21)])
        self.assertEqual(code, 1)
        save.assert_not_called()


class TestNullPriorSessionFullPath(unittest.TestCase):
    CASES = {
        "null": {"year": 2027, "biennium": "2027-28", "priorSession": None},
        "missing": {"year": 2027, "biennium": "2027-28"},
    }

    def test_build_bill_dict_null_or_missing_prior(self):
        for label, session in self.CASES.items():
            with self.subTest(case=label), \
                 patch.object(fab, "SESSION", session), \
                 patch.object(fab, "YEAR", 2027), \
                 patch.object(fab, "BIENNIUM", "2027-28"), \
                 patch.object(fab, "normalize_status", return_value="enacted"):
                bill = fab.build_bill_dict(
                    {"bill_id": "HB 1001", "status": "x", "history_line": "signed"}, "House")
                self.assertEqual(bill["session"], "2027")

    def test_fetch_all_bills_roster_skips_prior_year_with_null_prior(self):
        for label, session in self.CASES.items():
            calls = []

            def by_year(y):
                calls.append(y)
                return []

            with self.subTest(case=label), \
                 patch.object(fab, "SESSION", session), \
                 patch.object(fab, "YEAR", 2027), \
                 patch.object(fab, "BIENNIUM", "2027-28"), \
                 patch.object(fab, "get_legislation_list_by_year", side_effect=by_year), \
                 patch.object(fab, "get_prefiled_legislation", return_value=[]):
                try:
                    fab.fetch_all_bills()
                except SystemExit:
                    pass
            self.assertEqual(calls, [2027], label)

    def test_incremental_find_new_missing_key(self):
        calls = []
        with patch.object(inc, "SESSION", {"year": 2027, "biennium": "2027-28"}), \
             patch.object(inc, "YEAR", 2027), patch.object(inc, "BIENNIUM", "2027-28"), \
             patch.object(inc, "get_legislation_list_by_year",
                          side_effect=lambda y: calls.append(y) or []), \
             patch.object(inc, "get_prefiled_legislation", return_value=[]):
            inc.find_new_bill_numbers({"bills": {}})
        self.assertEqual(calls, [2027])


def _publish_script():
    text = WORKFLOW.read_text()
    m = re.search(r"- name: Commit and push changes\n\s+run: \|\n((?:\s{10}.*\n|\n)+)", text)
    assert m, "publish step not found"
    return "\n".join(line[10:] for line in m.group(1).splitlines())


class TestPublishStepBehavior(unittest.TestCase):
    """Run the real step text under `bash -e` against a stub git."""

    def _run(self, pull_rc, push_rcs, staged_rc=1):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            log = d / "calls.log"
            state = d / "pushn"
            stub = d / "git"
            stub.write_text(
                "#!/bin/bash\n"
                f'echo "$*" >> {log}\n'
                'case "$1" in\n'
                f'  pull) exit {pull_rc};;\n'
                f'  diff) exit {staged_rc};;\n'
                '  push)\n'
                f'    n=$(cat {state} 2>/dev/null || echo 0); echo $((n+1)) > {state}\n'
                f'    rcs=({" ".join(map(str, push_rcs))}); exit ${{rcs[$n]:-0}};;\n'
                '  *) exit 0;;\n'
                'esac\n')
            sleep = d / "sleep"
            sleep.write_text("#!/bin/bash\nexit 0\n")
            for p in (stub, sleep):
                p.chmod(p.stat().st_mode | stat.S_IEXEC)
            script = d / "step.sh"
            script.write_text(_publish_script())
            env = {**os.environ, "PATH": f"{d}:/usr/bin:/bin"}
            r = subprocess.run(["bash", "-e", str(script)], env=env,
                               capture_output=True, text=True, timeout=30)
            calls = log.read_text().splitlines() if log.exists() else []
            return r.returncode, calls

    def test_success_first_try(self):
        rc, calls = self._run(0, [0])
        self.assertEqual(rc, 0)
        self.assertEqual(sum(c.startswith("push") for c in calls), 1)

    def test_push_race_then_success_retries(self):
        rc, calls = self._run(0, [1, 0])
        self.assertEqual(rc, 0)
        self.assertEqual(sum(c.startswith("push") for c in calls), 2)

    def test_persistent_push_failure_exits_nonzero_after_three(self):
        rc, calls = self._run(0, [1, 1, 1, 1])
        self.assertNotEqual(rc, 0)
        self.assertEqual(sum(c.startswith("push") for c in calls), 3)

    def test_persistent_rebase_failure_exits_nonzero_and_never_pushes(self):
        rc, calls = self._run(1, [0])
        self.assertNotEqual(rc, 0)
        self.assertEqual(sum(c.startswith("push") for c in calls), 0)
        self.assertEqual(sum(c.startswith("pull") for c in calls), 3)

    def test_no_changes_skips_commit_and_succeeds(self):
        rc, calls = self._run(0, [0], staged_rc=0)
        self.assertEqual(rc, 0)
        self.assertFalse(any(c.startswith("commit") for c in calls))

    def test_changes_are_committed_before_pull(self):
        _, calls = self._run(0, [0], staged_rc=1)
        verbs = [c.split()[0] for c in calls]
        self.assertLess(verbs.index("commit"), verbs.index("pull"))


if __name__ == "__main__":
    unittest.main()
