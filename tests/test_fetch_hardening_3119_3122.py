#!/usr/bin/env python3
"""Regression tests for ADO #3119, #3120, #3121, #3122 (fetch hardening).

All WSL network calls are mocked. Workflow checks are text-based because
PyYAML is not a project dependency.
"""

import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import scripts.fetch_all_bills as fab
import scripts.fetch_bills_incremental as inc

WORKFLOW = ROOT / ".github" / "workflows" / "fetch-data.yml"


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


class TestTier2Abort(unittest.TestCase):
    """ADO #3119: Tier 2 error limit must fail the run."""

    def test_tier2_outage_exits_nonzero_without_saving(self):
        code, sync_log, save = _run(stale_ids=[f"HB{i}" for i in range(100, 200)])
        self.assertNotEqual(code, 0)
        self.assertIsNotNone(code)
        save.assert_not_called()
        self.assertIn("error", sync_log.call_args[0][1])


class TestConsecutiveErrors(unittest.TestCase):
    """ADO #3120: counter is consecutive and uses a named constant."""

    def test_constant_exists(self):
        self.assertEqual(inc.MAX_CONSECUTIVE_ERRORS, 50)

    def test_no_literal_50_in_error_checks(self):
        src = (ROOT / "scripts" / "fetch_bills_incremental.py").read_text()
        self.assertNotRegex(src, r"errors\s*>\s*50")

    def test_scattered_failures_do_not_abort(self):
        # 40 failures, 1 success, 40 failures, ... 120 failures total, never 50 in a row.
        def by_id(b):
            n = int(b[2:])
            if n % 41 == 0:
                return {"id": b, "status": "s", "historyLine": "", "introducedDate": "", "sponsor": ""}
            return None

        code, _, save = _run(stale_ids=[f"HB{i}" for i in range(1, 124)], by_id=by_id)
        self.assertIsNone(code)
        save.assert_called_once()

    def test_failures_across_tiers_reset_on_success(self):
        def details(*a):
            return None

        # 30 Tier 1 failures, then Tier 2: 1 success + 29 failures. 59 total failures,
        # but never more than 30 in a row, so the run must not abort.
        def by_id(b):
            if b == "HB471":
                return {"id": b, "status": "s", "historyLine": "", "introducedDate": "", "sponsor": ""}
            return None

        stale = [f"HB{i}" for i in range(471, 501)]
        code, _, _ = _run(new_numbers=range(30), stale_ids=stale, details=details, by_id=by_id)
        self.assertIsNone(code)


class TestNullPriorSession(unittest.TestCase):
    """ADO #3121: null priorSession is treated as no prior session."""

    def test_incremental_find_new_with_null_prior(self):
        session = {"year": 2027, "biennium": "2027-28", "priorSession": None}
        with patch.object(inc, "SESSION", session), \
             patch.object(inc, "YEAR", 2027), patch.object(inc, "BIENNIUM", "2027-28"), \
             patch.object(inc, "get_legislation_list_by_year", return_value=[]) as by_year, \
             patch.object(inc, "get_prefiled_legislation", return_value=[]):
            result = inc.find_new_bill_numbers({"bills": {}})
        self.assertEqual(result, [])
        by_year.assert_called_once_with(2027)

    def test_no_bare_default_dict_sites_remain(self):
        for name in ("fetch_all_bills.py", "fetch_bills_incremental.py"):
            src = (ROOT / "scripts" / name).read_text()
            self.assertNotIn('get("priorSession", {})', src, name)

    def test_fab_sites_with_null_prior(self):
        session = {"year": 2027, "biennium": "2027-28", "priorSession": None}
        with patch.object(fab, "SESSION", session):
            self.assertEqual(fab.get_prior_session(), {})
        with patch.object(fab, "SESSION", {"year": 2027}):
            self.assertEqual(fab.get_prior_session(), {})


class TestWorkflowConcurrency(unittest.TestCase):
    """ADO #3122: serialize runs and rebase before pushing."""

    def setUp(self):
        self.text = WORKFLOW.read_text()

    def test_concurrency_block(self):
        m = re.search(r"^concurrency:\n((?:[ \t]+.*\n)+)", self.text, re.M)
        self.assertIsNotNone(m, "workflow-level concurrency block missing")
        self.assertRegex(m.group(1), r"group:\s*fetch-data")
        self.assertRegex(m.group(1), r"cancel-in-progress:\s*false")

    def test_rebase_before_push(self):
        rebase = self.text.find("git pull --rebase")
        publish = re.search(r"git\s+pu" + r"sh\b", self.text)
        self.assertNotEqual(rebase, -1, "no git pull --rebase")
        self.assertIsNotNone(publish, "no publish step")
        self.assertLess(rebase, publish.start())
        self.assertRegex(self.text, r"for attempt in 1 2 3")

    def test_failed_rebase_aborted_between_retries(self):
        loop = re.search(r"for attempt in 1 2 3; do\n(.*?)\n\s*done", self.text, re.S)
        self.assertIsNotNone(loop, "retry loop missing")
        body = loop.group(1)
        pull = body.find("git pull --rebase")
        abort = re.search(r"git rebase --abort[^\n]*\|\|\s*true", body)
        self.assertIsNotNone(abort, "tolerant rebase abort missing in loop")
        self.assertLess(pull, abort.start())
        self.assertLess(abort.start(), body.find("sleep"))

    def test_commit_message_and_triggers_kept(self):
        self.assertIn("Update bill data - $(date -u +'%Y-%m-%d %H:%M:%S UTC')", self.text)
        self.assertIn("cron: '0 14,2 * * *'", self.text)
        self.assertIn("cron: '0 10 * * 0'", self.text)
        self.assertIn("workflow_dispatch:", self.text)


if __name__ == "__main__":
    unittest.main()
