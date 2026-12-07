"""0.2.26: your own on-demand snapshot deleted in Timeshift leaves the send cache and the backup.

With ``retention.follow_removed_ondemand`` (default true), a normal/user-created
tag O snapshot that ``state.json`` records (proven pair or tracked date) and
that Timeshift no longer lists is removed from the send cache and the backup,
wherever its copies are, including a backup-only last copy.

No root, Btrfs, Timeshift or SSH is needed.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from timeshift_btrfs_sync import retention, run_status
from timeshift_btrfs_sync.config import load_config

from test_manual_snapshot_retention import _config, _synced_state_entry

TEMPLATE = Path(__file__).resolve().parents[1] / "timeshift_btrfs_sync" / "data" / "config.example.toml"
MINE, MINE_TAGGED, BACKUP_ONLY, LISTED = "2025-04-01_10-00-00", "2025-04-02_10-00-00", "2025-04-03_10-00-00", "2025-04-04_10-00-00"
APP, APT = "2025-04-05_10-00-00", "2025-04-06_10-00-00"
TRACKED = "2025-03-01_10-00-00"
NEWEST = "2025-04-09_10-00-00"


def entry(name: str, tags: list[str], comment: str | None = "my own snapshot") -> dict:
    record = _synced_state_entry(name)
    record["tags"], record["comment"] = list(tags), comment
    return record


def config(**retention_changes):
    base = _config(retention_count=10)
    settings = {"hourly": 36, "daily": 7, "weekly": 4, "monthly": 12, "cleanup_ondemand": False,
                "keep_latest_common_parent": False, "follow_autosnap_apt": False, **retention_changes}
    return replace(base, retention=replace(base.retention, **settings))


def state() -> dict:
    return {"version": 4, "snapshots": {
        MINE: entry(MINE, ["O"]),
        MINE_TAGGED: entry(MINE_TAGGED, ["O", "H", "D", "W", "M"]),
        BACKUP_ONLY: entry(BACKUP_ONLY, ["O"], "Initial install"),
        LISTED: entry(LISTED, ["O"]),
        APP: entry(APP, ["O"], "ts-btrfs-sync automatic on-demand snapshot"),
        APT: entry(APT, ["O"], "{timeshift-autosnap-apt} {created before call to APT}"),
        NEWEST: entry(NEWEST, ["D"], None),
    }, "tracked_dates": {TRACKED: {
        "name": TRACKED, "tags": ["O"], "comment": "mine", "created": TRACKED, "tags_source": "backup info.json",
        "in_backup": True, "in_cache": False, "reason": "backup copy only"}}}


# Timeshift lists only LISTED and NEWEST: you deleted the other ones there.
TIMESHIFT = {LISTED, NEWEST}
MY_DELETED = {MINE, MINE_TAGGED, BACKUP_ONLY}


class SettingTests(unittest.TestCase):
    def test_default_is_on_and_can_be_turned_off(self) -> None:
        self.assertTrue(load_config(TEMPLATE).retention.follow_removed_ondemand)
        text = TEMPLATE.read_text(encoding="utf-8").replace("follow_removed_ondemand = true", "follow_removed_ondemand = false", 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text(text, encoding="utf-8")
            self.assertFalse(load_config(path).retention.follow_removed_ondemand)


class PlanTests(unittest.TestCase):
    def test_every_copy_of_a_snapshot_you_deleted_goes_whatever_its_tags(self) -> None:
        plan = retention.build_prune_plan(config(), state(), timeshift_names=TIMESHIFT)
        self.assertEqual(plan.delete, MY_DELETED, "proven pairs, the backup-only one included")
        self.assertEqual(plan.delete_tracked, {TRACKED}, "a tracked date state.json records goes too")
        self.assertEqual(plan.reasons[MINE_TAGGED], ["delete: on-demand snapshot removed from Timeshift (retention.follow_removed_ondemand)"])

    def test_listed_app_and_autosnap_dates_are_not_this_rule(self) -> None:
        self.assertEqual(retention.removed_ondemand(config(), state(), TIMESHIFT), MY_DELETED | {TRACKED})

    def test_option_off_or_timeshift_unread_or_empty_deletes_nothing(self) -> None:
        cases = {"off": (config(follow_removed_ondemand=False), TIMESHIFT), "unread": (config(), None), "empty": (config(), set())}
        for label, (cfg, names) in cases.items():
            with self.subTest(label):
                plan = retention.build_prune_plan(cfg, state(), timeshift_names=names)
                self.assertFalse(MY_DELETED & plan.delete)
                self.assertFalse(plan.delete_tracked)

    def test_protected_snapshots_are_kept(self) -> None:
        plan = retention.build_prune_plan(config(protected_snapshots=[BACKUP_ONLY]), state(), timeshift_names=TIMESHIFT)
        self.assertEqual(plan.delete, {MINE, MINE_TAGGED})

    def test_newest_synced_snapshot_is_kept(self) -> None:
        records = state()
        for name in (NEWEST, APT, APP, LISTED):
            records["snapshots"].pop(name)
        plan = retention.build_prune_plan(config(keep_latest=True), records, timeshift_names={"2025-05-01_10-00-00"})
        self.assertEqual(plan.delete, {MINE, MINE_TAGGED}, "the newest synced date (BACKUP_ONLY) stays")


class PruneTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()

    def _dry_prune(self, index):
        cfg = config()
        cfg.manual_snapshot.cleanup_enabled = False
        with contextlib.redirect_stdout(io.StringIO()), patch.object(retention.SourceRunner, "from_config"):
            return retention.prune(cfg, state(), dry_run=True, yes_delete=False, source_timeshift_index=index)

    def test_prune_uses_the_timeshift_list_it_was_given(self) -> None:
        result = self._dry_prune({name: object() for name in TIMESHIFT})
        self.assertEqual(result.plan.delete, MY_DELETED)
        self.assertEqual(result.plan.delete_tracked, {TRACKED})
        self.assertEqual(run_status.collected(), [])

    def test_not_applied_is_reported_never_silent(self) -> None:
        for index, why in ((None, "was not read"), ({}, "lists no snapshots")):
            with self.subTest(why=why):
                run_status.reset()
                result = self._dry_prune(index)
                self.assertFalse(MY_DELETED & result.plan.delete)
                items = run_status.collected()
                self.assertEqual(len(items), 1)
                self.assertIn("follow_removed_ondemand not applied to 5 on-demand date(s)", items[0])
                self.assertIn(why, items[0])


if __name__ == "__main__":
    unittest.main()
