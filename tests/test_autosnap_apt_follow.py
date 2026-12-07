"""0.2.25: follow timeshift-autosnap-apt's own removals in the backup and the send cache.

timeshift-autosnap-apt deletes its oldest snapshots from Timeshift by itself
(maxSnapshots). With ``retention.follow_autosnap_apt`` (default true) a date
whose comment carries ``retention.autosnap_apt_marker`` and that Timeshift no
longer lists is pruned from the backup and the send cache whatever its tags.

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
from timeshift_btrfs_sync.config import ConfigError, load_config

from test_manual_snapshot_retention import _config, _synced_state_entry

TEMPLATE = Path(__file__).resolve().parents[1] / "timeshift_btrfs_sync" / "data" / "config.example.toml"
APT = "{timeshift-autosnap-apt} {created before call to APT}"
A1, A2, A3, A4, A5 = (f"2025-03-0{i}_10-00-00" for i in range(1, 6))
NEWEST = "2025-03-09_10-00-00"


def entry(name: str, tags: list[str], comment: str | None) -> dict:
    record = _synced_state_entry(name)
    record["tags"], record["comment"] = list(tags), comment
    return record


def config(**retention_changes):
    base = _config(retention_count=10)
    settings = {"hourly": 36, "daily": 7, "weekly": 4, "monthly": 12, "cleanup_ondemand": False,
                "keep_commented": True, "keep_latest_common_parent": False,
                # Isolate the autosnap-apt rule from your-own on-demand removals (0.2.26).
                "follow_removed_ondemand": False, **retention_changes}
    return replace(base, retention=replace(base.retention, **settings))


def state() -> dict:
    """Five autosnap-apt dates (with tags that would keep them) and one newest plain date."""

    return {"version": 4, "snapshots": {
        A1: entry(A1, ["O", "M"], APT), A2: entry(A2, ["O", "H", "D"], APT), A3: entry(A3, ["O"], APT),
        A4: entry(A4, ["O"], APT), A5: entry(A5, ["O"], APT), NEWEST: entry(NEWEST, ["D"], None),
    }}


class SettingTests(unittest.TestCase):
    def test_defaults(self) -> None:
        retention_config = load_config(TEMPLATE).retention
        self.assertTrue(retention_config.follow_autosnap_apt)
        self.assertEqual(retention_config.autosnap_apt_marker, "{timeshift-autosnap-apt}")

    def _load(self, extra: str):
        text = TEMPLATE.read_text(encoding="utf-8").replace("follow_autosnap_apt = true", extra, 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text(text, encoding="utf-8")
            return load_config(path)

    def test_option_can_be_turned_off(self) -> None:
        self.assertFalse(self._load("follow_autosnap_apt = false").retention.follow_autosnap_apt)

    def test_empty_marker_is_refused(self) -> None:
        text = TEMPLATE.read_text(encoding="utf-8").replace(
            'autosnap_apt_marker = "{timeshift-autosnap-apt}"', 'autosnap_apt_marker = "  "', 1)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ConfigError):
            path = Path(tmp) / "config.toml"
            path.write_text(text, encoding="utf-8")
            load_config(path)


class PlanTests(unittest.TestCase):
    def test_dates_autosnap_apt_removed_go_whatever_their_tags(self) -> None:
        # Timeshift still lists the two newest autosnap-apt snapshots (maxSnapshots = 2).
        plan = retention.build_prune_plan(config(), state(), timeshift_names={A4, A5, NEWEST})
        self.assertEqual(plan.delete, {A1, A2, A3})
        self.assertEqual(plan.reasons[A1], ["delete: timeshift-autosnap-apt removed it from Timeshift (retention.follow_autosnap_apt)"])
        self.assertTrue({A4, A5, NEWEST} <= plan.keep, "dates Timeshift still lists follow the ordinary rules")

    def test_option_off_leaves_the_ordinary_rules(self) -> None:
        plan = retention.build_prune_plan(config(follow_autosnap_apt=False), state(), timeshift_names={A4, A5, NEWEST})
        self.assertEqual(plan.delete, set())

    def test_unread_or_empty_timeshift_list_proves_nothing(self) -> None:
        for names in (None, set()):
            with self.subTest(names=names):
                self.assertEqual(retention.build_prune_plan(config(), state(), timeshift_names=names).delete, set())

    def test_only_the_marker_with_braces_matches(self) -> None:
        records = state()
        records["snapshots"][A1]["comment"] = "installed snapd, grub-btrfs, timeshift-autosnap-apt"
        records["snapshots"][A2]["comment"] = None
        plan = retention.build_prune_plan(config(), records, timeshift_names={A4, A5, NEWEST})
        self.assertEqual(plan.delete, {A3})

    def test_custom_marker(self) -> None:
        records = state()
        for name in (A1, A2, A3):
            records["snapshots"][name]["comment"] = "[apt-snap] before upgrade"
        plan = retention.build_prune_plan(config(autosnap_apt_marker="[apt-snap]"), records, timeshift_names={NEWEST})
        self.assertEqual(plan.delete, {A1, A2, A3})

    def test_safety_keeps_still_win(self) -> None:
        records = state()
        records["snapshots"].pop(NEWEST)
        cfg = config(protected_snapshots=[A1], keep_latest=True, keep_latest_common_parent=True)
        plan = retention.build_prune_plan(cfg, records, timeshift_names={"2025-03-20_10-00-00"}, common_parent_name=A4)
        self.assertNotIn(A1, plan.delete, "protected")
        self.assertNotIn(A4, plan.delete, "latest common parent")
        self.assertNotIn(A5, plan.delete, "newest synced snapshot")
        self.assertEqual(plan.delete, {A2, A3})

    def test_a_tracked_autosnap_date_goes_from_both_places(self) -> None:
        records = state()
        records["tracked_dates"] = {"2025-02-01_10-00-00": {
            "name": "2025-02-01_10-00-00", "tags": ["O", "H"], "comment": APT, "created": "2025-02-01_10-00-00",
            "tags_source": "backup info.json", "in_backup": True, "in_cache": True, "reason": "backup copy only"}}
        plan = retention.build_prune_plan(config(), records, timeshift_names={A4, A5, NEWEST})
        self.assertEqual(plan.delete_tracked, {"2025-02-01_10-00-00"})


class PruneTests(unittest.TestCase):
    def setUp(self) -> None:
        run_status.reset()

    def _dry_prune(self, cfg, records, index):
        with contextlib.redirect_stdout(io.StringIO()) as out, patch.object(retention.SourceRunner, "from_config"):
            result = retention.prune(cfg, records, dry_run=True, yes_delete=False, source_timeshift_index=index)
        return result, out.getvalue()

    def test_prune_uses_the_timeshift_list_it_was_given(self) -> None:
        cfg = config()
        cfg.manual_snapshot.cleanup_enabled = False
        index = {name: object() for name in (A4, A5, NEWEST)}
        result, _out = self._dry_prune(cfg, state(), index)
        self.assertEqual(result.plan.delete, {A1, A2, A3})
        self.assertIn("timeshift-autosnap-apt removed it from Timeshift", " ".join(result.plan.reasons[A1]))
        self.assertEqual(run_status.collected(), [])

    def test_not_applied_is_reported_never_silent(self) -> None:
        cfg = config()
        cfg.manual_snapshot.cleanup_enabled = False
        for index, why in ((None, "was not read"), ({}, "lists no snapshots")):
            with self.subTest(why=why):
                run_status.reset()
                result, _out = self._dry_prune(cfg, state(), index)
                self.assertEqual(result.plan.delete, set())
                items = run_status.collected()
                self.assertEqual(len(items), 1)
                self.assertIn("follow_autosnap_apt not applied to 5 autosnap-apt date(s)", items[0])
                self.assertIn(why, items[0])


if __name__ == "__main__":
    unittest.main()
