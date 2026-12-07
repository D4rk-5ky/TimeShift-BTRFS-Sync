"""Regression tests for 0.2.17: one SSH session starts a sync.

Before 0.2.17 a sync in SSH mode opened three sessions before any work:
``printf connected``, the source path preflight and the source inventory. They
are now one session that keeps each check and its specific error. These tests
run the real combined script through ``sh`` behind a fake SSH source with fake
``btrfs`` and ``timeshift`` commands, so no root, SSH or Btrfs is needed.
"""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from timeshift_btrfs_sync import inventory, preflight, sync
from timeshift_btrfs_sync.commands import CommandError, Completed
from timeshift_btrfs_sync.config import load_config

import test_source_inventory as inventory_harness

NAME = "2026-12-01_10-00-00"


class ScriptSource:
    """An SSH-looking source that runs each command locally with ``sh`` and counts it."""

    uses_ssh = True
    location = "remote"

    def __init__(self, *, banner: str = "") -> None:
        self.banner = banner
        self.calls: list[str] = []

    def run(self, command: str, **_kwargs) -> Completed:
        self.calls.append(command)
        done = subprocess.run(["sh", "-c", command], capture_output=True, text=True, check=False)
        return Completed(done.returncode, self.banner + done.stdout, done.stderr)


class StartupSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.snapshots = base / "top" / "timeshift-btrfs" / "snapshots"
        (self.snapshots / NAME / "@").mkdir(parents=True)
        (self.snapshots / NAME / "info.json").write_text('{"tags": "D", "type": "btrfs"}')
        self.cache = base / "top" / "cache"
        self.cache.mkdir(parents=True)
        self.log = base / "commands.log"
        self.btrfs = base / "btrfs"
        self.timeshift = base / "timeshift"
        self.snapshot_ok = True
        self.write_fakes()
        self.config = load_config("timeshift_btrfs_sync/data/config.example.toml")
        self.config.source.snapshot_root = str(self.snapshots)
        self.config.source.cache_root = str(self.cache)
        self.config.source.sudo = ""
        self.config.source.btrfs_command = str(self.btrfs)
        self.config.source.timeshift_command = str(self.timeshift)

    def write_fakes(self) -> None:
        log = shlex.quote(str(self.log))
        snapshots, cache = shlex.quote(str(self.snapshots)), shlex.quote(str(self.cache))
        list_o_status = 0 if self.snapshot_ok else 1
        self.btrfs.write_text(f"""#!/bin/sh
echo "btrfs $*" >> {log}
case "$*" in
  "subvolume list -o "{snapshots}) exit {list_o_status} ;;
  "filesystem df "*) exit {list_o_status} ;;
  "subvolume show "{cache}) printf '%s\\n\\tName: cache\\n\\tUUID: cache-uuid\\n\\tSubvolume ID: 300\\n\\tFlags: -\\n' "$3" ;;
  "subvolume list -u -q -R -o "{snapshots})
    echo "ID 301 gen 1 top level 5 parent_uuid - received_uuid - uuid snap-uuid path top/timeshift-btrfs/snapshots/{NAME}/@" ;;
  "subvolume list -p -u -q -R "*)
    echo "ID 301 gen 1 parent 5 top level 5 parent_uuid - received_uuid - uuid snap-uuid path top/timeshift-btrfs/snapshots/{NAME}/@" ;;
  "subvolume list -r "*) ;;
  "subvolume list -u -q -R -o "{cache}) ;;
  *) echo "unexpected btrfs $*" >&2; exit 2 ;;
esac
""")
        self.timeshift.write_text(f"""#!/bin/sh
echo "timeshift $*" >> {log}
printf 'Num     Name                 Tags  Description\\n0    >  {NAME}  D\\n'
""")
        for fake in (self.btrfs, self.timeshift):
            fake.chmod(0o755)

    def run_startup(self, source: ScriptSource) -> inventory.SourceStartupRead:
        script, _invalid = preflight.source_path_check_script(self.config, dry_run=True)
        return inventory.build_source_inventory_with_startup_checks(
            source,
            snapshot_root=self.config.source.snapshot_root,
            cache_root=self.config.source.cache_root,
            sudo="",
            btrfs_command=str(self.btrfs),
            timeshift_command=str(self.timeshift),
            path_check_script=script,
        )

    def test_connection_paths_and_inventory_in_one_session(self) -> None:
        source = ScriptSource()
        startup = self.run_startup(source)
        self.assertEqual(len(source.calls), 1, "one SSH session for the whole start of a sync")
        self.assertTrue(source.calls[0].startswith("sh -c ") and "TSBTRFS_CONNECTED" in source.calls[0])
        checks = preflight.parse_source_path_checks(
            self.config, "remote", startup.path_check_returncode, startup.path_check_stdout, "",
            cache_path_invalid=False,
        )
        self.assertEqual({check.label: check.ok for check in checks},
                         {"source.snapshot_root": True, "source.cache_root": True})
        self.assertIsNotNone(startup.inventory)
        self.assertIn(NAME, startup.inventory.timeshift_output)
        self.assertIn(f"{self.snapshots}/{NAME}/@", startup.inventory.snapshot_index.by_path)
        self.assertIn(NAME, startup.inventory.snapshot_info_json)

    def test_failed_path_check_stops_before_any_inventory_read(self) -> None:
        self.snapshot_ok = False
        self.write_fakes()
        source = ScriptSource()
        startup = self.run_startup(source)
        self.assertIsNone(startup.inventory)
        checks = preflight.parse_source_path_checks(
            self.config, "remote", startup.path_check_returncode, startup.path_check_stdout, "",
            cache_path_invalid=False,
        )
        self.assertFalse(next(check for check in checks if check.label == "source.snapshot_root").ok)
        commands = self.log.read_text()
        self.assertNotIn("timeshift --list", commands)
        self.assertNotIn("subvolume list -p", commands)
        self.assertEqual(len(source.calls), 1)

    def test_login_banner_before_the_marker_is_reported(self) -> None:
        with self.assertRaisesRegex(CommandError, "login banner"):
            self.run_startup(ScriptSource(banner="Welcome to example-host\n"))

    def test_ssh_failure_is_a_command_error(self) -> None:
        source = Mock(uses_ssh=True, location="remote")
        source.run.return_value = Completed(255, "", "ssh: connect to host example-host port 22: Connection refused")
        with self.assertRaises(CommandError) as raised:
            self.run_startup(source)
        self.assertEqual(raised.exception.returncode, 255)
        self.assertIn("Connection refused", str(raised.exception))


class SyncStartTests(unittest.TestCase):
    def test_sync_uses_the_startup_session_instead_of_three(self) -> None:
        kept = "2026-10-12_12-00-00"
        source = inventory_harness.FakeSource(Completed(0, "", ""))
        source.test = Mock()
        source.run = Mock(return_value=inventory_harness.startup_reply(
            inventory_harness.wait_inventory_reply(0, f"{kept} D", rows=((kept, "daily"),)),
        ))
        with tempfile.TemporaryDirectory() as tmp:
            config = load_config("timeshift_btrfs_sync/data/config.example.toml")
            config.source.snapshot_root = "/snapshots"
            config.source.cache_root = "/cache"
            config.source.subvolumes = ["@"]
            config.source.verify_subvolumes_at_discovery = True
            config.source.source_change_retry_count = 0
            config.manual_snapshot.enabled = False
            config.destination.target_root = Path(tmp) / "target"
            config.state_file = Path(tmp) / "state.json"
            empty_destination = inventory.BtrfsIndex(str(config.destination.target_root / "snapshots"), "local")
            with patch.object(sync.SourceRunner, "from_config", return_value=source), \
                    patch.object(sync.preflight, "check_required_sync_paths") as path_preflight, \
                    patch.object(sync.inventory, "build_local_btrfs_index", return_value=empty_destination), \
                    patch.object(sync, "_recover_stale_state_snapshots_missing_from_source", return_value=0), \
                    patch.object(sync, "_verify_sync_viability_before_manual_snapshot"), \
                    patch.object(sync, "_maybe_create_manual_snapshot", return_value=False), \
                    patch.object(sync, "refresh_state_metadata_and_report", return_value=0), \
                    patch.object(sync, "_select_parent", return_value=(None, None)), \
                    patch.object(sync, "stream_pipeline"), redirect_stdout(io.StringIO()) as output:
                sync.sync_once(config, {}, dry_run=True)
        source.test.assert_not_called()
        self.assertEqual(source.run.call_count, 1, "connection check, path preflight and inventory share one session")
        self.assertIn("TSBTRFS_CONNECTED", source.run.call_args_list[0].args[0])
        results = path_preflight.call_args.kwargs["source_results"]
        self.assertEqual({item.label for item in results}, {"source.snapshot_root", "source.cache_root"})
        self.assertIn("Using the source inventory read in the SSH startup session", output.getvalue())


if __name__ == "__main__":
    unittest.main()
