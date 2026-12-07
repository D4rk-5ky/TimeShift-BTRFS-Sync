"""Regression tests for 0.2.23, from a real run that ended "completed with warnings" with 26 items.

* A "now tracked for retention" warning is withdrawn when the same run prunes
  that date from both places (25 of the 26 items).
* The other 6 items (the app's own Timeshift snapshots held back on every
  run) are covered by ``test_app_snapshot_count.py``: since 0.2.24 the
  Timeshift side is retired by count alone and the backup side by the
  retention rules, so the two can no longer disagree.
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
from pathlib import Path
from unittest.mock import patch

from timeshift_btrfs_sync import cli, retention, run_status
from timeshift_btrfs_sync.config import load_config
from timeshift_btrfs_sync.log import RunLogger, compact_command_output
from timeshift_btrfs_sync.mail import MailConfig, _filter_attachments

from test_manual_snapshot_retention import _config

TEMPLATE = Path(__file__).resolve().parents[1] / "timeshift_btrfs_sync" / "data" / "config.example.toml"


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
