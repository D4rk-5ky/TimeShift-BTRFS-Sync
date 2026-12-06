"""Opt-in wrapper that runs the real-Timeshift integration lab.

Skipped by default, so a plain ``python3 -m pytest`` (and ChatGPT/Codex-style
containers) never touch block devices, mounts, packages or sshd. To run it on
a disposable VM or CI runner, as root:

    TS_BTRFS_INTEGRATION=1 python3 -m pytest -q tests/integration

It builds a fresh lab (setup_timeshift_lab.sh), runs every scenario
(run_timeshift_scenarios.sh) and leaves the lab up for inspection unless
TS_LAB_TEARDOWN=1 is set. See tests/integration/README.md.
"""

from __future__ import annotations

import os
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPTED_IN = os.environ.get("TS_BTRFS_INTEGRATION") == "1"
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


@unittest.skipUnless(OPTED_IN, "real-Timeshift lab is opt-in: set TS_BTRFS_INTEGRATION=1 on a disposable VM")
@unittest.skipUnless(IS_ROOT, "real-Timeshift lab needs root")
class RealTimeshiftLabTests(unittest.TestCase):
    def run_script(self, name: str, *args: str, timeout: int) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            ["bash", str(HERE / name), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=timeout,
            check=False,
        )
        print(result.stdout)
        return result

    def test_all_real_timeshift_scenarios(self) -> None:
        # Setup is inside the try: a setup that fails half-way has already
        # created devices, mounts or processes, and TS_LAB_TEARDOWN=1 must
        # remove them too.
        scenarios_passed = False
        try:
            setup = self.run_script("setup_timeshift_lab.sh", timeout=3600)
            self.assertEqual(setup.returncode, 0, setup.stdout[-3000:])
            run = self.run_script("run_timeshift_scenarios.sh", timeout=3600)
            self.assertIn("RESULT:", run.stdout)
            self.assertIn(" 0 failed", run.stdout.splitlines()[-1], run.stdout[-5000:])
            self.assertEqual(run.returncode, 0)
            scenarios_passed = True
        finally:
            if os.environ.get("TS_LAB_TEARDOWN") == "1":
                teardown = self.run_script("teardown_timeshift_lab.sh", timeout=600)
                # Report an incomplete teardown, without hiding an earlier failure.
                if teardown.returncode != 0 and scenarios_passed:
                    self.fail("lab teardown left resources behind:\n" + teardown.stdout[-3000:])


if __name__ == "__main__":
    unittest.main()
