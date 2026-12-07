"""Regression tests for 0.2.20: every cache/backup date is in state.json, and retention follows Timeshift.

* A date in the send cache or the backup repository that is not a proven pair
  is recorded in state.json "tracked_dates" (tags from Timeshift, else the
  backup's info.json) and kept or pruned by the retention rules; it leaves
  state.json only when it is gone from both places.
* Hourly/daily/weekly/monthly retention uses Timeshift's own rule (more than N
  AND older than N units) and never drops a tag from a commented snapshot;
  boot stays count-only, app-created on-demand snapshots follow their own count.

No root, Btrfs, Timeshift or SSH is needed.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from timeshift_btrfs_sync import retention, run_status, state as state_mod, sync
from timeshift_btrfs_sync.inventory import BtrfsIndex
from timeshift_btrfs_sync.models import SnapshotMeta, SubvolumeMeta
from timeshift_btrfs_sync.restore import BackupDirectoryRecord
from timeshift_btrfs_sync.state import empty_state, load_state, mark_subvolume_synced, validate_state_document

from test_manual_snapshot_retention import _config

NOW = datetime(2026, 12, 7, 12, 0, 0)


def name_at(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d_%H-%M-%S")


def hours_ago(hours: int) -> str:
    return name_at(NOW.replace() - __import__("datetime").timedelta(hours=hours))


def tracked(name, *, tags=(), comment=None, source="backup info.json", backup=True, cache=False, reason="test"):
    return {"name": name, "tags": list(tags), "comment": comment, "created": name, "tags_source": source,
            "in_backup": backup, "in_cache": cache, "reason": reason}


def proven(name, *, tags=(), comment=None):
    return {"tags": list(tags), "comment": comment, "subvolumes": {}}


class TimeshiftRuleTests(unittest.TestCase):
    """Timeshift's SnapshotRepo.auto_remove, identical in 24.01.1 .. 26.11.2."""

    def test_tag_is_dropped_only_when_over_count_and_older_than_count_units(self) -> None:
        names = [hours_ago(h) for h in range(6)]  # now .. 5 hours ago
        kept = retention.timeshift_level_survivors(names, 3, "hours", now=NOW, commented=set())
        # 4 and 5 hours ago are older than 3 hours and over the count; 3 hours ago is not older.
        self.assertEqual(kept, {hours_ago(h) for h in range(4)})

    def test_commented_snapshot_keeps_its_tag_and_still_counts(self) -> None:
        names = [hours_ago(h) for h in (0, 10, 11, 12)]
        kept = retention.timeshift_level_survivors(names, 2, "hours", now=NOW, commented={hours_ago(12)})
        # 12h (commented) stays and counts; 11h then 10h go until only 2 remain.
        self.assertEqual(kept, {hours_ago(0), hours_ago(12)})

    def test_month_arithmetic_clamps_the_day_like_glib(self) -> None:
        self.assertEqual(retention._minus_units(datetime(2026, 3, 31, 5), 1, "months"), datetime(2026, 2, 28, 5))
        self.assertEqual(retention._minus_units(datetime(2026, 1, 15), 13, "months"), datetime(2024, 12, 15))

    def test_age_is_measured_from_the_newest_snapshot_when_the_clock_is_behind(self) -> None:
        future = "2030-01-01_00-00-00"
        self.assertEqual(retention._retention_now([future], NOW), datetime(2030, 1, 1))
        self.assertEqual(retention._retention_now(["2020-01-01_00-00-00"], NOW), NOW)


class PlanTests(unittest.TestCase):
    def _config(self, **retention_values):
        config = _config(cleanup_enabled=False)
        for key, value in retention_values.items():
            setattr(config.retention, key, value)
        return config

    def test_daily_rule_with_age_and_comment_protection(self) -> None:
        config = self._config(daily=2)
        days = [name_at(NOW.replace(day=NOW.day - d)) for d in range(5)]
        state = {"version": 4, "snapshots": {n: proven(n, tags=["D"]) for n in days}}
        state["snapshots"][days[4]]["comment"] = "before upgrade"
        plan = retention.build_prune_plan(config, state, now=NOW)
        self.assertEqual(plan.delete, {days[3]})  # days[2] is exactly 2 days old: not older
        self.assertIn(days[4], plan.keep)
        self.assertTrue(any("comment" in reason for reason in plan.reasons[days[4]]))

    def test_count_only_when_the_age_rule_is_off(self) -> None:
        config = self._config(daily=2, timeshift_age_rule=False, keep_commented=False)
        days = [name_at(NOW.replace(day=NOW.day - d)) for d in range(5)]
        state = {"version": 4, "snapshots": {n: proven(n, tags=["D"]) for n in days}}
        plan = retention.build_prune_plan(config, state, now=NOW)
        self.assertEqual(plan.delete, set(days[2:]) - {days[0]})

    def test_app_created_snapshot_is_not_comment_protected(self) -> None:
        config = self._config(daily=0)
        config.manual_snapshot.cleanup_enabled = True
        config.manual_snapshot.retention_count = 0
        old = name_at(NOW.replace(year=2025))
        state = {"version": 4, "snapshots": {
            old: proven(old, tags=["O", "D"], comment="nightly ts-btrfs-sync"),
            name_at(NOW): proven(name_at(NOW), tags=["H"]),
        }}
        plan = retention.build_prune_plan(config, state, now=NOW)
        self.assertIn(old, plan.delete)

    def test_tracked_dates_follow_the_same_rules(self) -> None:
        config = self._config(daily=1, monthly=1)
        newest = name_at(NOW)
        within = name_at(NOW.replace(month=11, day=20))       # monthly, 17 days old: kept
        outside = name_at(NOW.replace(year=2026, month=6))    # daily, months old: pruned
        cache_only = name_at(NOW.replace(month=5))            # no tags at all: pruned
        unreadable = name_at(NOW.replace(month=4))            # backup info.json unreadable: kept
        # Timeshift's rule only drops a tag while more than N carry it: the newest is daily too.
        state = {"version": 4, "snapshots": {newest: proven(newest, tags=["D"])}, "tracked_dates": {
            within: tracked(within, tags=["M"]),
            outside: tracked(outside, tags=["D"], source="timeshift"),
            cache_only: tracked(cache_only, source="unknown", backup=False, cache=True),
            unreadable: tracked(unreadable, source="unknown"),
        }}
        plan = retention.build_prune_plan(config, state, now=NOW)
        self.assertEqual(plan.delete_tracked, {outside, cache_only})
        self.assertEqual(plan.delete, set())
        self.assertIn(within, plan.keep)
        self.assertIn(unreadable, plan.keep)

    def test_tracked_newest_date_is_never_the_kept_latest_or_common_parent(self) -> None:
        config = self._config(daily=0, hourly=0)
        older = name_at(NOW.replace(day=1))
        newer = name_at(NOW)
        state = {"version": 4, "snapshots": {older: proven(older)}, "tracked_dates": {newer: tracked(newer)}}
        plan = retention.build_prune_plan(config, state, now=NOW)
        self.assertIn(older, plan.keep)
        self.assertEqual(plan.delete_tracked, {newer})


class TrackingTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = _config(cleanup_enabled=False)
        self.config.destination.target_root = Path(self.tmp.name) / "backup"
        self.config.source.cache_root = "/timeshift/cache"

    def _indexes(self, backup_dates, cache_dates):
        target = BtrfsIndex(str(self.config.destination.target_root / "snapshots"), "local")
        for name in backup_dates:
            target.add(SubvolumeMeta(name, f"{target.root}/{name}", uuid=f"{name}-b"))
        cache = BtrfsIndex(self.config.source.cache_root, "local")
        for name in cache_dates:
            cache.add(SubvolumeMeta(name, f"{cache.root}/{name}", uuid=f"{name}-c"))
        return target, cache

    def _track(self, state, source_by_name, target, cache, records=None, skip=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return sync._track_repository_dates(
                self.config, state, source_by_name, source_cache_index=cache, destination_index=target,
                destination_records=records or {}, skip_reasons=skip or {},
            )

    def test_every_unproven_cache_or_backup_date_is_recorded_with_its_tags(self) -> None:
        pair, listed, backup_only, cache_only = (name_at(NOW.replace(day=d)) for d in (1, 2, 3, 4))
        target, cache = self._indexes([pair, listed, backup_only], [pair, listed, cache_only])
        state = {"version": 4, "snapshots": {pair: proven(pair, tags=["D"])}}
        info = BackupDirectoryRecord(backup_only, "directory", {}, json.dumps({"tags": "weekly", "comments": "x"}))
        changed = self._track(state, {listed: SnapshotMeta(listed, "/s", tags=["D"], comment="c")}, target, cache,
                              records={backup_only: info}, skip={listed: [f"{listed}/@: cache lineage differs"]})
        self.assertTrue(changed)
        tracked_dates = state["tracked_dates"]
        self.assertEqual(sorted(tracked_dates), [listed, backup_only, cache_only])
        self.assertEqual((tracked_dates[listed]["tags"], tracked_dates[listed]["tags_source"]), (["D"], "timeshift"))
        self.assertIn("lineage differs", tracked_dates[listed]["reason"])
        self.assertEqual((tracked_dates[backup_only]["tags"], tracked_dates[backup_only]["tags_source"]), (["W"], "backup info.json"))
        self.assertEqual((tracked_dates[cache_only]["tags_source"], tracked_dates[cache_only]["in_backup"]), ("unknown", False))
        state_mod._validate_tracked_dates(state["tracked_dates"], state["snapshots"])
        self.assertEqual(len(run_status.collected()), 3, "each newly tracked date is reported once")

        run_status.reset()
        self.assertFalse(self._track(state, {listed: SnapshotMeta(listed, "/s", tags=["D"], comment="c")}, target, cache,
                                     records={backup_only: info}, skip={listed: [f"{listed}/@: cache lineage differs"]}))
        self.assertEqual(run_status.collected(), [], "already tracked: no new warning")

    def test_a_date_gone_from_both_places_or_now_proven_leaves_the_tracked_map(self) -> None:
        a, b = name_at(NOW.replace(day=1)), name_at(NOW.replace(day=2))
        state = {"version": 4, "snapshots": {b: proven(b)}, "tracked_dates": {a: tracked(a), b: tracked(b)}}
        target, cache = self._indexes([b], [])
        self._track(state, {}, target, cache)
        self.assertNotIn("tracked_dates", state)

    def test_marking_a_payload_synced_turns_a_tracked_date_into_a_proven_record(self) -> None:
        name = name_at(NOW)
        state = {"version": 4, "snapshots": {}, "tracked_dates": {name: tracked(name)}}
        snapshot = SnapshotMeta(name, f"/timeshift/snapshots/{name}", tags=["D"])
        subvolume = SubvolumeMeta("@", f"/timeshift/snapshots/{name}/@", uuid="11111111-1111-4111-8111-111111111111")
        mark_subvolume_synced(
            state, snapshot=snapshot, subvolume=subvolume,
            destination_path=self.config.destination.target_root / "snapshots" / name / "@",
            destination_root=self.config.destination.target_root, snapshot_root="/timeshift/snapshots",
            cache_root=None, parent_snapshot=None, parent_source_path=None, send_path=subvolume.path,
            received_meta=SubvolumeMeta("@", "/b", uuid="22222222-1111-4111-8111-111111111111",
                                        received_uuid=subvolume.uuid, readonly=True),
            original_meta=subvolume, send_meta=subvolume,
        )
        self.assertNotIn(name, state.get("tracked_dates", {}))
        self.assertIn(name, state["snapshots"])


class StateSchemaTests(unittest.TestCase):
    def test_version_3_is_read_and_upgraded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text(json.dumps({"version": 3, "snapshots": {}}), encoding="utf-8")
            self.assertEqual(load_state(path)["version"], 4)
            self.assertEqual(empty_state()["version"], 4)

    def test_invalid_tracked_entries_are_rejected(self) -> None:
        name = name_at(NOW)
        cases = {
            "both maps": {"snapshots": {name: proven(name)}, "tracked_dates": {name: tracked(name)}},
            "nowhere": {"snapshots": {}, "tracked_dates": {name: tracked(name, backup=False, cache=False)}},
            "bad source": {"snapshots": {}, "tracked_dates": {name: tracked(name, source="guess")}},
            "bad name": {"snapshots": {}, "tracked_dates": {"today": tracked("today")}},
            "unknown field": {"snapshots": {}, "tracked_dates": {name: {**tracked(name), "extra": 1}}},
        }
        for label, body in cases.items():
            with self.subTest(case=label), self.assertRaises(ValueError):
                validate_state_document({"version": 4, **body})


class TrackedDeletionTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()

    def _prune(self, state, *, backup_ok=True, cache_ok=True):
        config = _config(cleanup_enabled=False)
        name = next(iter(state["tracked_dates"]))
        plan = retention.PrunePlan(delete_tracked={name})
        cache_result = type("R", (), {"success": cache_ok, "errors": [] if cache_ok else ["busy"], "remaining": []})()
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                patch.object(retention, "build_prune_plan", return_value=plan), \
                patch.object(retention, "_delete_destination_snapshot_for_prune", return_value=backup_ok) as backup, \
                patch.object(retention, "delete_subvolume_tree", return_value=cache_result) as cache, \
                patch.object(retention.SourceRunner, "from_config"), \
                patch.object(retention, "save_state"):
            retention.prune(config, state, dry_run=False, yes_delete=True)
        return name, backup, cache, out.getvalue()

    def test_tracked_date_is_deleted_from_both_places_then_from_state(self) -> None:
        name = name_at(NOW.replace(year=2025))
        state = {"version": 4, "snapshots": {}, "tracked_dates": {name: tracked(name, backup=True, cache=True)}}
        name, backup, cache, out = self._prune(state)
        backup.assert_called_once()
        self.assertEqual(cache.call_args.args[1], f"/timeshift/cache/{name}")
        self.assertEqual(cache.call_args.kwargs["protected_roots"], ["/timeshift/snapshots"])
        self.assertNotIn("tracked_dates", state, "gone from both places, so gone from state.json")
        self.assertIn("RETENTION DELETE (tracked date)", out)
        self.assertEqual(run_status.collected(), [])

    def test_failed_cache_deletion_keeps_the_date_and_is_held_back(self) -> None:
        name = name_at(NOW.replace(year=2025))
        state = {"version": 4, "snapshots": {}, "tracked_dates": {name: tracked(name, backup=True, cache=True)}}
        name, _backup, _cache, _out = self._prune(state, cache_ok=False)
        self.assertEqual((state["tracked_dates"][name]["in_backup"], state["tracked_dates"][name]["in_cache"]), (False, True))
        self.assertIn(name, run_status.collected()[0])


if __name__ == "__main__":
    unittest.main()
