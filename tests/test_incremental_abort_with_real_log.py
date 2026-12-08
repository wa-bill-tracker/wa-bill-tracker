"""Incremental abort paths must still exit 1 with the real sync-log writer,
including when the log file cannot be written."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent))
import scripts.fetch_all_bills as fab
import scripts.fetch_bills_incremental as inc


class AbortWithRealLog(unittest.TestCase):
    def _run(self, extra, unwritable):
        manifest = {"bills": {"HB1": {"status": "committee"}}}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "sync-log.json").write_text("[]")
            real_open = open

            def flaky(p, *a, **k):
                if unwritable and str(p).endswith("sync-log.json") and a and "w" in a[0]:
                    raise OSError("ro")
                return real_open(p, *a, **k)

            ps = [
                patch.object(fab, "DATA_DIR", Path(tmp)),
                patch.object(inc, "load_manifest", return_value=manifest),
                patch.object(inc, "load_existing_bills", return_value=[{"id": "HB1"}]),
                patch.object(inc, "ensure_dirs"),
                patch.object(inc, "REQUEST_DELAY", 0),
                patch.object(inc, "save_bills_data"),
            ] + extra + [patch("builtins.open", side_effect=flaky)]
            for p in ps:
                p.start()
            try:
                with self.assertRaises(SystemExit) as cm:
                    inc.run_incremental()
            finally:
                for p in reversed(ps):
                    p.stop()
            self.assertEqual(cm.exception.code, 1)

    def test_tier1_exits_1(self):
        for ro in (False, True):
            self._run([patch.object(inc, "find_new_bill_numbers", return_value=list(range(60))),
                       patch.object(inc, "get_legislation_details", return_value=None)], ro)

    def test_tier2_exits_1(self):
        for ro in (False, True):
            self._run([patch.object(inc, "find_new_bill_numbers", return_value=[]),
                       patch.object(inc, "select_bills_for_refresh",
                                    return_value=[f"HB{i}" for i in range(1, 60)]),
                       patch.object(inc, "fetch_bill_by_id", return_value=None)], ro)
