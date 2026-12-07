"""Regression tests for 0.2.19: list-snapshots reads each endpoint in one session.

Before 0.2.19 list-snapshots opened nine SSH sessions to the Timeshift machine:
``timeshift --list``; per root a Btrfs batch, a directory scan and ``df``; an
``info.json`` read for cache dates that never hold one; and a sudo ``btrfs
filesystem usage`` because ``btrfs filesystem show`` fails on any path that is
not a mountpoint. That same failure silently disabled the Timeshift UUID check
before reconciliation and deletion.

The real combined shell script runs here against fake ``sudo``, ``btrfs``,
``findmnt``, ``df`` and ``timeshift`` tools on PATH, so no root, Btrfs,
Timeshift or SSH is needed. Every fake tool call is logged.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import json
import os
import shlex
import sys
import tempfile
import unittest
from unittest import mock

from timeshift_btrfs_sync import inventory, listing
from timeshift_btrfs_sync.btrfs_ops import BtrfsOps
from timeshift_btrfs_sync.commands import Completed
from timeshift_btrfs_sync.endpoint import CommandEndpoint
from timeshift_btrfs_sync.filesystem_identity import (
    FILESYSTEM_IDENTITY_SCRIPT,
    filesystem_identity_command,
    parse_filesystem_identity,
)
from timeshift_btrfs_sync.restore import BackupDirectoryRecord
from test_manual_snapshot_retention import _config


FS_UUID = "11111111-2222-4333-8444-555555555555"
OTHER_UUID = "99999999-2222-4333-8444-555555555555"
DATES = ("2026-01-01_00-00-00", "2026-01-02_00-00-00")

FAKE_BTRFS = r'''
import json, os, sys
spec = json.load(open(os.environ["TSB_FAKE_SPEC"]))
with open(os.environ["TSB_FAKE_LOG"], "a") as log:
    log.write("btrfs " + " ".join(sys.argv[1:]) + "\n")
args = sys.argv[1:]
if args[:2] == ["filesystem", "show"]:
    fs = spec["mounts"].get(args[2])
    if fs is None:
        print("ERROR: not a valid btrfs filesystem: " + args[2], file=sys.stderr)
        sys.exit(1)
    print("Label: none  uuid: " + fs)
    sys.exit(0)
if args[:2] != ["subvolume", "list"]:
    print("unexpected btrfs call", file=sys.stderr)
    sys.exit(2)
flags, path = args[2:-1], args[-1]
fs = next(uuid for prefix, uuid in spec["filesystems"] if path == prefix or path.startswith(prefix + "/"))
subs = [s for s in spec["subvolumes"] if s["fs"] == fs]
if "-o" in flags:
    subs = [s for s in subs if os.path.dirname(s["path"]) == path]
if "-r" in flags:
    subs = [s for s in subs if s["ro"]]
for s in subs:
    line = "ID %d gen 1" % s["id"]
    if "-p" in flags:
        line += " parent %d" % s["parent"]
    line += " top level %d" % s["parent"]
    if "-q" in flags:
        line += " parent_uuid -"
    if "-R" in flags:
        line += " received_uuid -"
    if "-u" in flags:
        line += " uuid " + s["uuid"]
    print(line + " path " + s["path"].lstrip("/"))
'''

FAKE_SUDO = '#!/bin/sh\necho "sudo $*" >> "$TSB_FAKE_LOG"\n[ "$1" = -n ] && shift\nexec "$@"\n'

FAKE_FINDMNT = r'''
import json, os, sys
spec = json.load(open(os.environ["TSB_FAKE_SPEC"]))
with open(os.environ["TSB_FAKE_LOG"], "a") as log:
    log.write("findmnt " + " ".join(sys.argv[1:]) + "\n")
args = sys.argv[1:]
column, path = args[args.index("-o") + 1], args[args.index("--target") + 1]
for prefix, uuid in spec["filesystems"]:
    if path == prefix or path.startswith(prefix + "/"):
        print({"FSTYPE": "btrfs", "UUID": spec.get("findmnt_uuid", {}).get(uuid, uuid),
               "TARGET": prefix, "SOURCE": "/dev/fake[/@]"}[column])
        sys.exit(0)
sys.exit(1)
'''

FAKE_DF = r'''
import json, os, sys
spec = json.load(open(os.environ["TSB_FAKE_SPEC"]))
with open(os.environ["TSB_FAKE_LOG"], "a") as log:
    log.write("df " + " ".join(sys.argv[1:]) + "\n")
path = sys.argv[-1]
print("Filesystem Type Size Used Avail Use% Mounted on")
# A Btrfs subvolume that is not a mountpoint: df shows "-" (coreutils behaviour).
if path in spec["subvolume_roots"]:
    print("- - 10G 4G 6G 40% " + path)
else:
    print("/dev/fake btrfs 10G 4G 6G 40% " + path)
'''

FAKE_TIMESHIFT = r'''
import os, sys
with open(os.environ["TSB_FAKE_LOG"], "a") as log:
    log.write("timeshift " + " ".join(sys.argv[1:]) + "\n")
print("Device : /dev/fake")
print("UUID   : " + os.environ["TSB_FAKE_TIMESHIFT_UUID"])
print("Mode   : BTRFS")
print("")
print("Num     Name                 Tags  Description")
print("------------------------------------------------")
print("0    >  2026-01-01_00-00-00  D     first")
print("1    >  2026-01-02_00-00-00  O     second")
'''


class FakeHost:
    """Temporary snapshot, cache and backup roots served by logging fake tools."""

    def __init__(self, base: Path, *, cache_filesystem: str = FS_UUID, findmnt_uuid: dict | None = None) -> None:
        self.base = base
        self.bin = base / "bin"
        self.bin.mkdir()
        self.log = base / "calls.log"
        self.log.write_text("")
        self.snapshot_root = base / "top" / "snapshots"
        self.cache_root = base / "cache-fs" / "cache" if cache_filesystem != FS_UUID else base / "top" / "cache"
        self.backup_root = base / "backup" / "snapshots"
        subvolumes = []
        next_id = 300
        for root, fs, readonly_payloads in ((self.snapshot_root, FS_UUID, False), (self.cache_root, cache_filesystem, True),
                                            (self.backup_root, OTHER_UUID, True)):
            for date in DATES:
                date_dir = root / date
                date_dir.mkdir(parents=True)
                date_id = next_id
                next_id += 1
                subvolumes.append({"id": date_id, "parent": 5, "path": str(date_dir), "uuid": f"{fs[:8]}-date-{date_id}", "ro": False, "fs": fs})
                for payload in ("@", "@home"):
                    (date_dir / payload).mkdir()
                    subvolumes.append({"id": next_id, "parent": date_id, "path": str(date_dir / payload),
                                       "uuid": f"{fs[:8]}-{payload}-{next_id}", "ro": readonly_payloads, "fs": fs})
                    next_id += 1
                if root != self.cache_root:
                    tags = "daily" if date == DATES[0] else "ondemand"
                    (date_dir / "info.json").write_text(json.dumps({"tags": tags, "comments": "fixture"}))
        filesystems = [[str(base / "top"), FS_UUID], [str(base / "backup"), OTHER_UUID]]
        if cache_filesystem != FS_UUID:
            filesystems.append([str(base / "cache-fs"), cache_filesystem])
        self.spec = base / "spec.json"
        self.spec.write_text(json.dumps({
            "subvolumes": subvolumes,
            "filesystems": filesystems,
            "mounts": {prefix: uuid for prefix, uuid in filesystems},
            "subvolume_roots": [str(self.cache_root), str(self.backup_root)],
            "findmnt_uuid": findmnt_uuid or {},
        }))
        for name, body in (("btrfs", FAKE_BTRFS), ("findmnt", FAKE_FINDMNT), ("df", FAKE_DF), ("timeshift", FAKE_TIMESHIFT)):
            tool = self.bin / name
            tool.write_text(f"#!{sys.executable}\n{body}")
            tool.chmod(0o755)
        (self.bin / "sudo").write_text(FAKE_SUDO)
        (self.bin / "sudo").chmod(0o755)

    def environment(self, timeshift_uuid: str = FS_UUID) -> dict[str, str]:
        return {
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "TSB_FAKE_SPEC": str(self.spec),
            "TSB_FAKE_LOG": str(self.log),
            "TSB_FAKE_TIMESHIFT_UUID": timeshift_uuid,
        }

    def config(self):
        config = _config()
        return replace(
            config,
            source=replace(config.source, snapshot_root=str(self.snapshot_root), cache_root=str(self.cache_root),
                           sudo="sudo -n", btrfs_command="btrfs", timeshift_command="timeshift"),
            destination=replace(config.destination, target_root=self.backup_root.parent, sudo="sudo -n", btrfs_command="btrfs"),
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines()


class OneSessionListingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def _run(self, host: FakeHost, *, timeshift_uuid: str = FS_UUID):
        sessions: list[tuple[str, str]] = []
        original = CommandEndpoint.run_shell

        def counting(endpoint, script, **kwargs):
            sessions.append((endpoint.location, script))
            return original(endpoint, script, **kwargs)

        with mock.patch.dict(os.environ, host.environment(timeshift_uuid)), \
                mock.patch.object(CommandEndpoint, "run_shell", counting), \
                mock.patch.object(CommandEndpoint, "run_argv", side_effect=AssertionError("no unbatched reads")):
            workflow, sections = listing.collect_snapshot_listings(host.config())
        return workflow, sections, sessions

    def test_each_endpoint_is_read_in_one_session_without_fallback_reads(self) -> None:
        host = FakeHost(self.base)
        _workflow, sections, sessions = self._run(host)
        source_sessions = [script for _location, script in sessions if "timeshift" in script]
        self.assertEqual(len(source_sessions), 1, "one session on the Timeshift machine")
        self.assertEqual(len(sessions), 2, "plus one for the backup repository")
        script = source_sessions[0]
        # Order inside the session: Timeshift, snapshot root, then cache root.
        self.assertLess(script.index("timeshift --list"), script.index(str(host.snapshot_root)))
        self.assertLess(script.rindex(str(host.snapshot_root)), script.index(str(host.cache_root)))
        calls = host.calls()
        self.assertFalse([c for c in calls if "filesystem usage" in c], "no sudo usage fallback")
        self.assertFalse([c for c in calls if "filesystem show" in c], "findmnt supplied the UUID")
        self.assertFalse([c for c in calls if "property get" in c], "every payload was in the listing")
        whole = [c for c in calls if c.startswith("btrfs subvolume list") and "-o" not in c.split() and "-p" in c.split()]
        self.assertEqual(len(whole), 2, "one whole-filesystem tree per filesystem (source shared by both roots)")
        self.assertFalse([c for c in calls if c.startswith("findmnt") and "sudo" in c])
        originals, cache, backup = sections
        for section in sections:
            self.assertFalse(section.failed, (section.title, section.notes))
            self.assertEqual([row.name for row in section.rows], list(DATES))
            self.assertTrue(all(row.complete for row in section.rows))
        self.assertEqual(originals.filesystem_uuid, FS_UUID)
        self.assertEqual(cache.filesystem_uuid, FS_UUID)
        self.assertEqual(backup.filesystem_uuid, OTHER_UUID)
        # df shows "-" for the cache subvolume; findmnt fills type, mountpoint, device.
        self.assertEqual(cache.space["fstype"], "btrfs")
        self.assertEqual(cache.space["mount"], str(self.base / "top"))
        self.assertEqual(cache.space["device"], "/dev/fake")
        self.assertIn("findmnt", cache.space["provider"])
        self.assertEqual(cache.space["available"], "6G")
        # Cache dates have no info.json: tags come from the source, without a second read.
        self.assertEqual([row.tags for row in cache.rows], ["D", "O"])
        self.assertEqual([row.tags for row in originals.rows], ["D", "O"])
        self.assertEqual([row.tags for row in backup.rows], ["D", "O"])

    def test_mismatched_timeshift_filesystem_is_reported(self) -> None:
        host = FakeHost(self.base)
        _workflow, sections, sessions = self._run(host, timeshift_uuid=OTHER_UUID)
        self.assertTrue(sections[0].failed)
        self.assertIn("UUID differs", " ".join(sections[0].notes))
        # The snapshot root's own info.json is then read once (one extra session).
        self.assertEqual(len(sessions), 3)

    def test_missing_findmnt_uuid_reads_btrfs_show_on_the_mountpoint(self) -> None:
        host = FakeHost(self.base, findmnt_uuid={FS_UUID: ""})
        _workflow, sections, _sessions = self._run(host)
        shows = [c for c in host.calls() if "filesystem show" in c]
        self.assertTrue(shows)
        # Only ever the mountpoint findmnt found, where Btrfs accepts it.
        self.assertTrue(all(c.endswith(str(self.base / "top")) for c in shows), shows)
        self.assertEqual(sections[0].filesystem_uuid, FS_UUID)
        self.assertFalse([c for c in host.calls() if "filesystem usage" in c])

    def test_cache_on_another_filesystem_reads_its_own_tree_once(self) -> None:
        host = FakeHost(self.base, cache_filesystem="77777777-2222-4333-8444-555555555555")
        _workflow, sections, sessions = self._run(host)
        cache = sections[1]
        self.assertTrue(all(row.complete for row in cache.rows), cache.notes)
        per_date = [c for c in host.calls() if any(c.endswith(date) for date in DATES)]
        self.assertFalse(per_date, "never one listing per date")
        self.assertEqual(len(sessions), 3, "one extra session for the cache's own whole-filesystem pair")

    def test_a_lost_session_fails_every_section_on_that_host_visibly(self) -> None:
        host = FakeHost(self.base)
        original = CommandEndpoint.run_shell

        def broken(endpoint, script, **kwargs):
            if "timeshift" in script:
                return Completed(255, "", "ssh: connect to host example port 22: Connection refused")
            return original(endpoint, script, **kwargs)

        with mock.patch.dict(os.environ, host.environment()), mock.patch.object(CommandEndpoint, "run_shell", broken):
            _workflow, sections = listing.collect_snapshot_listings(host.config())
        self.assertTrue(sections[0].failed)
        self.assertTrue(sections[1].failed)
        self.assertIn("Connection refused", listing.format_snapshot_listings("backup", sections))
        self.assertFalse(sections[2].failed, "the backup side is read independently")


class FilesystemIdentityTests(unittest.TestCase):
    def test_parser_strips_mounted_subvolume_from_device_and_rejects_bad_uuid(self) -> None:
        identity = parse_filesystem_identity(Completed(0, (
            f"TSBTRFS_FS_TYPE\tbtrfs\nTSBTRFS_FS_UUID\t{FS_UUID.upper()}\n"
            "TSBTRFS_FS_MOUNT\t/mnt/with space\nTSBTRFS_FS_DEVICE\t/dev/sda2[/@]\n"), ""))
        self.assertEqual((identity.fstype, identity.uuid, identity.mount, identity.device),
                         ("btrfs", FS_UUID, "/mnt/with space", "/dev/sda2"))
        self.assertIsNone(parse_filesystem_identity(Completed(0, "TSBTRFS_FS_UUID\tnot-a-uuid\n", "")).uuid)
        self.assertIn("not installed", parse_filesystem_identity(Completed(0, "TSBTRFS_FS_UNAVAILABLE\tfindmnt is not installed\n", "")).note)

    def test_script_needs_no_privilege_and_handles_a_missing_findmnt(self) -> None:
        self.assertNotIn("sudo", FILESYSTEM_IDENTITY_SCRIPT)
        argv = filesystem_identity_command(["sudo", "-n", "btrfs", "filesystem", "show"], "/x y")
        self.assertEqual(argv[3:5], ["sh", "/x y"])
        with tempfile.TemporaryDirectory() as directory:
            env = {"PATH": directory}  # no findmnt here
            import subprocess
            result = subprocess.run(["/bin/sh", "-c", FILESYSTEM_IDENTITY_SCRIPT, "sh", "/"], env=env,
                                    capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertIn("not installed", parse_filesystem_identity(Completed(0, result.stdout, "")).note)

    def test_inventory_session_carries_the_snapshot_root_identity(self) -> None:
        script = inventory._remote_source_inventory_script(
            "/ts/snapshots", "/ts/cache", sudo="sudo -n", btrfs_command="btrfs", timeshift_command="timeshift",
        )
        self.assertIn("TSBTRFS_FS_IDENTITY_BEGIN", script)
        self.assertIn("findmnt", script)
        stdout = (f"before\nTSBTRFS_FS_IDENTITY_BEGIN\nTSBTRFS_FS_TYPE\tbtrfs\nTSBTRFS_FS_UUID\t{FS_UUID}\n"
                  "TSBTRFS_FS_IDENTITY_END\nafter\n")
        remaining, identity = inventory._extract_filesystem_identity_block(stdout)
        self.assertEqual(remaining, "before\nafter\n")
        self.assertEqual(identity.uuid, FS_UUID)
        self.assertEqual(inventory._extract_filesystem_identity_block("no block\n"), ("no block\n", None))


class MetadataReadTests(unittest.TestCase):
    def test_dates_the_scan_already_tried_are_not_read_again(self) -> None:
        records = {
            DATES[0]: BackupDirectoryRecord(DATES[0], "directory", {"@": "directory"}, None),
            DATES[1]: BackupDirectoryRecord(DATES[1], "directory", {"@": "directory"}, None),
        }
        records[DATES[0]].info_error = "not-regular"
        with mock.patch.object(listing, "_run_batched_commands", return_value={0: Completed(1, "", "missing")}) as batch:
            listing._read_listing_metadata(CommandEndpoint.local(), "/cache", records)
        commands = batch.call_args.args[1]
        self.assertEqual(len(commands), 1)
        self.assertIn(DATES[1], commands[0][-1])
        with mock.patch.object(listing, "_run_batched_commands", return_value={}) as batch:
            listing._read_listing_metadata(CommandEndpoint.local(), "/cache", {DATES[0]: records[DATES[0]]})
        self.assertEqual(batch.call_args.args[1], [], "nothing to read: no session")


if __name__ == "__main__":
    unittest.main()
