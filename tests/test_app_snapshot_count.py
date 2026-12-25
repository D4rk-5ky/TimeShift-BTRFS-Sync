"""Regression tests for 0.2.24: the Timeshift side and the backup side are decided separately.

* In the Timeshift snapshot folder the app only ever deletes its own
  on-demand snapshots (tag O plus the marker), by count alone: the newest
  ``manual_snapshot.retention_count`` stay and every older one goes, whatever
  its H/D/W/M/B tags, once its backup is proven complete.
* The backup and send-cache copies follow the retention rules on their own.
  A date the backup keeps (for example by its M tag) keeps its backup and
  cache copies when its Timeshift original is deleted; a date the backup
  retires loses its backup and cache copies even when Timeshift keeps it.

No root, Btrfs, Timeshift or SSH is needed.
"""

from __future__ import annotations

import contextlib
import io
import unittest
from dataclasses import replace
from unittest.mock import patch

from timeshift_btrfs_sync import retention, run_status
from timeshift_btrfs_sync.models import SnapshotMeta

from test_manual_snapshot_retention import _config, _destination_index, _synced_state_entry

APP = "ts-btrfs-sync automatic on-demand snapshot"


def snap(name: str, tags: list[str], comment: str | None = APP) -> SnapshotMeta:
    return SnapshotMeta(name=name, path=f"/timeshift/snapshots/{name}", tags=tags, comment=comment, created=name)


def entry(name: str, tags: list[str], comment: str | None = APP) -> dict:
    record = _synced_state_entry(name)
    record["tags"], record["comment"] = list(tags), comment
    return record


def config(count: int = 2, **retention_changes):
    base = _config(retention_count=count)
    settings = {"hourly": 3, "monthly": 12, "keep_latest": False, **retention_changes}
    base = replace(base, retention=replace(base.retention, **settings))
    base.source.cleanup_superseded_cache = False
    return base


A1, A2, A3, A4 = "2025-01-01_01-00-00", "2025-01-02_01-00-00", "2025-01-03_01-00-00", "2025-01-04_01-00-00"
USER_O = "2025-01-01_12-00-00"


class CountOnlyCandidateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = {s.name: s for s in (
            snap(A1, ["O", "H"]), snap(A2, ["O", "M"]), snap(A3, ["O"]), snap(A4, ["O", "D", "W"]),
            snap(USER_O, ["O"], comment="before upgrade"),
        )}

    def test_oldest_app_snapshots_beyond_the_count_whatever_their_tags(self) -> None:
        self.assertEqual(retention._source_app_retention_delete_names(config(2), self.source), {A1, A2})

    def test_a_users_own_on_demand_snapshot_is_never_a_candidate(self) -> None:
        self.assertNotIn(USER_O, retention._source_app_retention_delete_names(config(0), self.source))

    def test_count_zero_retires_every_app_snapshot(self) -> None:
        self.assertEqual(retention._source_app_retention_delete_names(config(0), self.source), {A1, A2, A3, A4})

    def test_tracked_and_protected_dates_are_never_candidates(self) -> None:
        cfg = config(2, protected_snapshots=[A2])
        state = {"snapshots": {}, "tracked_dates": {A1: {"name": A1}}}
        self.assertEqual(retention._source_app_retention_delete_names(cfg, self.source, state=state), set())

    def test_cleanup_disabled_retires_nothing(self) -> None:
        cfg = config(0)
        cfg.manual_snapshot.cleanup_enabled = False
        self.assertEqual(retention._source_app_retention_delete_names(cfg, self.source), set())


class PruneSidesTests(unittest.TestCase):
    """End to end through ``prune`` with the deletions recorded."""

    def setUp(self) -> None:
        run_status.reset()

    def _prune(self, cfg, state, source, *, proven=None):
        calls: list[tuple[str, str, bool | None]] = []

        def timeshift_delete(_config, _state, _runner, index, name, *, require_synced_state=True):
            calls.append(("timeshift", name, require_synced_state))
            index.pop(name, None)
            return True

        def backup_delete(_config, name):
            calls.append(("backup", name, None))
            return True

        names = list(state["snapshots"]) if proven is None else proven
        with contextlib.redirect_stdout(io.StringIO()) as out, \
                patch.object(retention.inventory, "build_local_btrfs_index", return_value=_destination_index(names)), \
                patch.object(retention, "_delete_source_timeshift_snapshot_for_prune", side_effect=timeshift_delete), \
                patch.object(retention, "_delete_destination_snapshot_for_prune", side_effect=backup_delete), \
                patch.object(retention.SourceRunner, "from_config"), \
                patch.object(retention, "save_state"):
            retention.prune(cfg, state, dry_run=False, yes_delete=True, source_timeshift_index=dict(source))
        return calls, out.getvalue()

    def test_backup_keeps_a_monthly_date_while_its_timeshift_original_goes_by_count(self) -> None:
        # The reported case: an app snapshot beyond the count that the backup keeps by its M tag.
        source = {s.name: s for s in (snap(A2, ["O", "M"]), snap(A3, ["O"]), snap(A4, ["O"]))}
        state = {"version": 4, "snapshots": {n: entry(n, list(source[n].tags)) for n in source}}
        calls, out = self._prune(config(2), state, source)
        self.assertEqual(calls, [("timeshift", A2, True)], "Timeshift original only, after backup proof")
        self.assertIn(A2, state["snapshots"], "backup and cache copies stay while the M rule keeps them")
        self.assertIn("SOURCE TIMESHIFT APP-SNAPSHOT RETENTION DELETE", out)
        self.assertEqual(run_status.collected(), [])

    def test_a_date_outside_both_goes_everywhere_timeshift_first(self) -> None:
        source = {s.name: s for s in (snap(A1, ["O", "H"]), snap(A3, ["O"]), snap(A4, ["O"]))}
        state = {"version": 4, "snapshots": {n: entry(n, list(source[n].tags)) for n in source}}
        state["snapshots"].update({n: entry(n, ["H"], comment=None) for n in ("2025-01-03_02-00-00", "2025-01-03_03-00-00", "2025-01-03_04-00-00")})
        calls, _out = self._prune(config(2), state, source)
        self.assertEqual([c[:2] for c in calls if c[1] == A1], [("timeshift", A1), ("backup", A1)])
        self.assertNotIn(A1, state["snapshots"])
        self.assertEqual(run_status.collected(), [])

    def test_backup_retires_a_date_timeshift_keeps_by_count(self) -> None:
        # The backup knows a newer app snapshot that is gone from Timeshift, so its
        # newest two differ: A3 leaves the backup and cache, its original stays.
        newer = "2025-01-05_01-00-00"
        source = {s.name: s for s in (snap(A3, ["O"]), snap(A4, ["O"]))}
        state = {"version": 4, "snapshots": {n: entry(n, ["O"]) for n in (A3, A4, newer)}}
        calls, out = self._prune(config(2), state, source)
        self.assertEqual(calls, [("backup", A3, None)])
        self.assertIn("Timeshift: original kept", out)
        self.assertNotIn(A3, state["snapshots"])
        self.assertEqual(run_status.collected(), [])

    def test_an_unproven_backup_blocks_the_timeshift_deletion_and_is_reported(self) -> None:
        source = {s.name: s for s in (snap(A2, ["O", "M"]), snap(A3, ["O"]), snap(A4, ["O"]))}
        state = {"version": 4, "snapshots": {n: entry(n, list(source[n].tags)) for n in source}}
        calls, out = self._prune(config(2), state, source, proven=[A3, A4])
        self.assertEqual(calls, [])
        self.assertIn("the backup copy is not proven complete", out)
        self.assertTrue(any(A2 in item for item in run_status.collected()))


if __name__ == "__main__":
    unittest.main()
