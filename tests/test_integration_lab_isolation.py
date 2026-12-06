"""Keep the real-Timeshift integration lab separate from the unit suite.

The unit tests in tests/*.py must keep running in ordinary containers (for
example ChatGPT/Codex) without root, Btrfs, Timeshift, SSH or sudo. The lab in
tests/integration needs all of those and must only ever run on explicit opt-in.
These checks need only Python and bash.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = PROJECT_ROOT / "tests"
LAB_DIR = TESTS_DIR / "integration"
LAB_ENTRY_SCRIPTS = (
    "setup_timeshift_lab.sh",
    "run_timeshift_scenarios.sh",
    "teardown_timeshift_lab.sh",
)


class IntegrationLabIsolationTests(unittest.TestCase):
    def test_unit_tests_do_not_use_the_lab(self) -> None:
        for path in sorted(TESTS_DIR.glob("test_*.py")):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotRegex(text, r"(?m)^\s*(from|import)\s+.*integration")
                if path.name != Path(__file__).name:
                    self.assertNotIn("TS_BTRFS_INTEGRATION", text)

    def test_privileged_scripts_check_opt_in_before_anything_else(self) -> None:
        for name in LAB_ENTRY_SCRIPTS:
            lines = [
                line.strip()
                for line in (LAB_DIR / name).read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.strip().startswith("#")
            ]
            body = [line for line in lines if not line.startswith(("set ", ". "))]
            with self.subTest(script=name):
                self.assertEqual(body[0], "lab_require_opt_in")
                self.assertEqual(body[1], "lab_require_root")

    @unittest.skipUnless(shutil.which("bash"), "bash is not installed")
    def test_scripts_refuse_without_opt_in_and_change_nothing(self) -> None:
        env = {key: value for key, value in os.environ.items() if not key.startswith("TS_")}
        env["TS_LAB_DIR"] = str(PROJECT_ROOT / "never-created-lab-dir")
        for name in LAB_ENTRY_SCRIPTS:
            with self.subTest(script=name):
                result = subprocess.run(
                    ["bash", str(LAB_DIR / name)],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("TS_BTRFS_INTEGRATION=1", result.stderr)
        self.assertFalse((PROJECT_ROOT / "never-created-lab-dir").exists())

    def test_lab_wrapper_is_skipped_by_default(self) -> None:
        text = (LAB_DIR / "test_timeshift_lab.py").read_text(encoding="utf-8")
        self.assertIn('os.environ.get("TS_BTRFS_INTEGRATION") == "1"', text)
        self.assertIn("@unittest.skipUnless(OPTED_IN", text)
        self.assertIn("@unittest.skipUnless(IS_ROOT", text)

    def test_lab_ships_no_keys_secrets_or_machine_specific_paths(self) -> None:
        for path in sorted(LAB_DIR.iterdir()):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.name):
                self.assertNotRegex(text, r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
                self.assertNotRegex(text, r"/home/(?!example_user\b|\$)[A-Za-z0-9._-]+")
                self.assertIsNone(re.search(r"(?i)password\s*=\s*['\"][^'\"]+", text))
                self.assertNotRegex(path.name, r"^(id_|.*\.pem$|.*\.key$)")


if __name__ == "__main__":
    unittest.main()
