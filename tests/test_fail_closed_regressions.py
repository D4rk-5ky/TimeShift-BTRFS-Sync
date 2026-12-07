"""Regression tests for 0.2.20: no safety check is skipped silently.

0.2.19 could skip a check without saying so, or say so and still end as a
plain success:

* a receive whose send-side metadata read failed was recorded as verified;
* the Timeshift filesystem UUID check was skipped when either UUID was unknown;
* rebuilding state.json adopted a date on the cache alone when its listed
  Timeshift original could not be read;
* a restored payload's lineage check was skipped when a UUID was unreadable;
* retention left dates outside the rules undeleted with exit code 0;
* a missing manual snapshot after a successful ``timeshift --create`` was a
  warning;
* a failed mail/MQTT notification was only a line on stderr.

These tests need no root, Btrfs, Timeshift or SSH.
"""

from __future__ import annotations

import contextlib
import io
import json
import shlex
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from timeshift_btrfs_sync import cli, inventory, mail, monitor, retention, run_status, sync, timeshift
from timeshift_btrfs_sync.commands import CommandError, Completed, PipelineResult
from timeshift_btrfs_sync.config import load_config
from timeshift_btrfs_sync.filesystem_identity import (
    FilesystemIdentity,
    require_timeshift_filesystem_match,
    timeshift_filesystem_uuid,
)
from timeshift_btrfs_sync.models import SnapshotMeta, SubvolumeMeta
from timeshift_btrfs_sync.restore import RestoreError, _print_restore_stop_report
from timeshift_btrfs_sync.source import SourceRunner
from timeshift_btrfs_sync.state import empty_state

from test_live_monitor import TEMPLATE

FS_UUID = "5a5a5a5a-1111-4222-8333-444444444444"
DATE = "2026-10-19_10-00-00"


def ident(date: str, subvol: str, suffix: str = "") -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, date + subvol + suffix))


class SyncHarness:
    """Run the real sync_once against fake source/destination reads (as in test_live_monitor)."""

    def __init__(self, tmp: str, *, generations, received_uuid=None, source_meta_fails=None, manual_created=False):
        self.tmp = tmp
        c = load_config(TEMPLATE)
        c.source.snapshot_root = "/snapshots"
        c.source.cache_root = "/cache"
        c.source.subvolumes = ["@"]
        c.source.verify_subvolumes_at_discovery = True
        c.manual_snapshot.enabled = False
        c.manual_snapshot.comment = "fixture"
        c.manual_snapshot.marker = ""
        c.destination.target_root = Path(tmp) / "target"
        c.state_file = Path(tmp) / "state.json"
        self.config = c
        self.generations = generations
        self.received_uuid = received_uuid or (lambda calls, date, subvol: ident(date, subvol))
        self.source_meta_fails = source_meta_fails or (lambda calls: False)
        self.manual_created = manual_created
        self.calls: list = []
        self.scans: list = []
        self.recoveries: list[str] = []

    def scan(self, *_args, **_kwargs):
        rows = self.generations[min(len(self.scans), len(self.generations) - 1)]
        self.scans.append(rows)
        idx = inventory.BtrfsIndex("/snapshots", "local")
        infos = {}
        for name, tags, comment in rows:
            infos[name] = json.dumps({"type": "btrfs", "tags": tags, "comments": comment})
            idx.add(SubvolumeMeta("@", f"/snapshots/{name}/@", uuid=ident(name, "@"), readonly=True))
        listing = "\n".join(f"{n} {t} {c}" for n, t, c in rows)
        built = inventory.SourceInventory(f"UUID   : {FS_UUID}\n" + listing, idx, inventory.BtrfsIndex("/cache", "local"), infos)
        built.snapshot_filesystem = FilesystemIdentity("btrfs", FS_UUID)
        return built

    def meta(self, _ops, path, *, name=None, required=True):
        p = Path(path)
        date = p.parent.name
        if str(path).startswith(self.tmp):
            return SubvolumeMeta(name or p.name, str(path), uuid=ident(date, p.name, "received"),
                                 received_uuid=self.received_uuid(len(self.calls), date, p.name), readonly=True)
        return SubvolumeMeta(name or p.name, str(path), uuid=ident(date, p.name), readonly=True)

    def receive(self, send, receive, **_kwargs):
        self.calls.append((send, receive))
        source = shlex.split(send[-1])[-1] if send[0] == "sh" else send[-1]
        dest = shlex.split(receive[-1])[-1] if receive[0] == "sh" else receive[-1]
        (Path(dest) / Path(source).name).mkdir(parents=True, exist_ok=True)
        return PipelineResult(transferred_bytes=10)

    def ensure(self, _config, name, *_indexes):
        p = self.config.destination.target_root / "snapshots" / name
        p.mkdir(parents=True, exist_ok=True)
        return p

    def recover(self, _config, _source, state, name, *, reason, **_kwargs):
        self.recoveries.append(reason)
        # Like the real recovery: the whole date version goes (cache, destination date, state entry).
        target = self.config.destination.target_root / "snapshots" / name
        for child in sorted(target.glob("*"), reverse=True):
            child.rmdir()
        if target.exists():
            target.rmdir()
        state.get("snapshots", {}).pop(name, None)

    def source_meta(self, config, source, path, name, *, required=False, **kwargs):
        if self.source_meta_fails(len(self.calls)):
            raise RuntimeError("ssh: connection reset")
        return ORIGINAL_SOURCE_META(config, source, path, name, required=required, **kwargs)

    def run(self, state=None):
        state = empty_state() if state is None else state
        with patch.object(sync.SourceRunner, "from_config", return_value=SourceRunner.from_mode("local", None)), \
                patch.object(sync.preflight, "check_required_sync_paths"), \
                patch.object(sync, "prepare_destination"), \
                patch.object(sync.inventory, "build_source_inventory", side_effect=self.scan), \
                patch.object(sync.inventory, "build_local_btrfs_index",
                             return_value=inventory.BtrfsIndex(str(self.config.destination.target_root / "snapshots"), "local")), \
                patch.object(sync, "_recover_stale_state_snapshots_missing_from_source", return_value=0), \
                patch.object(sync, "_verify_sync_viability_before_manual_snapshot"), \
                patch.object(sync, "_maybe_create_manual_snapshot", return_value=self.manual_created), \
                patch.object(sync, "refresh_state_metadata_and_report", return_value=0), \
                patch.object(sync, "_select_parent", return_value=(None, None)), \
                patch.object(sync, "_ensure_source_send_path", side_effect=lambda _c, _s, _n, sv, *_: sv.path), \
                patch.object(sync, "_ensure_destination_snapshot_subvolume", side_effect=self.ensure), \
                patch.object(sync.BtrfsOps, "meta", lambda ops, path, **kwargs: self.meta(ops, path, **kwargs)), \
                patch.object(sync, "_sync_snapshot_info_json"), \
                patch.object(sync, "_recover_snapshot_version", side_effect=self.recover), \
                patch.object(sync, "_source_meta", side_effect=self.source_meta), \
                patch.object(sync, "stream_pipeline", side_effect=self.receive), \
                patch.object(sync.time, "sleep"), \
                patch("timeshift_btrfs_sync.reconciliation.refresh_repository_indexes",
                      return_value=(inventory.BtrfsIndex(str(self.config.destination.target_root / "snapshots"), "local"), {})), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.output = output
            result = sync.sync_once(self.config, state, dry_run=False)
        return result, state


ORIGINAL_SOURCE_META = sync._source_meta


class UnverifiedReceiveTests(unittest.TestCase):
    """#1: an unproven receive is cleaned up and sent again; it is never recorded as verified."""

    def setUp(self) -> None:
        run_status.reset()

    def test_mismatched_received_uuid_is_cleaned_and_sent_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            harness = SyncHarness(
                tmp, generations=[[(DATE, "D", "x")]],
                received_uuid=lambda calls, date, subvol: "00000000-0000-4000-8000-00000000dead" if calls == 1 else ident(date, subvol),
            )
            _result, state = harness.run()
        self.assertEqual(len(harness.calls), 2, "sent once more after the cleanup")
        self.assertEqual(len(harness.recoveries), 1)
        self.assertIn("does not match send stream UUID", harness.recoveries[0])
        self.assertEqual(state["snapshots"][DATE]["subvolumes"]["@"]["status"], "ok")
        self.assertIn("RECEIVED PAYLOAD NOT VERIFIED", harness.output.getvalue())

    def test_unreadable_send_side_is_retried_then_cleaned_and_sent_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            harness = SyncHarness(tmp, generations=[[(DATE, "D", "x")]], source_meta_fails=lambda calls: calls == 1)
            _result, state = harness.run()
        self.assertEqual(len(harness.calls), 2)
        self.assertIn("send-side metadata could not be read", harness.recoveries[0])
        self.assertIn("read failed (ssh: connection reset); retrying once", harness.output.getvalue())
        record = state["snapshots"][DATE]["subvolumes"]["@"]
        self.assertEqual(record["status"], "ok")

    def test_a_second_unproven_receive_stops_without_recording(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            harness = SyncHarness(
                tmp, generations=[[(DATE, "D", "x")]],
                received_uuid=lambda calls, date, subvol: "00000000-0000-4000-8000-00000000dead",
            )
            state = empty_state()
            with self.assertRaisesRegex(sync.SyncError, "could not be verified after 2 attempt"):
                harness.run(state)
        self.assertEqual(len(harness.calls), 2)
        self.assertNotIn(DATE, state.get("snapshots", {}))


class ManualSnapshotVerificationTests(unittest.TestCase):
    """#7: a successful `timeshift --create` must be followed by the new snapshot in the list."""

    def setUp(self) -> None:
        run_status.reset()

    def test_missing_new_snapshot_is_an_error_after_repeated_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            harness = SyncHarness(tmp, generations=[[(DATE, "D", "x")]], manual_created=True)
            with self.assertRaisesRegex(sync.SyncError, "no new snapshot with tag O"):
                harness.run()
        # one startup read plus MANUAL_SNAPSHOT_VERIFY_CHECKS re-reads, nothing sent
        self.assertEqual(len(harness.scans), 1 + sync.MANUAL_SNAPSHOT_VERIFY_CHECKS)
        self.assertEqual(harness.calls, [])

    def test_snapshot_appearing_on_a_later_check_is_confirmed(self) -> None:
        new = "2026-10-19_11-00-00"
        with tempfile.TemporaryDirectory() as tmp:
            harness = SyncHarness(
                tmp,
                generations=[[(DATE, "D", "x")], [(DATE, "D", "x")], [(DATE, "D", "x"), (new, "O", "fixture")]],
                manual_created=True,
            )
            harness.run()
        text = harness.output.getvalue()
        self.assertIn(f"confirmed new on-demand snapshot: {new}", text)
        self.assertIn(f"(check 1 of {sync.MANUAL_SNAPSHOT_VERIFY_CHECKS})", text)
        self.assertNotIn("(check 2 of", text, "confirmed on the second read")

    def test_new_snapshot_must_carry_tag_o_and_the_app_comment(self) -> None:
        config = load_config(TEMPLATE)
        config.manual_snapshot.comment = "nightly ts-btrfs-sync"
        config.manual_snapshot.marker = "ts-btrfs-sync"
        snaps = {
            "a": SnapshotMeta("a", "/s/a", tags=["D"], comment="nightly ts-btrfs-sync"),
            "b": SnapshotMeta("b", "/s/b", tags=["O"], comment="user snapshot"),
            "c": SnapshotMeta("c", "/s/c", tags=["O"], comment="nightly TS-BTRFS-SYNC"),
        }
        self.assertEqual(sync._new_manual_snapshot_names(config, snaps, set()), ["c"])
        config.manual_snapshot.comment = "nightly"  # marker not in the comment: the comment itself identifies it
        self.assertEqual(sync._new_manual_snapshot_names(config, {"d": SnapshotMeta("d", "/s/d", tags=["O"], comment="nightly")}, set()), ["d"])

    def test_paused_timeshift_is_reported_clearly(self) -> None:
        source = SimpleNamespace(run=lambda *_a, **_k: Completed(1, "Main: snapshots are currently paused\n", ""))
        with self.assertRaisesRegex(timeshift.TimeshiftSnapshotsPausedError, "snapshots are paused"):
            timeshift.create_source_manual_snapshot(source, sudo="sudo -n", timeshift_command="timeshift", comment="x")
        other = SimpleNamespace(run=lambda *_a, **_k: Completed(1, "E: low disk space\n", ""))
        with self.assertRaises(CommandError):
            timeshift.create_source_manual_snapshot(other, sudo="sudo -n", timeshift_command="timeshift", comment="x")


class TimeshiftUuidTests(unittest.TestCase):
    """#2: Timeshift prints `UUID   : <uuid>` (format "%-6s : %s", label untranslated) whenever it has a device."""

    def test_real_timeshift_header_formats(self) -> None:
        header = ("Device : /dev/dm-0 (sda2)\n" f"UUID   : {FS_UUID.upper()}\n" "Path   : /run/timeshift/1234/backup\n"
                  "Mode   : BTRFS\nStatus : OK\n")
        self.assertEqual(timeshift_filesystem_uuid(header), FS_UUID)
        self.assertEqual(timeshift_filesystem_uuid("Gerät  : /dev/sda2\n" f"UUID   : {FS_UUID}\n"), FS_UUID)
        self.assertIsNone(timeshift_filesystem_uuid("Device : Not Selected\n"))
        self.assertIsNone(timeshift_filesystem_uuid("Device : /dev/sda2\nUUID   : \n"))
        self.assertIsNone(timeshift_filesystem_uuid("UUID   : not-a-uuid\n"))

    def test_unknown_on_either_side_is_an_error(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "did not report the UUID"):
            require_timeshift_filesystem_match("Device : Not Selected\n", FS_UUID, "/s")
        with self.assertRaisesRegex(RuntimeError, "could not be read"):
            require_timeshift_filesystem_match(f"UUID   : {FS_UUID}\n", None, "/s")
        with self.assertRaisesRegex(RuntimeError, "UUID differs"):
            require_timeshift_filesystem_match(f"UUID   : {FS_UUID}\n", "99999999-1111-4222-8333-444444444444", "/s")
        require_timeshift_filesystem_match(f"UUID   : {FS_UUID}\n", FS_UUID.upper(), "/s")

    def test_restore_refuses_before_any_change_on_another_filesystem(self) -> None:
        from timeshift_btrfs_sync import restore
        config = load_config(TEMPLATE)
        built = inventory.SourceInventory(f"UUID   : {FS_UUID}\n", inventory.BtrfsIndex(config.source.snapshot_root, "local"), None)
        built.snapshot_filesystem = FilesystemIdentity("btrfs", "99999999-1111-4222-8333-444444444444")
        with patch.object(restore, "build_source_inventory", return_value=built), \
                patch.object(restore, "_scan_snapshot_directories") as scan:
            with self.assertRaisesRegex(RestoreError, "Restore refused before any change"):
                restore._timeshift_snapshots(config, SourceRunner.from_mode("local", None))
        scan.assert_not_called()


class StateRebuildProofTests(unittest.TestCase):
    """#3: a date Timeshift still lists is adopted into state.json only with its original proven."""

    def _match(self, source_meta):
        config = load_config(TEMPLATE)
        config.source.snapshot_root = "/snapshots"
        config.source.cache_root = "/cache"
        snapshot = SnapshotMeta(DATE, f"/snapshots/{DATE}", tags=["D"],
                                subvolumes={"@": SubvolumeMeta("@", f"/snapshots/{DATE}/@", uuid=ident(DATE, "@"))})
        cache_index = inventory.BtrfsIndex("/cache", "local")
        cache_index.add(SubvolumeMeta("@", f"/cache/{DATE}/@", uuid="c" * 8 + "-1111-4222-8333-444444444444",
                                      parent_uuid=ident(DATE, "@"), readonly=True))
        destination = SubvolumeMeta("@", f"/b/{DATE}/@", received_uuid="c" * 8 + "-1111-4222-8333-444444444444", readonly=True)
        with patch.object(sync, "_source_meta", side_effect=source_meta), contextlib.redirect_stdout(io.StringIO()):
            return sync._match_existing_destination_to_source(
                config, SourceRunner.from_mode("local", None), {DATE: snapshot}, snapshot_name=DATE, subvolume_name="@",
                destination_meta=destination, source_cache_index=cache_index,
            )

    def test_unreadable_listed_original_blocks_adoption(self) -> None:
        match = self._match(RuntimeError("sudo: a password is required"))
        self.assertIsNone(match[2])
        self.assertIn("could not be read", match[5])

    def test_listed_original_that_is_not_a_subvolume_blocks_adoption(self) -> None:
        match = self._match(lambda *a, **k: None)
        self.assertIsNone(match[2])
        self.assertIn("not a readable Btrfs subvolume", match[5])

    def test_one_failed_read_is_retried(self) -> None:
        reads = iter([RuntimeError("timeout"), SubvolumeMeta("@", f"/snapshots/{DATE}/@", uuid=ident(DATE, "@"), readonly=False)])

        def source_meta(*_a, **_k):
            value = next(reads)
            if isinstance(value, Exception):
                raise value
            return value

        match = self._match(source_meta)
        self.assertEqual(match[2], f"/cache/{DATE}/@", "cache proven against the readable original")


class RestoreStopReportTests(unittest.TestCase):
    """#4: a stopped restore says how far it got and what the rollback removed."""

    def test_report_lists_progress_rollback_and_safety_snapshot(self) -> None:
        plan = SimpleNamespace(restore_names=["a", "b"], chain_names=["a", "b"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            _print_restore_stop_report(
                RestoreError("Restored Timeshift payload lineage could not be proven"), plan=plan,
                chain_received=["a"], staging_created=[], committed=[], pre_restore_snapshot_name="2026-12-07_04-00-00",
                rolled_back=True, cleanup_errors=[],
            )
        text = out.getvalue()
        for expected in ("RESTORE STOPPED", "lineage could not be proven", "received:   1 of 2", "committed:  0 of 2",
                         "rollback:   complete", "pre-restore safety snapshot kept: 2026-12-07_04-00-00"):
            self.assertIn(expected, text)

    def test_incomplete_rollback_lists_leftovers(self) -> None:
        plan = SimpleNamespace(restore_names=["a"], chain_names=["a"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            _print_restore_stop_report(RuntimeError("x"), plan=plan, chain_received=["a"], staging_created=["a"],
                                       committed=["a"], pre_restore_snapshot_name=None, rolled_back=True,
                                       cleanup_errors=["could not remove /s/a"])
        self.assertIn("rollback:   INCOMPLETE", out.getvalue())
        self.assertIn("could not remove /s/a", out.getvalue())


class RetentionHeldBackTests(unittest.TestCase):
    """#5: a date outside the rules that is not deleted makes the run 'completed with warnings'."""

    def setUp(self) -> None:
        run_status.reset()

    def _prune(self, *, dry_run: bool):
        from test_cleanup_progress import _config, _name, _state
        config = _config(cleanup_enabled=False)
        config.source.cleanup_superseded_cache = False
        state = _state([_name(1)])
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(retention, "build_prune_plan", return_value=retention.PrunePlan(delete={_name(1)})), \
                patch.object(retention, "_delete_destination_snapshot_for_prune", return_value=False), \
                patch.object(retention, "save_state"):
            retention.prune(config, state, dry_run=dry_run, yes_delete=True)
        return _name(1)

    def test_failed_deletion_is_held_back(self) -> None:
        name = self._prune(dry_run=False)
        held = run_status.collected()
        self.assertEqual(len(held), 1)
        self.assertIn("outside the retention rules were not deleted", held[0])
        self.assertIn(name, held[0])

    def test_dry_run_holds_nothing_back(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(retention, "build_prune_plan", return_value=retention.PrunePlan()), \
                patch.object(retention, "save_state"):
            from test_cleanup_progress import _config, _state
            retention.prune(_config(cleanup_enabled=False), _state([]), dry_run=True, yes_delete=False)
        self.assertEqual(run_status.collected(), [])


class WarningStatusTests(unittest.TestCase):
    """Items 5-8: held-back work ends with exit code 4 and a 'warning' notification; failed channels are cross-reported."""

    def setUp(self) -> None:
        run_status.reset()
        self.config = load_config(TEMPLATE)
        self.config.log_dir = None
        self.config.mqtt.enabled = True
        self.config.mail.enabled = True
        self.config.mail.smtp_host = "smtp.example.invalid"
        self.config.mail.from_addr = "backup@example.invalid"
        self.config.mail.to_addr = "admin@example.invalid"

    def _run(self, callback, *, mqtt=None, mail_send=None):
        sent = {"mqtt": [], "mail": []}

        def publish(_cfg, payload):
            if mqtt:
                mqtt(payload)
            sent["mqtt"].append(payload)

        def send(_cfg, payload, attachments=None):
            if mail_send:
                mail_send(payload)
            sent["mail"].append(payload)

        with patch.object(cli, "publish_status", side_effect=publish), patch.object(cli, "send_mail_status", side_effect=send), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli._with_logging(self.config, "prune", callback)
        return code, sent, err.getvalue()

    def test_held_back_item_gives_exit_4_and_warning_state(self) -> None:
        def work():
            run_status.held_back("retention: 1 date(s) outside the retention rules were not deleted")
            return 0
        code, sent, _err = self._run(work)
        self.assertEqual(code, run_status.WARNING_EXIT_CODE)
        self.assertEqual(sent["mqtt"][0]["state"], "warning")
        self.assertFalse(sent["mqtt"][0]["success"])
        self.assertEqual(sent["mail"][0]["warnings"], ["retention: 1 date(s) outside the retention rules were not deleted"])

    def test_clean_run_stays_success_and_items_do_not_leak_into_the_next_run(self) -> None:
        run_status.held_back("left over from an earlier run")
        code, sent, _err = self._run(lambda: 0)
        self.assertEqual(code, 0)
        self.assertEqual(sent["mqtt"][0]["state"], "success")

    def test_mqtt_failure_is_carried_by_mail_and_turns_success_into_warning(self) -> None:
        def broken(_payload):
            raise OSError("broker unreachable")
        code, sent, err = self._run(lambda: 0, mqtt=broken)
        self.assertEqual(code, run_status.WARNING_EXIT_CODE)
        self.assertIn("MQTT notification failed: broker unreachable", sent["mail"][0]["notification_errors"][0])
        self.assertIn("WARNING: MQTT notification failed", err)

    def test_mail_failure_is_published_again_on_mqtt(self) -> None:
        def broken(_payload):
            raise OSError("smtp refused")
        code, sent, _err = self._run(lambda: 0, mail_send=broken)
        self.assertEqual(code, run_status.WARNING_EXIT_CODE)
        self.assertEqual(len(sent["mqtt"]), 2)
        self.assertIn("mail notification failed: smtp refused", sent["mqtt"][1]["notification_errors"][0])

    def test_failure_payload_still_lists_held_back_items(self) -> None:
        def work():
            run_status.held_back("state.json: 1 backup date could not be proven")
            raise RuntimeError("transfer failed")
        sent = {"mqtt": []}
        with patch.object(cli, "publish_status", side_effect=lambda _c, p: sent["mqtt"].append(p)), \
                patch.object(cli, "send_mail_status"), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(RuntimeError):
            cli._with_logging(self.config, "sync", work)
        self.assertEqual(sent["mqtt"][0]["state"], "failure")
        self.assertEqual(sent["mqtt"][0]["warnings"], ["state.json: 1 backup date could not be proven"])

    def test_mail_subject_and_body_name_the_warning(self) -> None:
        payload = {"state": "warning", "success": False, "name": "job", "warnings": ["retention: x"],
                   "notification_errors": ["MQTT notification failed: y"]}
        self.assertEqual(mail._subject(self.config.mail, payload), f"{self.config.mail.subject_prefix} WARNING: job")
        body = mail._body(self.config.mail, payload, attached=[], skipped=[])
        self.assertIn("Held back (completed with warnings):\n- retention: x", body)
        self.assertIn("Notification problems:\n- MQTT notification failed: y", body)


class HeldBackResolutionTests(unittest.TestCase):
    """Found in the real-Timeshift lab: a date left out of state.json because its receive was interrupted is
    cleaned up and transferred by the same run; it must not leave a false warning behind."""

    def setUp(self) -> None:
        run_status.reset()

    def test_resolved_item_is_withdrawn_and_others_stay(self) -> None:
        run_status.held_back("state.json: backup date A could not be proven", key="state-date:A")
        run_status.held_back("state.json: backup date B could not be proven", key="state-date:B")
        run_status.held_back("state.json: backup date A again", key="state-date:A")
        run_status.resolve("state-date:A")
        run_status.resolve("state-date:never-recorded")
        self.assertEqual(run_status.collected(), ["state.json: backup date B could not be proven"])

    def test_completed_transfer_withdraws_its_state_date_item(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            harness = SyncHarness(tmp, generations=[[(DATE, "D", "x")]])
            run_status.held_back(f"state.json: backup date {DATE} could not be proven", key=f"state-date:{DATE}")
            run_status.held_back("state.json: backup date 2026-01-01_00-00-00 could not be proven",
                                 key="state-date:2026-01-01_00-00-00")
            harness.run()
        self.assertEqual(run_status.collected(), ["state.json: backup date 2026-01-01_00-00-00 could not be proven"])


class LiveMonitorWarningTests(unittest.TestCase):
    def test_held_back_run_is_published_as_warning(self) -> None:
        config = load_config(TEMPLATE)
        config.mqtt_monitor.enabled = True
        config.mqtt_monitor.discovery = False
        published = []
        with patch.object(monitor, "publish_messages", side_effect=lambda _b, messages, **_k: published.extend(messages)):
            run_status.held_back("from an earlier run; cleared when the monitor starts")
            with monitor.LiveMonitor(config, "/jobs/a.toml") as live:
                run_status.held_back("retention: 1 date not deleted")
        self.assertEqual(live._result["status"], "warning")
        self.assertEqual(live._result["exit_code"], run_status.WARNING_EXIT_CODE)
        self.assertEqual(live._result["warnings"], ["retention: 1 date not deleted"])
        self.assertTrue(any(body.get("event") == "completed_with_warnings" for _t, body, _r in published))


if __name__ == "__main__":
    unittest.main()
