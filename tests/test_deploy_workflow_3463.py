#!/usr/bin/env python3
"""Regression test for ADO #3463: the deploy workflow must not swallow
pytest failures. Workflow checks are text-based because PyYAML is not a
project dependency.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yml"


class TestDeployRunsTestsStrictly(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text()

    def test_pytest_command_present(self):
        self.assertRegex(self.text, r"python -m pytest\b")

    def test_pytest_failure_not_masked(self):
        for line in self.text.splitlines():
            if "pytest" in line and not line.lstrip().startswith("pip "):
                self.assertNotRegex(
                    line,
                    r"\|\|",
                    f"pytest must not be followed by '||' (masks failures): {line.strip()}",
                )

    def test_no_warning_echo_fallback(self):
        self.assertNotIn("Tests completed with warnings", self.text)

    def test_no_continue_on_error_in_test_job(self):
        self.assertIsNone(re.search(r"continue-on-error:\s*true", self.text))

    def test_deploy_job_needs_test(self):
        idx = self.text.find("\n  deploy:\n")
        self.assertNotEqual(idx, -1, "deploy job missing")
        self.assertRegex(self.text[idx:], r"(?m)^    needs:\s*test\s*$")


if __name__ == "__main__":
    unittest.main()
