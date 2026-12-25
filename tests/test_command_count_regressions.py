"""Regression tests for 0.2.16: reads must not grow with the number of snapshots.

Before 0.2.16 several stages ran Btrfs or sudo commands once per snapshot date:
two ``btrfs subvolume list -o`` per date for the backup repository and the
send cache, ``sudo test``/``sudo ls``/``sudo base64`` per directory entry in
restore planning, a second full read of repositories already read in the same
run, and one SSH session per read while deleting a tree. These tests count the
commands with fakes and use real btrfs-progs 6.6 output as fixtures, so they
need no root, Btrfs, Timeshift, SSH or sudo.
"""

from __future__ import annotations

from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from timeshift_btrfs_sync import cache_ops, inventory, listing, reconciliation, restore, tree_ops
from timeshift_btrfs_sync.btrfs_ops import BtrfsOps
from timeshift_btrfs_sync.commands import Completed
from timeshift_btrfs_sync.endpoint import CommandEndpoint
from timeshift_btrfs_sync.models import SubvolumeMeta


# Real output (btrfs-progs v6.6.3) for a repository mounted with subvol=backup at
# /mnt/sub, root /mnt/sub/repo/snapshots: date subvolumes with nested @/@home,
# plus unrelated subvolumes elsewhere on the same filesystem.
REAL_DIRECT = """\
ID 259 gen 7 top level 258 parent_uuid -                                    received_uuid -                                    uuid a1355bbd-5a2d-f949-8839-6b75dbe0a17a path backup/repo/snapshots/2026-01-01_00-00-00
ID 262 gen 8 top level 258 parent_uuid -                                    received_uuid -                                    uuid f4bfdd6b-3075-6049-90b2-ed319d565280 path backup/repo/snapshots/2026-01-02_00-00-00
"""
REAL_TREE = """\
ID 256 gen 9 parent 5 top level 5 parent_uuid -                                    received_uuid -                                    uuid 372e21e7-8392-b648-afcb-113f46cbf404 path backup
ID 257 gen 7 parent 256 top level 256 parent_uuid -                                    received_uuid -                                    uuid d8b01b58-151c-2f4a-8e00-9bd6df45fd4f path backup/repo
ID 258 gen 8 parent 257 top level 257 parent_uuid -                                    received_uuid -                                    uuid f186b40e-5335-be48-8f8b-e80d3af01090 path backup/repo/snapshots
ID 259 gen 7 parent 258 top level 258 parent_uuid -                                    received_uuid -                                    uuid a1355bbd-5a2d-f949-8839-6b75dbe0a17a path 2026-01-01_00-00-00
ID 260 gen 7 parent 259 top level 259 parent_uuid -                                    received_uuid -                                    uuid 98da6f9e-d4fc-694c-8ec8-4cd8bcda2732 path 2026-01-01_00-00-00/@
ID 261 gen 7 parent 259 top level 259 parent_uuid 98da6f9e-d4fc-694c-8ec8-4cd8bcda2732 received_uuid -                                    uuid c3489fe0-d95e-e845-a4d9-dcc62b8d7529 path 2026-01-01_00-00-00/@home
ID 262 gen 8 parent 258 top level 258 parent_uuid -                                    received_uuid -                                    uuid f4bfdd6b-3075-6049-90b2-ed319d565280 path 2026-01-02_00-00-00
ID 263 gen 8 parent 262 top level 262 parent_uuid -                                    received_uuid -                                    uuid 462f2ddc-ce7d-2f46-86b7-f21b2e8ab141 path 2026-01-02_00-00-00/@
ID 264 gen 8 parent 262 top level 262 parent_uuid 462f2ddc-ce7d-2f46-86b7-f21b2e8ab141 received_uuid -                                    uuid 79d2a03c-fbd1-0642-95e1-1cfd917b8c2c path 2026-01-02_00-00-00/@home
ID 265 gen 9 parent 256 top level 256 parent_uuid -                                    received_uuid -                                    uuid 9b20802a-7527-6848-81a2-b56776bfb25f path backup/other/snapshots
ID 266 gen 9 parent 265 top level 265 parent_uuid -                                    received_uuid -                                    uuid 34dbb987-60bd-4f48-85fd-ab13bca44356 path backup/other/snapshots/2026-01-03_00-00-00
ID 267 gen 9 parent 5 top level 5 parent_uuid -                                    received_uuid -                                    uuid b558e822-dbb5-e247-95da-7d33aa3bd34a path ts/snapshots/2026-01-05_00-00-00/@
"""
REAL_READONLY = """\
ID 261 gen 7 top level 259 path 2026-01-01_00-00-00/@home
ID 264 gen 8 top level 262 path 2026-01-02_00-00-00/@home
"""
ROOT = "/mnt/sub/repo/snapshots"


def synthetic_listing(count: int) -> tuple[str, str, str]:
    """Direct, tree and read-only listings for ``count`` dates in the real format."""

    direct, tree, readonly = [], [], []
    for index in range(count):
        name = f"2026-02-{1 + index // 24:02d}_{index % 24:02d}-00-00"
        date_id, root_id, home_id = 1000 + 3 * index, 1001 + 3 * index, 1002 + 3 * index
        direct.append(f"ID {date_id} gen 1 top level 258 parent_uuid - received_uuid - uuid date-{index} path backup/repo/snapshots/{name}")
        tree.append(f"ID {date_id} gen 1 parent 258 top level 258 parent_uuid - received_uuid - uuid date-{index} path {name}")
        tree.append(f"ID {root_id} gen 1 parent {date_id} top level {date_id} parent_uuid - received_uuid r-{index} uuid root-{index} path {name}/@")
        tree.append(f"ID {home_id} gen 1 parent {date_id} top level {date_id} parent_uuid - received_uuid h-{index} uuid home-{index} path {name}/@home")
        readonly += [f"ID {root_id} gen 1 top level {date_id} path {name}/@", f"ID {home_id} gen 1 top level {date_id} path {name}/@home"]
    return "\n".join(direct) + "\n", "\n".join(tree) + "\n", "\n".join(readonly) + "\n"


class RecordingLocalEndpoint:
    """Local endpoint stand-in that answers Btrfs list commands and records them."""

    source = None
    label = location = "local"

    def __init__(self, direct: str, tree: str, readonly: str, *, tree_status: int = 0) -> None:
        self.answers = {"direct": direct, "tree": tree, "readonly": readonly}
        self.tree_status = tree_status
        self.calls: list[list[str]] = []

    def run_argv(self, argv, **_kwargs) -> Completed:
        self.calls.append(list(argv))
        if "-p" in argv:
            return Completed(self.tree_status, self.answers["tree"] if self.tree_status == 0 else "", "")
        if "-r" in argv and "-o" not in argv:
            return Completed(0, self.answers["readonly"], "")
        if "-o" in argv and argv[-1] == ROOT:
            return Completed(0, self.answers["direct"], "")
        if "-o" in argv:  # fallback per-date listing
            return Completed(0, "", "")
        return Completed(1, "", "not a subvolume")


def build_index(endpoint: RecordingLocalEndpoint) -> inventory.BtrfsIndex:
    with patch.object(inventory.CommandEndpoint, "local", return_value=endpoint), \
            patch.object(inventory.Path, "exists", return_value=True), \
            patch.object(inventory.Path, "is_dir", return_value=True):
        return inventory.build_local_btrfs_index(ROOT, sudo="sudo -n", btrfs_command="btrfs", include_root=False)


class OneListingTreeTests(unittest.TestCase):
    def test_real_listing_maps_nested_payloads_exactly(self) -> None:
        endpoint = RecordingLocalEndpoint(REAL_DIRECT, REAL_TREE, REAL_READONLY)
        index = build_index(endpoint)
        self.assertEqual(set(index.by_path), {
            f"{ROOT}/2026-01-01_00-00-00", f"{ROOT}/2026-01-01_00-00-00/@", f"{ROOT}/2026-01-01_00-00-00/@home",
            f"{ROOT}/2026-01-02_00-00-00", f"{ROOT}/2026-01-02_00-00-00/@", f"{ROOT}/2026-01-02_00-00-00/@home",
        }, "unrelated subvolumes elsewhere on the filesystem must never enter the index")
        self.assertTrue(index.meta(f"{ROOT}/2026-01-01_00-00-00/@home").readonly)
        self.assertFalse(index.meta(f"{ROOT}/2026-01-01_00-00-00/@").readonly)
        self.assertEqual(index.meta(f"{ROOT}/2026-01-02_00-00-00/@home").parent_uuid, "462f2ddc-ce7d-2f46-86b7-f21b2e8ab141")
        self.assertTrue(index.tree_complete)
        self.assertEqual(index.children_proven, {f"{ROOT}/2026-01-01_00-00-00", f"{ROOT}/2026-01-02_00-00-00"})

    def test_command_count_does_not_grow_with_dates(self) -> None:
        counts = {}
        for dates in (3, 60):
            endpoint = RecordingLocalEndpoint(*synthetic_listing(dates))
            index = build_index(endpoint)
            self.assertEqual(len(index.by_path), 3 * dates)
            self.assertTrue(all(index.meta(path).readonly for path in index.by_path if path.endswith("@")))
            counts[dates] = len(endpoint.calls)
            self.assertFalse(any(arg.startswith(f"{ROOT}/") for call in endpoint.calls for arg in call),
                             "no command may name a single date")
        self.assertEqual(counts[3], counts[60])
        self.assertEqual(counts[60], 3)

    def test_unavailable_tree_listing_falls_back_per_date(self) -> None:
        endpoint = RecordingLocalEndpoint(*synthetic_listing(2), tree_status=1)
        index = build_index(endpoint)
        per_date = [call for call in endpoint.calls if call[-1].startswith(f"{ROOT}/")]
        self.assertEqual(len(per_date), 4, "two scoped listings per date, only as a fallback")
        self.assertFalse(index.tree_complete)

    def test_listing_from_another_filesystem_is_never_applied(self) -> None:
        direct, tree, readonly = synthetic_listing(2)
        endpoint = RecordingLocalEndpoint(direct, tree.replace("uuid date-0 ", "uuid other-fs-0 "), readonly)
        index = build_index(endpoint)
        self.assertNotIn(f"{ROOT}/2026-02-01_00-00-00/@", index.by_path)
        self.assertFalse(index.tree_complete)
        per_date = [call for call in endpoint.calls if call[-1].startswith(f"{ROOT}/")]
        self.assertEqual({call[-1] for call in per_date}, {f"{ROOT}/2026-02-01_00-00-00"})


class RemoteInventoryScriptTests(unittest.TestCase):
    def test_one_session_and_one_whole_filesystem_listing_for_both_roots(self) -> None:
        script = inventory._remote_source_inventory_script(
            "/mnt/top/timeshift-btrfs/snapshots", "/mnt/top/cache",
            sudo="sudo -n", btrfs_command="btrfs", timeshift_command="timeshift",
        )
        self.assertEqual(script.count("subvolume list -p -u -q -R"), 1)
        self.assertEqual(script.count("subvolume list -r "), 1)
        self.assertEqual(script.count("subvolume list -u -q -R -o"), 2)
        self.assertNotIn("for ", script.split("TSBTRFS_INDEX_SECTION_BEGIN")[1], "no per-date loop for Btrfs reads")

    def test_cache_section_reuses_the_snapshot_section_listing(self) -> None:
        direct, tree, readonly = synthetic_listing(2)
        cache_root = "/mnt/sub/repo/snapshots"
        snapshot_section = (
            "TSBTRFS_ROOT_SHOW_BEGIN\nTSBTRFS_ROOT_SHOW_END\n"
            "TSBTRFS_LIST_BEGIN\t/mnt/top/ts\nTSBTRFS_LIST_STATUS\t/mnt/top/ts\t0\nTSBTRFS_LIST_END\t/mnt/top/ts\n"
            f"TSBTRFS_TREE_BEGIN\t/mnt/top/ts\nTSBTRFS_TREE_STATUS\t/mnt/top/ts\t0\n{tree}TSBTRFS_TREE_END\t/mnt/top/ts\n"
            f"TSBTRFS_READONLY_BEGIN\t/mnt/top/ts\nTSBTRFS_READONLY_STATUS\t/mnt/top/ts\t0\n{readonly}TSBTRFS_READONLY_END\t/mnt/top/ts\n"
        )
        cache_section = (
            "TSBTRFS_ROOT_SHOW_BEGIN\nTSBTRFS_ROOT_SHOW_END\n"
            f"TSBTRFS_LIST_BEGIN\t{cache_root}\nTSBTRFS_LIST_STATUS\t{cache_root}\t0\n{direct}TSBTRFS_LIST_END\t{cache_root}\n"
        )
        shared: dict = {}
        inventory._parse_remote_btrfs_index_result(0, snapshot_section, "", root="/mnt/top/ts", include_root=False,
                                                   required=True, shared_lists=shared)
        cache = inventory._parse_remote_btrfs_index_result(0, cache_section, "", root=cache_root, include_root=False,
                                                           required=True, shared_lists=shared)
        self.assertIn(f"{cache_root}/2026-02-01_00-00-00/@home", cache.by_path)
        self.assertTrue(cache.meta(f"{cache_root}/2026-02-01_00-00-00/@home").readonly)
        self.assertTrue(cache.tree_complete)


class RepositoryListingTests(unittest.TestCase):
    def test_repository_discovery_is_one_batch_without_per_date_commands(self) -> None:
        direct, tree, readonly = synthetic_listing(40)
        batches: list[list[list[str]]] = []

        def batch(_endpoint, commands, **_kwargs):
            batches.append(commands)
            answers = []
            for command in commands:
                if "-p" in command:
                    answers.append(Completed(0, tree, ""))
                elif "-r" in command and "-o" not in command:
                    answers.append(Completed(0, readonly, ""))
                elif "-o" in command and "-r" not in command:
                    answers.append(Completed(0, direct, ""))
                else:
                    answers.append(Completed(0, "", ""))
            return dict(enumerate(answers))

        with patch.object(listing, "_run_batched_commands", side_effect=batch):
            index, records, _notes, _uuid, _device = listing._discover_repository(
                BtrfsOps(CommandEndpoint.local(), "sudo -n", "btrfs"), ROOT,
            )
        self.assertEqual(len(records), 40)
        self.assertTrue(all(set(record.entries) == {"@", "@home"} for record in records.values()))
        self.assertEqual(sum(len(commands) for commands in batches), 5, "five reads for 40 dates")


class RestoreScanPrivilegeTests(unittest.TestCase):
    """The directory scan calls the privilege prefix only where access is refused."""

    def run_scan(self, root: Path) -> tuple[dict, list[str]]:
        log = root.parent / "privileged.log"
        prefix = root.parent / "fake-sudo"
        # Logs each call, then simulates privilege by opening the target and
        # its folder for this (non-root) test user before running the command.
        prefix.write_text(
            "#!/bin/sh\n"
            f'echo "$*" >> {shlex.quote(str(log))}\n'
            'for arg in "$@"; do last=$arg; done\n'
            'chmod u+rwx "$(dirname -- "$last")" "$last" 2>/dev/null\n'
            'exec "$@"\n'
        )
        prefix.chmod(0o755)
        records = restore._scan_snapshot_directories(
            CommandEndpoint.local(), str(root), location_label="test", privilege_prefix=[str(prefix)],
        )
        calls = log.read_text().splitlines() if log.exists() else []
        return records, calls

    def make_tree(self, base: Path, dates: int) -> Path:
        root = base / "snapshots"
        for index in range(dates):
            date = root / f"2026-03-{1 + index:02d}_00-00-00"
            (date / "@").mkdir(parents=True)
            (date / "@home").mkdir()
            (date / "info.json").write_text('{"tags": "D"}')
        return root

    def test_readable_tree_needs_no_privileged_call(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.make_tree(Path(directory), 25)
            records, calls = self.run_scan(root)
        self.assertEqual(len(records), 25)
        self.assertTrue(all(record.info_content == '{"tags": "D"}' for record in records.values()))
        self.assertEqual(calls, [], "no sudo per date or per entry for a readable tree")

    @unittest.skipIf(hasattr(__import__("os"), "geteuid") and __import__("os").geteuid() == 0,
                     "root can read every folder, so a refused folder cannot be simulated")
    def test_only_a_refused_folder_uses_the_privilege_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = self.make_tree(Path(directory), 3)
            locked = sorted(root.iterdir())[1]
            locked.chmod(0o000)
            try:
                _records, calls = self.run_scan(root)
            finally:
                locked.chmod(0o755)
        self.assertTrue(calls)
        self.assertTrue(all(locked.name in call for call in calls), calls)


class CacheStepTests(unittest.TestCase):
    def make_manager(self, run_shell_outputs: list[str]) -> tuple[cache_ops.CacheManager, MagicMock]:
        endpoint = MagicMock(spec=CommandEndpoint)
        endpoint.source = object()
        endpoint.label = endpoint.location = "remote"
        endpoint.shell_command.side_effect = lambda argv: " ".join(argv)
        endpoint.run_shell.side_effect = [Completed(0, text, "") for text in run_shell_outputs]
        return cache_ops.CacheManager(BtrfsOps(endpoint, "sudo -n", "btrfs"), cache_root="/cache", create_enabled=True), endpoint

    def test_date_creation_is_one_endpoint_call_and_proves_the_date_empty(self) -> None:
        show = "/cache/2026-03-01_00-00-00\n\tName: 2026-03-01_00-00-00\n\tUUID: u-1\n\tSubvolume ID: 300\n\tFlags: -\n"
        manager, endpoint = self.make_manager([
            "TSBTRFS_ENSURE_EXISTING_STATUS\t1\nTSBTRFS_ENSURE_EXISTING_BEGIN\nERROR: not a subvolume\nTSBTRFS_ENSURE_EXISTING_END\n"
            "TSBTRFS_ENSURE_CREATE_STATUS\t0\nTSBTRFS_ENSURE_CREATE_BEGIN\nCreate subvolume\nTSBTRFS_ENSURE_CREATE_END\n"
            f"TSBTRFS_ENSURE_SHOW_STATUS\t0\nTSBTRFS_ENSURE_SHOW_BEGIN\n{show}TSBTRFS_ENSURE_SHOW_END\n"
        ])
        index = inventory.BtrfsIndex("/cache", "remote")
        meta = manager._ensure_subvolume("/cache/2026-03-01_00-00-00", index)
        self.assertEqual(meta.uuid, "u-1")
        self.assertEqual(endpoint.run_shell.call_count, 1)
        self.assertIn("/cache/2026-03-01_00-00-00", index.children_proven)

    def test_scoped_parent_probe_is_skipped_only_for_proven_dates(self) -> None:
        original = SubvolumeMeta("@", "/ts/2026-03-01_00-00-00/@", uuid="orig", readonly=False)
        created = SubvolumeMeta("@", "/cache/2026-03-01_00-00-00/@", uuid="c", parent_uuid="orig", readonly=True)
        for proven in (True, False):
            index = inventory.BtrfsIndex("/cache", "remote")
            index.add(SubvolumeMeta("cache", "/cache", uuid="root"))
            index.add(SubvolumeMeta("2026-03-01_00-00-00", "/cache/2026-03-01_00-00-00", uuid="date"))
            if proven:
                index.children_proven.add("/cache/2026-03-01_00-00-00")
            manager = cache_ops.CacheManager(MagicMock(), cache_root="/cache", create_enabled=True)
            with patch.object(manager, "_probe_existing_from_parent", return_value=None) as probe, \
                    patch.object(manager, "_probe_create_verify", return_value=created):
                manager.ensure_send_snapshot(
                    original_path=original.path, snapshot_name="2026-03-01_00-00-00", subvolume_name="@",
                    cache_index=index, original_index=MagicMock(meta=MagicMock(return_value=original)),
                )
            self.assertEqual(probe.called, not proven)


class ReconciliationReuseTests(unittest.TestCase):
    def test_complete_inventory_indexes_are_reused_without_a_second_discovery(self) -> None:
        snapshot_index = inventory.BtrfsIndex("/ts", "remote")
        snapshot_index.tree_complete = True
        cache_index = inventory.BtrfsIndex("/cache", "remote")
        cache_index.add(SubvolumeMeta("cache", "/cache", uuid="root"))
        cache_index.add(SubvolumeMeta("@", "/cache/2026-03-01_00-00-00/@", uuid="c"))
        cache_index.tree_complete = True
        destination = inventory.BtrfsIndex("/backup/snapshots", "local")
        destination.add(SubvolumeMeta("@", "/backup/snapshots/2026-03-01_00-00-00/@", uuid="d"))
        destination.tree_complete = True
        built = inventory.SourceInventory("UUID   : 11111111-2222-4333-8444-555555555555\n", snapshot_index, cache_index)
        config = MagicMock()
        config.source.cache_root = "/cache"
        config.source.snapshot_root = "/ts"
        config.source.sudo = "sudo -n"
        config.source.btrfs_command = "btrfs"
        config.destination.target_root = Path("/backup")
        with patch.object(reconciliation, "_discover_repository") as discover, \
                patch.object(reconciliation.BtrfsOps, "run") as run, \
                patch.object(reconciliation.CommandEndpoint, "for_source") as for_source:
            for_source.return_value.run_argv.return_value = Completed(
                0, "TSBTRFS_FS_TYPE\tbtrfs\nTSBTRFS_FS_UUID\t11111111-2222-4333-8444-555555555555\n", "")
            target, records = reconciliation.refresh_repository_indexes(
                config, MagicMock(), built, destination_index=destination,
            )
        discover.assert_not_called()
        run.assert_not_called()
        # Local mode / no identity in the inventory: one unprivileged findmnt read.
        identity_argv = for_source.return_value.run_argv.call_args.args[0]
        self.assertEqual(for_source.return_value.run_argv.call_count, 1)
        self.assertIn("findmnt", identity_argv[2])
        self.assertEqual(identity_argv[4], "/ts")
        self.assertNotIn("/cache", built.cache_index.by_path)
        # The root stays known to the send cache: ensuring it needs no SSH call.
        self.assertEqual(built.cache_index.root_meta.uuid, "root")
        endpoint = MagicMock(spec=CommandEndpoint)
        endpoint.source = object()
        manager = cache_ops.CacheManager(BtrfsOps(endpoint, "", "btrfs"), cache_root="/cache", create_enabled=True)
        self.assertEqual(manager._ensure_subvolume("/cache", built.cache_index).uuid, "root")
        endpoint.run_shell.assert_not_called()
        endpoint.run_argv.assert_not_called()
        self.assertIn("2026-03-01_00-00-00", records)
        self.assertIs(target.meta("/backup/snapshots/2026-03-01_00-00-00/@").uuid, "d")


class InventoryFilesystemIdentityTests(unittest.TestCase):
    """The Timeshift UUID check uses the identity read in the inventory session."""

    def _built(self, identity):
        snapshot_index = inventory.BtrfsIndex("/ts", "remote")
        snapshot_index.tree_complete = True
        built = inventory.SourceInventory("UUID : 11111111-2222-3333-4444-555555555555\n", snapshot_index, None)
        built.snapshot_filesystem = identity
        return built

    def _config(self):
        config = MagicMock()
        config.source.cache_root = None
        config.source.snapshot_root = "/ts"
        config.source.sudo = "sudo -n"
        config.source.btrfs_command = "btrfs"
        config.destination.target_root = Path("/backup")
        return config

    def _refresh(self, built):
        destination = inventory.BtrfsIndex("/backup/snapshots", "local")
        destination.tree_complete = True
        with patch.object(reconciliation.CommandEndpoint, "for_source") as for_source:
            reconciliation.refresh_repository_indexes(self._config(), MagicMock(), built, destination_index=destination)
        return for_source.return_value

    def test_matching_identity_from_the_session_needs_no_read(self) -> None:
        from timeshift_btrfs_sync.filesystem_identity import FilesystemIdentity
        endpoint = self._refresh(self._built(FilesystemIdentity("btrfs", "11111111-2222-3333-4444-555555555555")))
        endpoint.run_argv.assert_not_called()
        endpoint.run_shell.assert_not_called()

    def test_different_filesystem_refuses_reconciliation(self) -> None:
        from timeshift_btrfs_sync.filesystem_identity import FilesystemIdentity
        with self.assertRaisesRegex(RuntimeError, "UUID differs"):
            self._refresh(self._built(FilesystemIdentity("btrfs", "99999999-2222-3333-4444-555555555555")))

    def test_unknown_snapshot_root_uuid_refuses_reconciliation(self) -> None:
        """0.2.20: an unknown UUID is an error, never a skip (0.2.19 only printed a note)."""
        from timeshift_btrfs_sync.filesystem_identity import FilesystemIdentity
        with self.assertRaisesRegex(RuntimeError, "could not be read"):
            self._refresh(self._built(FilesystemIdentity("btrfs", None, note="no uuid")))

    def test_missing_timeshift_uuid_refuses_reconciliation(self) -> None:
        """Timeshift prints a UUID whenever it has a snapshot device; without one nothing is proven."""
        from timeshift_btrfs_sync.filesystem_identity import FilesystemIdentity
        built = self._built(FilesystemIdentity("btrfs", "11111111-2222-3333-4444-555555555555"))
        built.timeshift_output = "Device : Not Selected\n"
        with self.assertRaisesRegex(RuntimeError, "did not report the UUID"):
            self._refresh(built)


class RemoteTreeProbeTests(unittest.TestCase):
    """Run the real probe script locally behind a remote-looking endpoint and a fake btrfs."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "cache" / "2026-03-01_00-00-00"
        (self.root / "@").mkdir(parents=True)
        self.deleted = self.base / "deleted"
        self.btrfs = self.base / "btrfs"
        root = shlex.quote(str(self.root))
        deleted = shlex.quote(str(self.deleted))
        self.btrfs.write_text(f"""#!/bin/sh
if [ "$1 $2" = "subvolume show" ]; then
    grep -qx "$3" {deleted} 2>/dev/null && exit 1
    [ "$3" = {root} ] || exit 1
    printf '%s\\n\\tName: \\t\\t2026-03-01_00-00-00\\n\\tUUID: \\t\\tdate-uuid\\n\\tSubvolume ID: \\t\\t300\\n\\tFlags: \\t\\t-\\n' "$3"
elif [ "$1 $2" = "subvolume list" ]; then
    printf 'ID 300 gen 1 parent 5 top level 5 path <FS_TREE>/cache/2026-03-01_00-00-00\\n'
    printf 'ID 301 gen 1 parent 300 top level 300 path cache/2026-03-01_00-00-00/@\\n'
elif [ "$1 $2" = "subvolume delete" ]; then
    echo "$3" >> {deleted}
    [ "$3" = {root} ] && rm -rf {root}
    echo "Delete subvolume '$3'"
fi
""")
        self.btrfs.chmod(0o755)
        self.calls = 0
        endpoint = MagicMock(spec=CommandEndpoint)
        endpoint.source = object()
        endpoint.label = endpoint.location = "remote"
        endpoint.shell_command.side_effect = lambda argv: " ".join(shlex.quote(part) for part in argv)

        def run_shell(script, **_kwargs):
            self.calls += 1
            done = subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=False)
            return Completed(done.returncode, done.stdout, done.stderr)

        endpoint.run_shell.side_effect = run_shell
        self.ops = BtrfsOps(endpoint, "", str(self.btrfs))

    def test_dry_run_reads_the_whole_tree_in_one_call(self) -> None:
        result = tree_ops.delete_subvolume_tree(self.ops, str(self.root), protected_roots=[str(self.base / "ts")],
                                                dry_run=True)
        self.assertEqual(result.errors, [])
        self.assertEqual(set(result.planned), {str(self.root), str(self.root / "@")})
        self.assertEqual(self.calls, 1)

    def test_real_deletion_uses_three_calls_and_proves_absence(self) -> None:
        result = tree_ops.delete_subvolume_tree(self.ops, str(self.root), protected_roots=[str(self.base / "ts")])
        self.assertEqual(result.errors, [])
        self.assertTrue(result.verified_root_absent)
        self.assertEqual(self.calls, 3, "probe, batched delete, verification")


if __name__ == "__main__":
    unittest.main()
