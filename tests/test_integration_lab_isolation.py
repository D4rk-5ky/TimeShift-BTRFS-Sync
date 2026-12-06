"""Keep the real-Timeshift integration lab separate from the unit suite.

The unit tests in tests/*.py must keep running in ordinary containers (for
example ChatGPT/Codex) without root, Btrfs, Timeshift, SSH or sudo. The lab in
tests/integration needs all of those and must only ever run on explicit opt-in.
These checks need only Python and bash.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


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


def _bash(script: str, *, env: dict[str, str] | None = None, stub_dir: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Source lab_common.sh in a fresh bash and run SCRIPT; never needs root."""

    environment = {key: value for key, value in os.environ.items() if not key.startswith("TS_")}
    environment.update(env or {})
    if stub_dir is not None:
        environment["PATH"] = f"{stub_dir}:{environment.get('PATH', '/usr/bin:/bin')}"
    return subprocess.run(
        ["bash", "-c", f'. "{LAB_DIR}/lab_common.sh"; {script}'],
        env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False,
    )


def _stub(directory: Path, name: str, body: str) -> None:
    path = directory / name
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)


@unittest.skipUnless(shutil.which("bash") and shutil.which("realpath"), "bash and realpath are needed")
class LabPathSafetyTests(unittest.TestCase):
    """A mistyped TS_LAB_DIR or TS_LAB_ROOT must never be emptied, mounted over or deleted."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()

    def test_unsafe_spellings_are_refused_after_resolution(self) -> None:
        link = self.base / "link-to-tmp"
        link.symlink_to("/tmp")
        for path in ("/", "/tmp", "/tmp/", "//tmp", "/tmp/.", "/var/tmp/", "/var/tmp/x/..", "/home/example_user",
                     "/home/example_user/..", "/etc/lab", "/usr/local", "relative/lab", str(link)):
            with self.subTest(path=path):
                result = _bash(f'lab_unsafe_reason "{path}"')
                self.assertEqual(result.returncode, 0, f"{path} was accepted")

    def test_dedicated_lab_paths_are_accepted(self) -> None:
        for path in ("/var/tmp/ts-btrfs-lab", "/srv/ts-btrfs-lab-root", str(self.base / "lab")):
            with self.subTest(path=path):
                self.assertEqual(_bash(f'lab_unsafe_reason "{path}"').returncode, 1)

    def test_purge_never_deletes_unsafe_or_unmarked_folders(self) -> None:
        stubs = self.base / "bin"
        stubs.mkdir()
        calls = self.base / "rm-calls"
        _stub(stubs, "rm", f'echo "rm $*" >> "{calls}"')
        unmarked = self.base / "unmarked"
        unmarked.mkdir()
        (unmarked / "keep.txt").write_text("user data")
        recorded = self.base / "still-recorded"
        recorded.mkdir()
        (recorded / ".ts-btrfs-lab-dir").write_text("marker")
        (recorded / "lab-state.env").write_text("LAB_ZRAM1=1\n")
        for lab_dir in ("/tmp/", "//tmp", "/tmp/.", "/var/tmp/", "/home/example_user/..", str(unmarked), str(recorded)):
            with self.subTest(lab_dir=lab_dir):
                result = _bash("lab_purge_dir", env={"TS_LAB_DIR": lab_dir}, stub_dir=stubs)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn("refusing to purge", result.stderr)
        self.assertFalse(calls.exists(), calls.read_text() if calls.exists() else "")
        self.assertTrue((unmarked / "keep.txt").exists())

    def test_purge_removes_a_marked_lab_folder(self) -> None:
        lab = self.base / "lab"
        (lab / "img").mkdir(parents=True)
        (lab / ".ts-btrfs-lab-dir").write_text("marker")
        result = _bash("lab_purge_dir", env={"TS_LAB_DIR": str(lab)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(lab.exists())

    def test_setup_refuses_foreign_non_empty_folders(self) -> None:
        foreign = self.base / "foreign"
        foreign.mkdir()
        (foreign / "notes.txt").write_text("user data")
        result = _bash("lab_check_dirs_for_setup",
                       env={"TS_LAB_DIR": str(foreign), "TS_LAB_ROOT": str(self.base / "root")})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not created by this lab", result.stderr)
        busy_root = self.base / "busy-root"
        busy_root.mkdir()
        (busy_root / "file").write_text("x")
        result = _bash("lab_check_dirs_for_setup",
                       env={"TS_LAB_DIR": str(self.base / "new-lab"), "TS_LAB_ROOT": str(busy_root)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("TS_LAB_ROOT", result.stderr)
        result = _bash("lab_check_dirs_for_setup",
                       env={"TS_LAB_DIR": str(self.base / "new-lab"), "TS_LAB_ROOT": str(self.base / "new-root")})
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("bash") and shutil.which("realpath"), "bash and realpath are needed")
class LabTeardownVerificationTests(unittest.TestCase):
    """Teardown may report success and forget its record only when everything is really gone."""

    def run_release(self, *, still_mounted: bool) -> tuple[subprocess.CompletedProcess[str], Path]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        lab, root, stubs = base / "lab", base / "root", base / "bin"
        for directory in (lab, root, stubs):
            directory.mkdir()
        state = lab / "lab-state.env"
        state.write_text(f"LAB_ROOT_RECORDED={root}\n")
        # mountpoint: exit 0 means "is a mount point". umount always fails.
        _stub(stubs, "mountpoint", "exit 0" if still_mounted else "exit 1")
        _stub(stubs, "umount", "exit 32")
        result = _bash("lab_release_resources", env={"TS_LAB_DIR": str(lab), "TS_LAB_ROOT": str(root)}, stub_dir=stubs)
        return result, state

    def test_failed_unmount_is_reported_and_the_record_is_kept(self) -> None:
        result, state = self.run_release(still_mounted=True)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("TEARDOWN INCOMPLETE", result.stderr)
        self.assertIn("mounts at or below", result.stderr)
        self.assertNotIn("verified gone", result.stdout)
        self.assertTrue(state.exists())

    def test_verified_teardown_removes_the_record(self) -> None:
        result, state = self.run_release(still_mounted=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("verified gone", result.stdout)
        self.assertFalse(state.exists())

    def test_teardown_script_fails_when_release_fails(self) -> None:
        text = (LAB_DIR / "teardown_timeshift_lab.sh").read_text(encoding="utf-8")
        self.assertIn("lab_release_resources || exit 1", text)
        self.assertIn("lab_purge_dir || exit 1", text)


class LabWrapperTeardownTests(unittest.TestCase):
    def load_wrapper(self):
        spec = importlib.util.spec_from_file_location("ts_lab_wrapper_under_test", LAB_DIR / "test_timeshift_lab.py")
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        return module

    def test_failed_setup_still_runs_requested_teardown(self) -> None:
        module = self.load_wrapper()
        case = module.RealTimeshiftLabTests("test_all_real_timeshift_scenarios")
        calls: list[str] = []

        def fake_run(name, *args, timeout):
            calls.append(name)
            code = 1 if name == "setup_timeshift_lab.sh" else 0
            return subprocess.CompletedProcess([name], code, stdout=f"{name} output\n")

        with patch.object(case, "run_script", side_effect=fake_run), patch.dict(os.environ, {"TS_LAB_TEARDOWN": "1"}):
            with self.assertRaises(AssertionError):
                case.test_all_real_timeshift_scenarios()
        self.assertEqual(calls, ["setup_timeshift_lab.sh", "teardown_timeshift_lab.sh"])

    def test_incomplete_teardown_fails_an_otherwise_passing_run(self) -> None:
        module = self.load_wrapper()
        case = module.RealTimeshiftLabTests("test_all_real_timeshift_scenarios")

        def fake_run(name, *args, timeout):
            if name == "run_timeshift_scenarios.sh":
                return subprocess.CompletedProcess([name], 0, stdout="RESULT: 22 passed, 0 failed\n")
            return subprocess.CompletedProcess([name], 1 if name.startswith("teardown") else 0, stdout="x\n")

        with patch.object(case, "run_script", side_effect=fake_run), patch.dict(os.environ, {"TS_LAB_TEARDOWN": "1"}):
            with self.assertRaisesRegex(AssertionError, "teardown left resources"):
                case.test_all_real_timeshift_scenarios()


if __name__ == "__main__":
    unittest.main()
