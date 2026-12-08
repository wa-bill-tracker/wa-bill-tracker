#!/usr/bin/env python3
"""Regression tests for ADO #3451: the sync log must tolerate any on-disk format.

data/sync-log.json was a bare list, which made create_sync_log raise at the
end of an otherwise successful fetch and fail the whole run.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import scripts.fetch_all_bills as fab


def _bill(n):
    return {
        "id": f"HB{n}", "billNumber": n, "biennium": "2027-28",
        "status": "introduced", "title": f"Bill {n}", "agency": "House",
        "introducedDate": "2026-12-07", "sponsor": "Smith",
    }


class SyncLogFormatTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)
        self.log_file = self.data / "sync-log.json"
        patcher = patch.object(fab, "DATA_DIR", self.data)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write(self, text):
        self.log_file.write_text(text)

    def _read(self):
        return json.loads(self.log_file.read_text())

    def test_missing_file(self):
        fab.create_sync_log(3)
        logs = self._read()["logs"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["billsCount"], 3)

    def test_empty_list(self):
        self._write("[]")
        fab.create_sync_log(3)
        self.assertEqual(len(self._read()["logs"]), 1)

    def test_list_entries_are_kept(self):
        self._write(json.dumps([{"status": "old", "billsCount": 1}]))
        fab.create_sync_log(2)
        logs = self._read()["logs"]
        self.assertEqual([e["status"] for e in logs], ["success", "old"])

    def test_dict_with_logs(self):
        self._write(json.dumps({"logs": [{"status": "old"}]}))
        fab.create_sync_log(2)
        self.assertEqual([e["status"] for e in self._read()["logs"]], ["success", "old"])

    def test_invalid_json(self):
        self._write("{not json")
        fab.create_sync_log(2)
        self.assertEqual(len(self._read()["logs"]), 1)

    def test_dict_without_logs(self):
        self._write(json.dumps({"other": 1}))
        fab.create_sync_log(2)
        self.assertEqual(len(self._read()["logs"]), 1)

    def test_logs_value_not_a_list(self):
        self._write(json.dumps({"logs": "oops"}))
        fab.create_sync_log(2)
        self.assertEqual(len(self._read()["logs"]), 1)

    def test_non_dict_entries_are_dropped(self):
        self._write(json.dumps([1, "x", {"status": "old"}]))
        fab.create_sync_log(2)
        self.assertEqual([e["status"] for e in self._read()["logs"]], ["success", "old"])

    def test_capped_at_100_newest_first(self):
        self._write(json.dumps([{"status": f"e{i}"} for i in range(150)]))
        fab.create_sync_log(2, "latest")
        logs = self._read()["logs"]
        self.assertEqual(len(logs), 100)
        self.assertEqual(logs[0]["status"], "latest")
        self.assertEqual(logs[1]["status"], "e0")

    def test_write_failure_does_not_raise(self):
        with patch("builtins.open", side_effect=OSError("disk full")):
            fab.create_sync_log(2)  # must not raise


class MainSyncLogTests(unittest.TestCase):
    def _run_main(self, data, **patches):
        with patch.object(fab, "DATA_DIR", data), \
             patch.object(fab, "DEBUG_DIR", data / "debug"), \
             patch.object(fab, "fetch_all_bills", **patches):
            fab.main()

    def test_main_succeeds_with_list_format_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "sync-log.json").write_text("[]")
            bills = [_bill(n) for n in range(1, 4)]
            self._run_main(data, return_value=bills)  # no SystemExit
            log = json.loads((data / "sync-log.json").read_text())
            self.assertIsInstance(log, dict)
            self.assertEqual(log["logs"][0]["status"], "success")
            self.assertEqual(log["logs"][0]["billsCount"], 3)
            self.assertEqual(len(json.loads((data / "bills.json").read_text())["bills"]), 3)

    def test_main_succeeds_when_log_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            real_open = open

            def flaky(path, *a, **k):
                if str(path).endswith("sync-log.json") and a and "w" in a[0]:
                    raise OSError("read-only")
                return real_open(path, *a, **k)

            with patch("builtins.open", side_effect=flaky):
                self._run_main(data, return_value=[_bill(1)])  # no SystemExit

    def test_original_error_is_not_masked(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "sync-log.json").write_text("[]")
            with self.assertRaises(SystemExit) as cm:
                self._run_main(data, side_effect=RuntimeError("api down"))
            self.assertEqual(cm.exception.code, 1)
            log = json.loads((data / "sync-log.json").read_text())
            self.assertIn("api down", log["logs"][0]["status"])


if __name__ == "__main__":
    unittest.main()
