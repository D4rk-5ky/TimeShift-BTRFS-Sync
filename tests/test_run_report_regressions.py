"""Regression tests for 0.2.23, from a real run that ended "completed with warnings" with 26 items.

* A "now tracked for retention" warning is withdrawn when the same run prunes
  that date from both places (25 of the 26 items).
* The app's own Timeshift snapshot follows the backup plan: when the backup
  plan deletes it, ``timeshift --delete`` is a candidate even if a plan built
  from Timeshift's own list would keep it (the other 6 items, repeated on
  every run). Complete-backup proof is still required.
* A failed mail/MQTT notification is listed in the warning block also when
  the run already ends with exit code 4, and is written once to .err and once
  to .log.
* Command output in .log no longer repeats whole-filesystem subvolume lists.
* Mail attachments are capped at 5000000 bytes by default.

No root, Btrfs, Timeshift, SSH or mail server is needed.
"""

from __future__ import annotations

import base64
import contextlib
import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from timeshift_btrfs_sync import cli, retention, run_status
from timeshift_btrfs_sync.config import load_config
from timeshift_btrfs_sync.log import RunLogger, compact_command_output
from timeshift_btrfs_sync.mail import MailConfig, _filter_attachments
from timeshift_btrfs_sync.models import SnapshotMeta

from test_manual_snapshot_retention import _config, _destination_index, _synced_state_entry

TEMPLATE = Path(__file__).resolve().parents[1] / "timeshift_btrfs_sync" / "data" / "config.example.toml"
APP_COMMENT = "ts-btrfs-sync automatic on-demand snapshot"


class TrackedWarningWithdrawnTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()

    def _prune_tracked(self, *, cache_ok: bool) -> str:
        name = "2025-11-08_16-00-02"
        state = {"version": 4, "snapshots": {}, "tracked_dates": {name: {
            "name": name, "tags": [], "comment": None, "created": name, "tags_source": "unknown",
            "in_backup": False, "in_cache": True, "reason": "send-cache copy without a backup copy"}}}
        run_status.held_back(f"state.json: date {name} (send cache) is now tracked for retention", key=f"state-date:{name}")
        result = type("R", (), {"success": cache_ok, "errors": [] if cache_ok else ["busy"], "remaining": []})()
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(retention, "build_prune_plan", return_value=retention.PrunePlan(delete_tracked={name})), \
                patch.object(retention, "delete_subvolume_tree", return_value=result), \
                patch.object(retention.SourceRunner, "from_config"), \
                patch.object(retention, "save_state"):
            retention.prune(_config(cleanup_enabled=False), state, dry_run=False, yes_delete=True)
        return name

    def test_warning_is_withdrawn_when_the_date_is_pruned_in_the_same_run(self) -> None:
        self._prune_tracked(cache_ok=True)
        self.assertEqual(run_status.collected(), [])

    def test_warning_stays_when_the_date_could_not_be_pruned(self) -> None:
        name = self._prune_tracked(cache_ok=False)
        items = run_status.collected()
        self.assertTrue(any("now tracked" in item and name in item for item in items))
        self.assertTrue(any("could not" in item or "kept" in item for item in items if "now tracked" not in item))


def _snap(name: str, tags: list[str], *, app: bool) -> SnapshotMeta:
    return SnapshotMeta(name=name, path=f"/timeshift/snapshots/{name}", tags=tags,
                        comment=APP_COMMENT if app else None, created=name)


def _entry(name: str, tags: list[str], *, app: bool) -> dict:
    entry = _synced_state_entry(name, app=app)
    entry["tags"] = list(tags)
    entry["comment"] = APP_COMMENT if app else None
    return entry


class BackupPlanGovernsAppSnapshotTests(unittest.TestCase):
    """The user's case: Timeshift holds exactly ``hourly`` H tags, the backup holds more."""

    def setUp(self) -> None:
        base = _config(retention_count=1)
        self.config = replace(base, retention=replace(base.retention, hourly=3, timeshift_age_rule=True, keep_commented=True))
        self.old_app, self.new_app, self.plain = "2025-01-01_01-00-00", "2025-01-05_01-00-00", "2025-01-02_01-00-00"
        # Timeshift: 3 H tags (= hourly), so a plan from its list keeps every one of them.
        self.source = {s.name: s for s in (
            _snap(self.old_app, ["O", "H"], app=True),
            _snap(self.plain, ["H"], app=False),
            _snap(self.new_app, ["O", "H"], app=True),
        )}
        # The backup also keeps two hourly dates Timeshift already removed (last-known tag H).
        stale = ["2025-01-03_01-00-00", "2025-01-04_01-00-00"]
        self.state = {"version": 4, "snapshots": {
            self.old_app: _entry(self.old_app, ["O", "H"], app=True),
            self.plain: _entry(self.plain, ["H"], app=False),
            self.new_app: _entry(self.new_app, ["O", "H"], app=True),
            **{n: _entry(n, ["H"], app=False) for n in stale},
        }}

    def test_the_two_plans_disagree_exactly_as_in_the_report(self) -> None:
        backup_plan = retention.build_prune_plan(self.config, self.state)
        self.assertIn(self.old_app, backup_plan.delete)
        self.assertEqual(retention._source_app_retention_delete_names(self.config, self.source), set(),
                         "a plan from Timeshift's list alone keeps it, which held it back on every run")

    def test_backup_plan_makes_the_app_snapshot_a_timeshift_delete_candidate(self) -> None:
        backup_plan = retention.build_prune_plan(self.config, self.state)
        candidates = retention._source_app_retention_delete_names(
            self.config, self.source, state=self.state, backup_plan=backup_plan)
        self.assertEqual(candidates, {self.old_app})

    def test_complete_backup_proof_is_still_required(self) -> None:
        backup_plan = retention.build_prune_plan(self.config, self.state)
        candidates = retention._source_app_retention_delete_names(
            self.config, self.source, state=self.state, backup_plan=backup_plan)
        proven, _ = retention._authorized_source_timeshift_delete_names(
            self.config, self.state, self.source, _destination_index(list(self.state["snapshots"])), candidates)
        self.assertEqual(proven, {self.old_app})
        missing = [n for n in self.state["snapshots"] if n != self.old_app]
        unproven, _ = retention._authorized_source_timeshift_delete_names(
            self.config, self.state, self.source, _destination_index(missing), candidates)
        self.assertEqual(unproven, set())

    def test_a_date_the_backup_plan_keeps_is_never_a_candidate(self) -> None:
        keep_all = retention.PrunePlan(keep=set(self.state["snapshots"]))
        self.assertEqual(retention._source_app_retention_delete_names(
            self.config, self.source, state=self.state, backup_plan=keep_all), set())

    def test_dates_the_backup_does_not_know_still_follow_timeshifts_list(self) -> None:
        legacy = "2024-06-01_01-00-00"
        source = {**self.source, legacy: _snap(legacy, ["O"], app=True)}
        plan = retention.build_prune_plan(self.config, self.state)
        candidates = retention._source_app_retention_delete_names(self.config, source, state=self.state, backup_plan=plan)
        self.assertIn(legacy, candidates)
        tracked_state = {**self.state, "tracked_dates": {legacy: {"name": legacy}}}
        candidates = retention._source_app_retention_delete_names(self.config, source, state=tracked_state, backup_plan=plan)
        self.assertNotIn(legacy, candidates, "a tracked date never loses its Timeshift original")

    def test_prune_authorizes_and_deletes_the_app_snapshot(self) -> None:
        seen: dict[str, set] = {}

        def item(_config, _state, plan, _runner, _index, allowed, name, **_kwargs):
            seen[name] = set(allowed)
            return True

        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(retention.inventory, "build_local_btrfs_index",
                             return_value=_destination_index(list(self.state["snapshots"]))), \
                patch.object(retention, "_delete_prune_item", side_effect=item), \
                patch.object(retention.SourceRunner, "from_config"), \
                patch.object(retention, "save_state"):
            run_status.reset()
            retention.prune(self.config, self.state, dry_run=False, yes_delete=True, source_timeshift_index=dict(self.source))
        self.assertIn(self.old_app, seen)
        self.assertIn(self.old_app, seen[self.old_app], "timeshift --delete is authorized for it")
        self.assertFalse(any("not deleted" in item for item in run_status.collected()))


class NotificationFailureReportTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.config = load_config(TEMPLATE)
        self.config.log_dir = Path(self.tmp.name)
        self.config.mqtt.enabled = False
        self.config.mail.enabled = True
        self.config.mail.notify_on_success = True
        self.config.mail.smtp_host = "smtp.example.invalid"
        self.config.mail.from_addr = "backup@example.invalid"
        self.config.mail.to_addr = "admin@example.invalid"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, work):
        def refuse(*_args, **_kwargs):
            raise OSError("message too large")
        with patch.object(cli, "send_mail_status", side_effect=refuse), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli._with_logging(self.config, "prune", work, finalizer=lambda _exc: "CLEANUP SUMMARY\n")
        files = {p.suffix: p.read_text(encoding="utf-8") for p in Path(self.tmp.name).iterdir()}
        return code, out.getvalue(), err.getvalue(), files

    def test_failed_mail_joins_the_block_when_the_run_already_has_warnings(self) -> None:
        def work():
            run_status.held_back("retention: 6 date(s) outside the retention rules were not deleted")
            return 0
        code, out, err, files = self._run(work)
        self.assertEqual(code, run_status.WARNING_EXIT_CODE)
        for text in (out, files[".log"], files[".succes"]):
            self.assertIn("held back: 2 item(s)", text)
            self.assertIn("- mail notification failed: message too large", text)
        self.assertEqual(err.count("WARNING: mail notification failed"), 1)
        self.assertEqual(files[".err"].count("WARNING: mail notification failed"), 1, "written once to .err")
        self.assertIn("WARNING: mail notification failed: message too large", files[".log"])

    def test_failed_mail_turns_a_clean_run_into_warnings(self) -> None:
        code, out, _err, _files = self._run(lambda: 0)
        self.assertEqual(code, run_status.WARNING_EXIT_CODE)
        self.assertIn("held back: 1 item(s)", out)


def _b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


class LogCompactionTests(unittest.TestCase):
    LISTING = "".join(f"ID {256 + i} gen {9000 + i} top level 5 path snapshots/2026-11-{i % 28 + 1:02d}/@\n" for i in range(300))

    def test_long_subvolume_list_becomes_a_count(self) -> None:
        text = "TSBTRFS_LIST_BEGIN\t/snapshots\n" + self.LISTING + "TSBTRFS_LIST_END\t/snapshots\n"
        out = compact_command_output(text)
        self.assertEqual(out, "TSBTRFS_LIST_BEGIN\t/snapshots\n[300 btrfs subvolume list lines not logged]\nTSBTRFS_LIST_END\t/snapshots\n")

    def test_short_listing_and_other_lines_are_kept(self) -> None:
        text = "ID 256 gen 1 top level 5 path @\nID 257 gen 2 top level 5 path @home\nUUID: x\n"
        self.assertEqual(compact_command_output(text), text)

    def test_long_base64_probe_field_becomes_its_size(self) -> None:
        payload = _b64(self.LISTING)
        line = f"TSBTRFS_TREE_PROBE\tchildren\t0\t{payload}"
        self.assertEqual(compact_command_output(line),
                         f"TSBTRFS_TREE_PROBE\tchildren\t0\t<base64 not logged: {len(self.LISTING)} bytes, 300 lines>")

    def test_subvolume_show_payload_and_non_base64_text_are_kept(self) -> None:
        show = "TSBTRFS_TREE_PROBE\tshow\t0\t" + _b64("Name: @\nUUID: 0b5775a6\nParent UUID: -\n" * 20)
        self.assertEqual(compact_command_output(show), show)
        prose = "note\t" + "x y " * 2000
        self.assertEqual(compact_command_output(prose), prose)

    def test_run_logger_writes_the_compact_form_to_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            logger = RunLogger(Path(tmp), "job")
            logger.completed(["btrfs", "subvolume", "list", "/x"], 0, self.LISTING, "")
            logger.close()
            text = logger.log_path.read_text(encoding="utf-8")
        self.assertIn("[300 btrfs subvolume list lines not logged]", text)
        self.assertNotIn("ID 300 gen", text)


class AttachmentCapDefaultTests(unittest.TestCase):
    def test_default_cap_is_five_million_bytes(self) -> None:
        self.assertEqual(MailConfig().max_attachment_bytes, 5_000_000)
        self.assertEqual(load_config(TEMPLATE).mail.max_attachment_bytes, 5_000_000)

    def test_a_larger_file_is_left_out_and_named(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            big, small = Path(tmp) / "run.log", Path(tmp) / "run.succes"
            big.write_bytes(b"x" * 5_000_001)
            small.write_text("summary\n")
            attached, skipped = _filter_attachments(MailConfig(), [big, small])
        self.assertEqual(attached, [small])
        self.assertEqual(skipped, ["run.log: 5000001 bytes exceeds mail.max_attachment_bytes=5000000"])


if __name__ == "__main__":
    unittest.main()
