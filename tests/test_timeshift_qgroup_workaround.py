"""0.2.27: work around Timeshift's qgroup bug when it deletes the app's own snapshots.

On Btrfs, ``timeshift --delete`` deletes one subvolume, then tries to destroy
its qgroup; when that fails, older Timeshift releases stop the whole removal
(the other subvolumes, info.json and the folder stay) and may still exit 0.
The app recognises exactly that output, repeats ``timeshift --delete`` (at
most one attempt per subvolume plus one), verifies each attempt with
``timeshift --list``, then classifies the result by the source's quota state.

The Timeshift output below is taken from a real run (Timeshift on Ubuntu,
quotas off). No root, Btrfs, Timeshift or SSH is needed.
"""

from __future__ import annotations

import contextlib
import io
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from timeshift_btrfs_sync import retention, run_status, timeshift

from test_manual_snapshot_retention import _config, _destination_index, _synced_state_entry

NAME = "2026-08-12_20-23-39"
OTHER = "2026-12-07_21-09-53"
APP = "ts-btrfs-sync automatic on-demand snapshot"


def attempt(deleted: str | None, sub_id: int | None, *, removed: bool = False) -> str:
    """Timeshift's own delete output for one attempt."""

    lines = ["Mounted '/dev/sda5' at '/run/timeshift/1442196/backup'", "-" * 78, f"Removing snapshot: {NAME}"]
    if deleted:
        lines += [f"Deleting subvolume: {deleted} (Id:{sub_id})", f"Deleted subvolume: {deleted} (Id:{sub_id})", "",
                  f"Destroying qgroup: 0/{sub_id}", f"E: Failed to destroy qgroup: '0/{sub_id}'",
                  f"E: Failed to remove snapshot: {NAME}"]
    if removed:
        lines += [f"Deleted directory: /run/timeshift/1442196/backup/timeshift-btrfs/snapshots/{NAME}",
                  f"Removed snapshot: {NAME}"]
    lines.append("-" * 78)
    return "\n".join(lines) + "\n"


def listing(*names: str, rc: int = 0) -> str:
    rows = "".join(f"{i}    >  {n}  O      {APP}\n" for i, n in enumerate(names))
    return (f"{timeshift.DELETE_VERIFY_MARKER}\t{rc}\nDevice : /dev/sda5\nMode   : BTRFS\n\n"
            f"Num     Name                 Tags   Description\n{'-' * 78}\n{rows}")


class FakeSource:
    """Plays one scripted reply per delete attempt and answers ``btrfs qgroup show``."""

    def __init__(self, replies: list[str], quota_reply=(1, "", "ERROR: can't list qgroups: quotas not enabled")):
        self.replies = list(replies)
        self.quota_reply = quota_reply
        self.commands: list[str] = []

    def run(self, command, **_kwargs):
        self.commands.append(command)
        if " qgroup show " in command:
            rc, out, err = self.quota_reply
            return SimpleNamespace(returncode=rc, stdout=out, stderr=err)
        return SimpleNamespace(returncode=0, stdout=self.replies.pop(0), stderr="")

    @property
    def deletes(self) -> int:
        return sum("--delete" in c for c in self.commands)


def delete(source: FakeSource):
    with contextlib.redirect_stdout(io.StringIO()):
        return timeshift.delete_source_manual_snapshot(
            source, snapshot_root="/timeshift/snapshots", sudo="sudo -n", timeshift_command="timeshift",
            snapshot_name=NAME, btrfs_command="btrfs", subvolume_count=2)


class PatternTests(unittest.TestCase):
    def test_exact_qgroup_abort_is_recognised(self) -> None:
        self.assertEqual(timeshift.timeshift_qgroup_abort(attempt("@", 12478), NAME), "0/12478")

    def test_anything_else_is_not(self) -> None:
        good = attempt("@", 12478)
        cases = {
            "qgroup of another subvolume": good.replace("'0/12478'", "'0/99'"),
            "another snapshot name": good.replace(f"E: Failed to remove snapshot: {NAME}", "E: Failed to remove snapshot: 2026-01-01_00-00-00"),
            "an extra error line": good.replace("Destroying qgroup", "E: btrfs returned an error: 256\nDestroying qgroup"),
            "no subvolume deleted": good.replace(f"Deleted subvolume: @ (Id:12478)", ""),
            "remove line missing": good.replace(f"E: Failed to remove snapshot: {NAME}\n", ""),
            "a different failure": f"Removing snapshot: {NAME}\nE: ERROR: Could not destroy subvolume/snapshot: Directory not empty\nE: Failed to remove snapshot: {NAME}\n",
            "busy": "Another instance of this application is running (PID=4242)\n",
        }
        for label, output in cases.items():
            with self.subTest(label):
                self.assertIsNone(timeshift.timeshift_qgroup_abort(output, NAME))


class DeleteTests(unittest.TestCase):
    def test_command_lists_timeshift_whatever_delete_returned(self) -> None:
        command = timeshift.delete_remote_manual_snapshot_cmd("sudo -n", "timeshift", NAME)
        self.assertIn(f"timeshift --delete --snapshot {NAME} --scripted --yes; rc=$?;", command)
        self.assertTrue(command.endswith("&& sudo -n timeshift --list"))

    def test_three_attempts_finish_the_delete_with_quotas_off(self) -> None:
        source = FakeSource([attempt("@", 12478) + listing(NAME, OTHER),
                             attempt("@home", 12479) + listing(NAME, OTHER),
                             attempt(None, None, removed=True) + listing(OTHER)])
        result = delete(source)
        self.assertEqual((result.attempts, result.failed_qgroups, result.quotas), (3, ["0/12478", "0/12479"], "off"))
        self.assertEqual(source.deletes, 3)

    def test_quotas_on_is_reported_as_on(self) -> None:
        source = FakeSource([attempt("@", 7) + listing(NAME), attempt(None, None, removed=True) + listing()],
                            quota_reply=(0, "qgroupid rfer excl\n0/5 16.00KiB 16.00KiB\n", ""))
        self.assertEqual(delete(source).quotas, "on")

    def test_a_clean_delete_needs_no_quota_check(self) -> None:
        source = FakeSource([attempt(None, None, removed=True) + listing(OTHER)])
        result = delete(source)
        self.assertEqual((result.attempts, result.failed_qgroups, result.quotas), (1, [], ""))
        self.assertEqual(len(source.commands), 1)

    def test_still_listed_after_the_last_attempt_is_a_failure(self) -> None:
        source = FakeSource([attempt("@", 1) + listing(NAME), attempt("@home", 2) + listing(NAME), attempt("@x", 3) + listing(NAME)])
        with self.assertRaisesRegex(RuntimeError, "still listed after 3 timeshift --delete attempts"):
            delete(source)
        self.assertEqual(source.deletes, 3)

    def test_any_other_error_fails_at_once_with_timeshifts_errors(self) -> None:
        output = (f"Removing snapshot: {NAME}\nE: ERROR: Could not destroy subvolume/snapshot: Directory not empty\n"
                  f"E: Failed to remove snapshot: {NAME}\n")
        source = FakeSource([output + listing(NAME)])
        with self.assertRaisesRegex(RuntimeError, "still listed.*Directory not empty"):
            delete(source)
        self.assertEqual(source.deletes, 1)

    def test_a_non_zero_timeshift_exit_with_the_same_output_is_handled_the_same(self) -> None:
        source = FakeSource([attempt("@", 1) + listing(NAME, rc=1), attempt(None, None, removed=True) + listing(rc=0)])
        self.assertEqual(delete(source).attempts, 2)


class ClassificationTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()
        self.config = _config(retention_count=1)
        self.state = {"version": 4, "snapshots": {NAME: _synced_state_entry(NAME, app=True)}}

    def _run(self, outcome):
        index = {NAME: SimpleNamespace(name=NAME, tags=["O"], comment=APP)}
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                patch.object(timeshift, "delete_source_manual_snapshot", return_value=outcome):
            ok = retention._delete_source_timeshift_snapshot_for_prune(self.config, self.state, SimpleNamespace(), index, NAME)
        return ok, out.getvalue(), run_status.collected()

    def test_quotas_off_is_a_clean_delete_with_a_note(self) -> None:
        ok, out, items = self._run(timeshift.TimeshiftDeleteResult(3, ["0/1", "0/2"], "off"))
        self.assertTrue(ok)
        self.assertIn("Timeshift qgroup bug worked around (3 attempts; quotas are off", out)
        self.assertEqual(items, [])

    def test_quotas_on_deletes_with_one_warning(self) -> None:
        ok, _out, items = self._run(timeshift.TimeshiftDeleteResult(3, ["0/1", "0/2"], "on"))
        self.assertTrue(ok)
        self.assertEqual(len(items), 1)
        self.assertIn("could not destroy qgroup 0/1, 0/2", items[0])
        self.assertIn("sudo btrfs qgroup clear-stale /", items[0])

    def test_unknown_quota_state_is_treated_like_on(self) -> None:
        ok, _out, items = self._run(timeshift.TimeshiftDeleteResult(2, ["0/1"], "unknown"))
        self.assertTrue(ok)
        self.assertIn("unknown state", items[0])

    def test_a_real_failure_keeps_everything(self) -> None:
        index = {NAME: SimpleNamespace(name=NAME, tags=["O"], comment=APP)}
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(timeshift, "delete_source_manual_snapshot", side_effect=RuntimeError("still listed after 3")):
            ok = retention._delete_source_timeshift_snapshot_for_prune(self.config, self.state, SimpleNamespace(), index, NAME)
        self.assertFalse(ok)
        self.assertIn(NAME, index)


class SameRunTests(unittest.TestCase):
    def test_backup_and_cache_go_in_the_same_run(self) -> None:
        run_status.reset()
        base = _config(retention_count=1)
        cfg = replace(base, retention=replace(base.retention, keep_latest=False, follow_autosnap_apt=False,
                                              follow_removed_ondemand=False))
        cfg.source.cleanup_superseded_cache = False
        newer = "2026-12-01_10-00-00"
        state = {"version": 4, "snapshots": {n: _synced_state_entry(n, app=True) for n in (NAME, newer)}}
        for n in (NAME, newer):
            state["snapshots"][n]["tags"], state["snapshots"][n]["comment"] = ["O"], APP
        source = {n: SimpleNamespace(name=n, tags=["O"], comment=APP) for n in (NAME, newer)}
        backups: list[str] = []
        outcome = timeshift.TimeshiftDeleteResult(3, ["0/1", "0/2"], "off")
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(retention.inventory, "build_local_btrfs_index", return_value=_destination_index([NAME, newer])), \
                patch.object(timeshift, "delete_source_manual_snapshot", return_value=outcome), \
                patch.object(retention, "_delete_destination_snapshot_for_prune", side_effect=lambda _c, n: backups.append(n) or True), \
                patch.object(retention.SourceRunner, "from_config"), \
                patch.object(retention, "save_state"):
            retention.prune(cfg, state, dry_run=False, yes_delete=True, source_timeshift_index=source)
        self.assertEqual(backups, [NAME])
        self.assertNotIn(NAME, state["snapshots"])
        self.assertEqual(run_status.collected(), [])


if __name__ == "__main__":
    unittest.main()
