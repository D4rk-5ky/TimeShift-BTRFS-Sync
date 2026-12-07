"""Regressions for defects found in the 0.2.12 full code review.

Each test reproduces a confirmed failure of 0.2.11 (also reproduced end to end
on a real loopback Btrfs filesystem during the review) and pins the fix.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from timeshift_btrfs_sync import inventory, restore, state as state_mod
from timeshift_btrfs_sync.commands import Completed
from timeshift_btrfs_sync.config import ConfigError, load_config
from timeshift_btrfs_sync.lock import FileLock
from timeshift_btrfs_sync.models import SubvolumeMeta
from timeshift_btrfs_sync.sync import _received_payload_problem
from timeshift_btrfs_sync.timeshift import parse_timeshift_list
from timeshift_btrfs_sync.tree_ops import delete_subvolume_tree

import test_restore_snapshot as restore_harness


TIMESHIFT_GRID = """\
Mount: /dev/sda2 is mounted at: /run/timeshift/backup
Device : /dev/sda2
Mode   : BTRFS
Status : OK
3 snapshots, 10 GB free

Num     Name                 Tags  Description
------------------------------------------------------------------------------
0    >  2026-11-01_00-00-01  D
1    >  2026-11-02_00-00-01  D W
2    >  2026-11-03_09-00-00  O     DB migration
3    >  2026-11-03_10-00-00  O     MOB hour notes
"""


class TimeshiftListParsingTests(unittest.TestCase):
    """A description starting with tag letters must never become tags."""

    def parse(self, text: str) -> dict:
        return {item.name: (item.tags, item.comment) for item in parse_timeshift_list(text, "/x")}

    def test_header_columns_keep_description_words_out_of_tags(self):
        parsed = self.parse(TIMESHIFT_GRID)
        self.assertEqual(parsed["2026-11-01_00-00-01"], (["D"], None))
        self.assertEqual(parsed["2026-11-02_00-00-01"], (["D", "W"], None))
        self.assertEqual(parsed["2026-11-03_09-00-00"], (["O"], "DB migration"))
        self.assertEqual(parsed["2026-11-03_10-00-00"], (["O"], "MOB hour notes"))

    def test_headerless_rows_accept_only_single_letter_runs_or_one_compact_token(self):
        cases = {
            "2026-07-14_01-00-00 O DB migration": (["O"], "DB migration"),
            "2026-07-14_01-00-00 O B D after mk2-docker": (["O", "B", "D"], "after mk2-docker"),
            "2026-07-14_01-00-00 DWM after update": (["D", "W", "M"], "after update"),
            "2026-07-14_01-00-00 D W M": (["D", "W", "M"], None),
            "2026-07-14_01-00-00 H hourly": (["H"], "hourly"),
            "2026-07-14_01-00-00 just a comment": ([], "just a comment"),
            "2026-07-14_01-00-00": ([], None),
        }
        for line, expected in cases.items():
            with self.subTest(line=line):
                self.assertEqual(self.parse(line)["2026-07-14_01-00-00"], expected)

    def test_misparsed_tags_no_longer_take_a_daily_retention_slot(self):
        from timeshift_btrfs_sync.retention import build_prune_plan

        snapshots = {item.name: {"tags": item.tags, "comment": item.comment, "subvolumes": {}}
                     for item in parse_timeshift_list(TIMESHIFT_GRID, "/x")}
        config = SimpleNamespace(
            retention=SimpleNamespace(
                protected_snapshots=[], keep_latest=False, keep_latest_common_parent=False,
                cleanup_ondemand=False, ondemand=10,
                # This test is about tag parsing, so it uses the count-only rule.
                timeshift_age_rule=False, keep_commented=False, follow_autosnap_apt=False, follow_removed_ondemand=False,
                counts_by_tag=lambda: {"D": 2, "W": 0, "M": 0, "B": 0, "H": 0, "O": 10},
            ),
            manual_snapshot=SimpleNamespace(marker="ts-btrfs-sync", cleanup_enabled=True, retention_count=10),
        )
        plan = build_prune_plan(config, {"snapshots": snapshots})
        self.assertIn("2026-11-01_00-00-01", plan.keep)
        self.assertIn("2026-11-02_00-00-01", plan.keep)
        self.assertNotIn("2026-11-01_00-00-01", plan.delete)


class ProtectedAncestorDeletionTests(unittest.TestCase):
    """Deleting a tree that contains a protected root must be refused before any command."""

    def test_ancestor_of_protected_root_is_refused_without_running_commands(self):
        ops = MagicMock()
        ops.endpoint.label = "source"
        result = delete_subvolume_tree(ops, "/pool/container", protected_roots=["/pool/container/ts/snapshots"])
        self.assertFalse(result.success)
        self.assertTrue(any("contains protected root" in error for error in result.errors))
        ops.meta.assert_not_called()
        ops.batch_delete.assert_not_called()
        ops.endpoint.run_shell.assert_not_called()

    def test_equal_and_descendant_paths_remain_refused(self):
        for root in ("/pool/ts/snapshots", "/pool/ts/snapshots/2026-11-01_00-00-01"):
            with self.subTest(root=root):
                ops = MagicMock()
                result = delete_subvolume_tree(ops, root, protected_roots=["/pool/ts/snapshots"])
                self.assertFalse(result.success)
                ops.batch_delete.assert_not_called()


class ConfigRootSafetyTests(unittest.TestCase):
    """Unsafe root layouts are configuration errors, not runtime surprises."""

    def load(self, *, mode="local", snapshot="/ts/snapshots", cache="/ts-cache", target="/mnt/backup/job", extra=""):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            cache_line = f'cache_root = "{cache}"\n' if cache is not None else ""
            ssh = '[ssh]\nhost = "backup-server"\n' if mode == "ssh" else ""
            path.write_text(
                f'[source]\nmode = "{mode}"\nsnapshot_root = "{snapshot}"\n{cache_line}'
                f'[destination]\ntarget_root = "{target}"\n{ssh}{extra}'
            )
            return load_config(path)

    def assert_rejected(self, fragment: str, **kwargs):
        with self.assertRaises(ConfigError) as raised:
            self.load(**kwargs)
        self.assertIn(fragment, str(raised.exception))

    def test_relative_roots_are_rejected(self):
        self.assert_rejected("source.snapshot_root must be an absolute path", snapshot="ts/snapshots")
        self.assert_rejected("source.cache_root must be an absolute path", cache="ts/snapshots/cache")
        self.assert_rejected("destination.target_root must be an absolute path", target="backup")

    def test_cache_root_must_not_contain_snapshot_root(self):
        self.assert_rejected("must not be inside source.cache_root", snapshot="/pool/ts/snapshots", cache="/pool")
        self.assert_rejected("must be outside source.snapshot_root", snapshot="/pool/ts/snapshots", cache="/pool/ts/snapshots/c")

    def test_local_target_root_must_not_overlap_source_storage(self):
        self.assert_rejected("must not overlap source.snapshot_root", target="/ts")
        self.assert_rejected("must not overlap source.snapshot_root", target="/ts/snapshots/backup")
        self.assert_rejected("must not overlap source.cache_root", target="/ts-cache/backup")

    def test_ssh_source_paths_live_on_another_machine_and_may_match_lexically(self):
        config = self.load(mode="ssh", snapshot="/mnt/backup/job/snapshots", cache="/srv/cache", target="/mnt/backup/job")
        self.assertEqual(config.source.mode, "ssh")

    def test_booleans_are_not_accepted_as_integers(self):
        self.assert_rejected("must be a non-negative integer", extra="[retention]\nhourly = true\n")
        self.assert_rejected("must be a positive integer", extra="[mqtt]\nport = true\n")

    def test_all_shipped_profiles_still_load(self):
        data = Path(__file__).resolve().parents[1] / "timeshift_btrfs_sync" / "data"
        for profile in sorted(data.glob("*.toml")):
            with self.subTest(profile=profile.name):
                load_config(profile)


class ReceivedPayloadVerificationTests(unittest.TestCase):
    """A zero exit status alone must not mark a payload synced."""

    def test_missing_writable_or_mismatched_receives_are_rejected(self):
        send = SubvolumeMeta("@", "/cache/d/@", uuid="send-uuid", readonly=True)
        cases = {
            "missing": None,
            "writable": SubvolumeMeta("@", "/b/@", received_uuid="send-uuid", readonly=False),
            "no received uuid": SubvolumeMeta("@", "/b/@", readonly=True),
            "wrong stream": SubvolumeMeta("@", "/b/@", received_uuid="other", readonly=True),
        }
        for label, received in cases.items():
            with self.subTest(case=label):
                self.assertIsNotNone(_received_payload_problem(received, send))

    def test_complete_receive_is_accepted(self):
        send = SubvolumeMeta("@", "/cache/d/@", uuid="send-uuid", readonly=True)
        received = SubvolumeMeta("@", "/b/@", received_uuid="send-uuid", readonly=True)
        self.assertIsNone(_received_payload_problem(received, send))

    def test_unreadable_send_side_is_never_verified(self):
        """0.2.20: without the send-side UUID the comparison cannot run, so the payload is not proven."""
        received = SubvolumeMeta("@", "/b/@", received_uuid="send-uuid", readonly=True)
        self.assertIn("could not be read", _received_payload_problem(received, None))
        self.assertIn("ssh timeout", _received_payload_problem(received, None, send_error="send-side metadata could not be read: ssh timeout"))
        no_uuid = SubvolumeMeta("@", "/cache/d/@", readonly=True)
        self.assertIn("no readable UUID", _received_payload_problem(received, no_uuid))


class NestedLocalIndexTests(unittest.TestCase):
    """``list -o`` stops at date subvolumes; payloads one level deeper must be indexed."""

    def test_payloads_below_date_containers_are_indexed_with_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "snapshots"
            date = root / "2026-11-01_00-00-01"
            (date / "@").mkdir(parents=True)

            def run_argv(argv, **_kwargs):
                listed = argv[-1]
                if argv[2:4] == ["list", "-u"] and listed == str(root):
                    return Completed(0, f"ID 300 gen 1 top level 5 parent_uuid -                                    received_uuid -                                    uuid date-uuid path backup/snapshots/{date.name}\n", "")
                if argv[2:4] == ["list", "-r"] and listed == str(root):
                    return Completed(0, "", "")
                if argv[2:4] == ["list", "-u"] and listed == str(date):
                    return Completed(0, f"ID 301 gen 1 top level 300 parent_uuid - received_uuid recv-uuid uuid payload-uuid path backup/snapshots/{date.name}/@\n", "")
                if argv[2:4] == ["list", "-r"] and listed == str(date):
                    return Completed(0, f"ID 301 gen 1 top level 300 path backup/snapshots/{date.name}/@\n", "")
                return Completed(1, "", "unexpected")

            endpoint = MagicMock()
            endpoint.run_argv.side_effect = run_argv
            with patch.object(inventory.CommandEndpoint, "local", return_value=endpoint), \
                    patch.object(inventory.BtrfsOps, "argv", side_effect=lambda args: ["btrfs", *args]):
                index = inventory.build_local_btrfs_index(root, sudo="", btrfs_command="btrfs", include_root=False)
        payload = index.meta(date / "@")
        self.assertIsNotNone(payload)
        self.assertTrue(payload.readonly)
        self.assertEqual(payload.received_uuid, "recv-uuid")
        self.assertFalse(index.meta(date).readonly)


FakeSource, S2, info = restore_harness.FakeSource, restore_harness.S2, restore_harness.info


class RestoreCommitRaceTests(unittest.TestCase):
    """A same-name directory appearing before commit must never be entered or rolled back."""

    # Reuse the existing restore harness helpers without re-collecting its tests.
    make_config = restore_harness.RestoreSnapshotTests.make_config
    backup = restore_harness.RestoreSnapshotTests.backup
    single_plan = restore_harness.RestoreSnapshotTests.single_plan
    meta_side_effect = restore_harness.RestoreSnapshotTests.meta_side_effect

    def run_commit(self, *, final_exists: bool):
        with tempfile.TemporaryDirectory() as directory:
            plan = self.single_plan(Path(directory) / "target")
            source = FakeSource(False, plan.restore_names)
            config = self.make_config(next(iter(plan.backups.values())).path.parents[1], remote=False)
            repository = restore.BackupRepository.from_config(config)
            final_dir = f"{config.source.snapshot_root}/{S2}"
            received = []
            # The target appears only after the (possibly long) receive, like a real race.
            exists = lambda _endpoint, _config, path: (final_exists and bool(received) and path == final_dir, "")
            with (
                patch.object(restore.BackupRepository, "from_config", return_value=repository),
                patch.object(restore.SourceRunner, "from_mode", return_value=source),
                patch.object(restore, "_build_restore_plan", return_value=(plan, {}, "")),
                patch.object(restore, "_source_path_exists", side_effect=exists),
                patch.object(restore.BtrfsOps, "meta", autospec=True, side_effect=self.meta_side_effect),
                patch.object(restore.BtrfsOps, "snapshot", return_value=Completed(0, "", "")),
                patch.object(restore, "stream_pipeline", side_effect=lambda *a, **k: received.append(True)),
                patch.object(restore, "_write_source_info_json"),
                patch.object(restore, "_read_privileged_file", return_value=info(S2)),
                patch.object(restore, "_cleanup_restore_attempt", return_value=[]) as cleanup,
                patch("builtins.input", side_effect=[restore.RESTORE_RETENTION_CONFIRMATION, "RESTORE SNAPSHOT", S2]),
            ):
                error = None
                try:
                    restore.restore_backups(
                        config, snapshot_name=S2, restore_all=False, dry_run=False, danger_confirmed=True,
                        allow_no_common_parent=False, allow_os_identity_mismatch=False,
                    )
                except restore.RestoreError as exc:
                    error = exc
        moves = [call for call in source.calls if " mv " in f" {call} "]
        return error, moves, cleanup

    def test_target_appearing_before_commit_is_refused_without_moving(self):
        error, moves, cleanup = self.run_commit(final_exists=True)
        self.assertIsNotNone(error)
        self.assertIn("appeared after planning", str(error))
        self.assertEqual(moves, [])
        self.assertEqual(cleanup.call_args.kwargs["committed_names"], [])

    def test_normal_commit_uses_no_target_directory_move(self):
        error, moves, _cleanup = self.run_commit(final_exists=False)
        self.assertIsNone(error)
        self.assertEqual(len(moves), 1)
        self.assertIn(" -T ", f" {moves[0]} ")


class DurabilityAndLockTests(unittest.TestCase):
    def test_save_state_fsyncs_file_and_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            with patch.object(state_mod.os, "fsync", wraps=state_mod.os.fsync) as fsync:
                state_mod.save_state(path, state_mod.empty_state())
            self.assertGreaterEqual(fsync.call_count, 2)
            self.assertEqual(state_mod.load_state(path), state_mod.empty_state())

    def test_failed_lock_acquisition_closes_its_file_handle(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lock"
            with FileLock(path):
                second = FileLock(path)
                with self.assertRaises(BlockingIOError):
                    second.__enter__()
                self.assertIsNone(second._fh)


if __name__ == "__main__":
    unittest.main()
