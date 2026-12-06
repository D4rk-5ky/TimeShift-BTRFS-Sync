"""Regressions for defects found while testing against real Timeshift 24.01.1.

The lab ran real Timeshift on a virtual Ubuntu-on-Btrfs system (RAID0 over two
virtual disks) reached through a real SSH server with the project's sudoers
rules. These tests pin the three fixes without needing that lab.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from timeshift_btrfs_sync import cli, commands
from timeshift_btrfs_sync.models import SnapshotMeta, SubvolumeMeta
from timeshift_btrfs_sync.sync import SyncRunSummary, _clock_skew_unsynced_snapshots, format_sync_summary


class ChildStdinTests(unittest.TestCase):
    """Children (notably ssh) must never consume the app's own stdin."""

    def test_run_local_gives_children_devnull_stdin(self):
        with patch.object(commands.subprocess, "run", wraps=subprocess.run) as run:
            result = commands.run_local(["sh", "-c", "cat; printf done"], check=True)
        self.assertEqual(result.stdout, "done")
        self.assertIs(run.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_explicit_input_is_still_delivered(self):
        result = commands.run_local(["cat"], input_text="payload")
        self.assertEqual(result.stdout, "payload")

    def test_pipeline_sender_gets_devnull_stdin(self):
        with patch.object(commands.subprocess, "Popen", wraps=subprocess.Popen) as popen:
            commands.stream_pipeline(["sh", "-c", "cat; printf x"], ["cat"], verbose=False)
        self.assertIs(popen.call_args_list[0].kwargs["stdin"], subprocess.DEVNULL)


class TerminationSignalTests(unittest.TestCase):
    """SIGTERM/SIGHUP must run the same cleanup as Ctrl+C."""

    def test_main_maps_termination_to_signal_exit_code_and_restores_handlers(self):
        before = signal.getsignal(signal.SIGTERM)

        def fake_command(_args):
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(5)
            return 0

        parser = cli.build_parser()
        with patch.object(cli, "build_parser", return_value=parser), \
                patch.object(parser, "parse_args", return_value=SimpleNamespace(func=fake_command)):
            code = cli.main([])
        self.assertEqual(code, 128 + signal.SIGTERM)
        self.assertEqual(signal.getsignal(signal.SIGTERM), before)

    def test_sigterm_during_quiet_pipeline_stops_every_child(self):
        previous = cli._install_termination_handlers()
        pids: list[int] = []
        real_popen = subprocess.Popen

        def tracking_popen(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            pids.append(process.pid)
            return process

        timer = threading.Timer(0.5, lambda: os.kill(os.getpid(), signal.SIGTERM))
        try:
            with patch.object(commands.subprocess, "Popen", side_effect=tracking_popen):
                timer.start()
                with self.assertRaises(cli.TerminationRequested):
                    commands.stream_pipeline(["sleep", "30"], ["sleep", "30"], middle_cmd=["sleep", "30"], verbose=False)
        finally:
            timer.cancel()
            for sig, handler in previous.items():
                signal.signal(sig, handler)
        self.assertEqual(len(pids), 3)
        for pid in pids:
            with self.subTest(pid=pid):
                with self.assertRaises(ChildProcessError):
                    os.waitpid(pid, os.WNOHANG)  # already reaped by the pipeline cleanup


def _snapshot(name: str, first_id: int) -> SnapshotMeta:
    snap = SnapshotMeta(name=name, path=f"/ts/{name}")
    snap.subvolumes = {
        "@": SubvolumeMeta("@", f"/ts/{name}/@", subvolume_id=first_id),
        "@home": SubvolumeMeta("@home", f"/ts/{name}/@home", subvolume_id=first_id + 1),
    }
    return snap


def _synced(names):
    return {"snapshots": {name: {"subvolumes": {"@": {"status": "ok"}, "@home": {"status": "ok"}}} for name in names}}


class ClockSkewTests(unittest.TestCase):
    """Never-backed-up snapshots created after later-named backups must be reported."""

    config = SimpleNamespace(source=SimpleNamespace(subvolumes=["@", "@home"], cache_root=None))

    def test_creation_order_inversion_is_reported(self):
        # 12-13 was taken while the clock was 8 days ahead; 12-05_19-30 was taken later.
        source = {name: _snapshot(name, first) for name, first in (
            ("2026-12-05_18-00-00", 300),   # genuinely old, pruned from the backup
            ("2026-12-13_19-00-00", 400),   # backed up, future-dated
            ("2026-12-05_19-30-00", 500),   # new data with an older name
        )}
        found = _clock_skew_unsynced_snapshots(
            self.config, _synced(["2026-12-13_19-00-00"]), source, None,
            "2026-12-13_19-00-00", {"2026-12-05_18-00-00", "2026-12-05_19-30-00"},
        )
        self.assertEqual(found, ["2026-12-05_19-30-00"])

    def test_normal_clock_reports_nothing(self):
        source = {name: _snapshot(name, first) for name, first in (
            ("2026-12-01_00-00-00", 300), ("2026-12-02_00-00-00", 400), ("2026-12-03_00-00-00", 500),
        )}
        found = _clock_skew_unsynced_snapshots(
            self.config, _synced(["2026-12-03_00-00-00"]), source, None,
            "2026-12-03_00-00-00", {"2026-12-01_00-00-00", "2026-12-02_00-00-00"},
        )
        self.assertEqual(found, [])

    def test_summary_flags_unbacked_snapshots(self):
        summary = SyncRunSummary(transferred=0, events=[], dry_run=False, skipped_by_floor=2,
                                 already_synced=0, clock_skew_skipped=["2026-12-05_19-30-00"])
        self.assertIn("NOT backed up:     1", format_sync_summary(summary))


if __name__ == "__main__":
    unittest.main()
