"""Paired destination and app-created source Timeshift retention/pruning logic."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable
from .monitor import cleanup_progress, report_phase
from . import inventory, run_status, timeshift
from .btrfs_ops import BtrfsOps
from .cache_ops import cache_parent_path
from .paths import is_under, is_same_or_under
from .endpoint import CommandEndpoint
from .tree_ops import delete_subvolume_tree
from .planning import ActionKind, plan_prune_snapshot
from .executor import WorkflowExecutor
from .config import AppConfig
from .models import SnapshotMeta, tags_text
from .state import (
    STATE_VERSION,
    remove_snapshot_from_state,
    resolve_destination_path,
    resolve_state_send_path,
    save_state,
    snapshot_is_synced,
    state_send_path_is_app_cache,
    state_send_path_is_protected_timeshift_original,
)
from .log import emit_success_summary, get_logger
from .source import SourceRunner


@dataclass(slots=True)
class PrunePlan:
    """Dry-run friendly prune plan."""

    keep: set[str] = field(default_factory=set)
    delete: set[str] = field(default_factory=set)
    reasons: dict[str, list[str]] = field(default_factory=dict)
    # Tracked dates (state.json "tracked_dates": in the cache and/or backup but
    # not a proven pair) outside the rules; deleted from both places.
    delete_tracked: set[str] = field(default_factory=set)

    def add_keep(self, snapshot: str, reason: str) -> None:
        """Mark a snapshot as kept and remember the human reason."""

        self.keep.add(snapshot)
        self.delete.discard(snapshot)
        self.reasons.setdefault(snapshot, []).append(f"keep: {reason}")

    def add_delete(self, snapshot: str, reason: str) -> None:
        """Mark a snapshot as deletable only when it is not already protected."""

        if snapshot not in self.keep:
            self.delete.add(snapshot)
        self.reasons.setdefault(snapshot, []).append(f"delete: {reason}")


@dataclass(slots=True)
class PruneResult:
    """Retention outcome used by the final sync cleanup summary."""

    plan: PrunePlan
    dry_run: bool
    destination_state_deleted: int = 0
    legacy_source_deleted: int = 0
    source_delete_candidates: int = 0
    source_delete_authorized: int = 0
    remaining_state: int = 0
    destination_cleanup_attempted: int = 0
    destination_cleanup_completed: int = 0
    cache_cleanup_enabled: bool = False
    cache_delete_candidates: int = 0
    cache_cleanup_attempted: int = 0
    cache_cleanup_completed: int = 0
    source_timeshift_cleanup_completed: int = 0
    redundant_cache_candidates: int = 0
    redundant_cache_completed: int = 0
    redundant_cache_blocked: int = 0
    redundant_cache_blocked_items: list[str] = field(default_factory=list)
    redundant_cache_cleanup_enabled: bool = False
    redundant_cache_skip_reason: str = ""
    redundant_destination_candidates: int = 0
    redundant_destination_completed: int = 0
    redundant_destination_blocked: int = 0
    redundant_destination_blocked_items: list[str] = field(default_factory=list)
    redundant_destination_cleanup_enabled: bool = False
    redundant_destination_skip_reason: str = ""

    @property
    def cleaned_snapshots(self) -> int:
        """Return snapshot-level cleanup successes, not subvolume delete count."""

        return self.destination_state_deleted + self.legacy_source_deleted

    @property
    def retry_destination_state_items(self) -> int:
        """Return paired/state candidates that could not complete cleanup."""

        return max(0, len(self.plan.delete) - self.destination_state_deleted)

    @property
    def blocked_source_candidates(self) -> int:
        """Return current source app-snapshot candidates not authorized now."""

        return max(0, self.source_delete_candidates - self.source_delete_authorized)


def format_prune_cleanup_summaries(
    result: PruneResult | None,
    *,
    requested: bool = True,
    dry_run: bool = False,
) -> str:
    """Report retention outcomes separately for destination and app-owned cache.

    Counts refer to snapshot dates, not individual @/@home subvolumes. Confirmed
    absence includes paths already gone. Unknown outcomes never imply success.
    """

    def block(title: str, *, cache: bool) -> str:
        """Render one cleanup side without inferring success from paired state."""

        lines = [title, "=" * len(title), "  scope:              retention cleanup"]
        if cache:
            lines.append("  contents:           app-owned send-cache only; Timeshift originals protected")
        if not requested:
            lines += [
                "  candidates:         0",
                "  attempted:          0",
                "  confirmed gone:     0",
                "  status:             not requested",
            ]
        elif result is None:
            lines += [
                f"  mode:               {'dry-run' if dry_run else 'real run'}",
                "  candidates:         unknown",
                "  attempted:          unknown",
                "  confirmed gone:     unknown",
                "  pending/skipped:    unknown",
                "  status:             failed/not completed; counts unavailable",
            ]
        else:
            enabled = not cache or result.cache_cleanup_enabled
            candidates = result.cache_delete_candidates if cache else len(result.plan.delete) + result.redundant_destination_candidates
            attempted = result.cache_cleanup_attempted if cache else result.destination_cleanup_attempted
            completed = result.cache_cleanup_completed if cache else result.destination_cleanup_completed
            # Preview or disabled cleanup cannot claim real deletion, even if a
            # caller supplied contradictory counters.
            if result.dry_run or not enabled:
                attempted = completed = 0
            if not enabled:
                candidates = 0
            lines += [
                f"  mode:               {'dry-run' if result.dry_run else 'real run'}",
                f"  candidates:         {candidates}",
                f"  attempted:          {attempted}",
                f"  confirmed gone:     {completed}",
                f"  pending/skipped:    {max(0, candidates - completed)}",
            ]
            if not enabled:
                status = "disabled; source send-cache left unchanged"
            elif result.dry_run:
                status = "dry-run only; no deletion performed"
            elif candidates > completed:
                status = "incomplete/retained for retry"
            else:
                status = "completed"
            lines.append(f"  status:             {status}")
            if cache:
                lines.append(f"  redundant cleanup:        {'enabled' if result.redundant_cache_cleanup_enabled else 'disabled'}")
                lines.append(f"  redundant candidates:     {result.redundant_cache_candidates}")
                lines.append(f"  redundant confirmed gone: {result.redundant_cache_completed}")
                lines.append(f"  redundant blocked:        {result.redundant_cache_blocked}")
            else:
                lines.append(f"  redundant cleanup:        {'enabled' if result.redundant_destination_cleanup_enabled else 'disabled'}")
                lines.append(f"  redundant candidates:     {result.redundant_destination_candidates}")
                lines.append(f"  redundant confirmed gone: {result.redundant_destination_completed}")
                lines.append(f"  redundant blocked:        {result.redundant_destination_blocked}")
        if not cache and result is not None and result.redundant_destination_skip_reason:
            lines.append("  redundant skipped:        " + result.redundant_destination_skip_reason)
        if cache and result is not None and result.redundant_cache_skip_reason:
            lines.append("  redundant skipped:        " + result.redundant_cache_skip_reason)
        return "\n".join(lines)

    return block("DESTINATION CLEANUP SUMMARY", cache=False) + "\n\n" + block(
        "SOURCE SEND-CACHE CLEANUP SUMMARY", cache=True
    )


def _is_app_created_ondemand(snapshot_state: dict, marker: str) -> bool:
    """Return true when a state entry is a tag O snapshot with the app marker."""

    if "O" not in snapshot_state.get("tags", []):
        return False
    marker = marker.lower().strip()
    if not marker:
        return False
    return marker in str(snapshot_state.get("comment") or "").lower()


def _is_current_source_app_created_ondemand(snapshot: SnapshotMeta, marker: str) -> bool:
    """Re-prove app ownership from the current Timeshift listing before deletion."""

    marker = marker.lower().strip()
    if not marker or "O" not in snapshot.tags:
        return False
    return marker in str(snapshot.comment or "").lower()



def _delete_reason_for_snapshot(
    config: AppConfig,
    snapshots: dict,
    name: str,
    *,
    app_created_ondemand: set[str],
    normal_ondemand: set[str],
) -> str:
    """Explain why a snapshot is outside the active retention rules."""

    snapshot_state = snapshots.get(name, {})
    tags = snapshot_state.get("tags", []) or []
    tag_text = tags_text(snapshot_state.get('tags', []))
    if snapshot_state.get("tags_source") == "unknown":
        return ("no tags: not listed by Timeshift and only a send-cache copy (no info.json), so no tag rule keeps it; "
                f"held {_tracked_places(snapshot_state)}")

    if name in app_created_ondemand:
        return (
            "app-created on-demand snapshot outside "
            f"manual_snapshot.retention_count={config.manual_snapshot.retention_count}; tags={tag_text}"
        )

    if name in normal_ondemand:
        return f"normal on-demand snapshot outside retention.ondemand={config.retention.ondemand}; tags={tag_text}"

    matched_rules: list[str] = []
    for tag, count in config.retention.counts_by_tag().items():
        if tag == "O" or count <= 0:
            continue
        if tag in tags:
            if tag in _LEVEL_UNITS and config.retention.timeshift_age_rule:
                matched_rules.append(f"tag {tag} keeps newest {count} and any younger than {count} {_LEVEL_UNITS[tag]}")
            else:
                matched_rules.append(f"tag {tag} keeps newest {count}")

    if matched_rules:
        return f"outside active Timeshift tag retention ({'; '.join(matched_rules)}); tags={tag_text}"

    return f"not protected by any active retention rule; tags={tag_text}"


def _delete_reasons(plan: PrunePlan, name: str) -> list[str]:
    """Return delete reasons without the internal prefix."""

    reasons: list[str] = []
    for reason in plan.reasons.get(name, []):
        if reason.startswith("delete: "):
            reasons.append(reason.removeprefix("delete: "))
    return reasons or ["outside retention"]

def _source_cache_delete_paths(
    config: AppConfig,
    snapshot_name: str,
    snapshot_state: dict,
) -> list[tuple[str, str]]:
    """Return app-owned source send-cache paths for a prune decision.

    Original Timeshift snapshot paths are deliberately excluded from this raw
    Btrfs cache cleanup even when they were used as direct read-only send
    sources.  App-created source Timeshift snapshots, when eligible for paired
    retention, are deleted separately through Timeshift itself.
    Ownership is taken from the required ``send_path_kind`` state field.
    """

    if not config.source.cleanup_superseded_cache or not config.source.cache_root:
        return []
    paths: dict[str, str] = {}
    for subvol_name, subvol in snapshot_state.get("subvolumes", {}).items():
        if not isinstance(subvol, dict):
            continue
        if not subvol.get("send_path"):
            continue
        if not state_send_path_is_app_cache(subvol):
            continue
        try:
            send_path = resolve_state_send_path(
                subvol,
                snapshot_root=config.source.snapshot_root,
                cache_root=config.source.cache_root,
                snapshot_name=snapshot_name,
                subvolume_name=str(subvol_name),
            )
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid source-cache send_path in state for {snapshot_name}/{subvol_name}: {exc}"
            ) from exc
        if is_same_or_under(send_path, config.source.snapshot_root):
            # Final safety guard: Timeshift owns source.snapshot_root and every
            # snapshot subvolume below it. Never return those paths as delete
            # candidates, even if stale state incorrectly marks them as cache.
            continue
        if is_under(send_path, config.source.cache_root):
            paths[subvol_name] = send_path
    return sorted(paths.items())


def _protected_timeshift_send_paths(
    config: AppConfig,
    snapshot_name: str,
    snapshot_state: dict,
) -> list[tuple[str, str]]:
    """Return direct Timeshift send paths that prune must never delete."""

    paths: dict[str, str] = {}
    for subvol_name, subvol in snapshot_state.get("subvolumes", {}).items():
        if not isinstance(subvol, dict):
            continue
        if not subvol.get("send_path"):
            continue
        if not state_send_path_is_protected_timeshift_original(subvol):
            continue
        try:
            paths[subvol_name] = resolve_state_send_path(
                subvol,
                snapshot_root=config.source.snapshot_root,
                cache_root=config.source.cache_root,
                snapshot_name=snapshot_name,
                subvolume_name=str(subvol_name),
            )
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid protected Timeshift send_path in state for {snapshot_name}/{subvol_name}: {exc}"
            ) from exc
    return sorted(paths.items())


def _destination_delete_paths(config: AppConfig, snapshot_state: dict) -> list[tuple[str, Path]]:
    """Return tracked destination subvolume paths for a prune decision."""

    paths: dict[str, Path] = {}
    for subvol_name, subvol in snapshot_state.get("subvolumes", {}).items():
        destination_path = subvol.get("destination_path")
        if destination_path:
            paths[subvol_name] = resolve_destination_path(config.destination.target_root, destination_path)
    return sorted(paths.items())


def source_snapshot_state(snapshots: Iterable[SnapshotMeta]) -> dict:
    """Return temporary state-like data from source Timeshift snapshots.

    Initial/full sync uses this to apply the same retention rules before
    transferring anything. Only snapshot-level Timeshift metadata is needed for
    that decision; transfer identity fields are intentionally absent because no
    destination state exists yet.
    """

    return {
        "version": STATE_VERSION,
        "snapshots": {
            snap.name: {
                "name": snap.name,
                "tags": list(snap.tags),
                "comment": snap.comment,
                "created": snap.created,
                "path": (Path("snapshots") / snap.name).as_posix(),
                "subvolumes": {},
            }
            for snap in snapshots
        },
    }


def initial_sync_keep_names(config: AppConfig, snapshots: Iterable[SnapshotMeta]) -> set[str]:
    """Return retention-selected source names for a fresh or incremental backup.

    This uses the same retention planner as prune so normal sync does not
    waste time sending snapshots that the post-sync retention step would delete
    immediately.
    """

    return build_prune_plan(config, source_snapshot_state(snapshots)).keep


def _cleanup_source_cache_for_pruned_snapshot(
    config: AppConfig,
    source: SourceRunner,
    snapshot_name: str,
    snapshot_state: dict,
    source_cache_index: inventory.BtrfsIndex | None = None,
) -> bool:
    """Delete one pruned snapshot's app-owned cache through the shared tree engine."""

    protected_paths = _protected_timeshift_send_paths(config, snapshot_name, snapshot_state)
    if protected_paths:
        print("  source Timeshift originals: protected from raw Btrfs cache deletion")
        for subvolume_name, path in protected_paths:
            print(f"  protected {subvolume_name}: {path}")
        print("  note: eligible app-created O snapshots are retired separately through Timeshift")

    cache_paths = _source_cache_delete_paths(config, snapshot_name, snapshot_state)
    if not cache_paths:
        print("  source send-cache: no tracked app-created cache paths; confirmed gone")
        return True
    if not config.source.cache_root:
        print("  warning: tracked cache paths exist but source.cache_root is unavailable")
        return False

    parent = cache_parent_path(config.source.cache_root, snapshot_name)
    ops = BtrfsOps(
        CommandEndpoint.for_source(source),
        config.source.sudo,
        config.source.btrfs_command,
    )
    result = delete_subvolume_tree(
        ops,
        parent,
        protected_roots=[config.source.snapshot_root],
        refuse_unknown_entries=True,
    )
    if result.success:
        if source_cache_index is not None:
            source_cache_index.remove_tree(parent)
        print(f"  source send-cache: confirmed gone {parent}")
        return True
    print("  warning: source send-cache cleanup incomplete; keeping state entry for retry")
    for error in result.errors:
        print(f"    {error}")
    for path in result.remaining:
        print(f"    remaining: {path}")
    return False


def _load_source_timeshift_index(config: AppConfig, source: SourceRunner) -> dict[str, SnapshotMeta]:
    """Read one current Timeshift list for destructive source-retention checks."""

    snapshots = timeshift.list_source_snapshots(
        source,
        snapshot_root=config.source.snapshot_root,
        subvolumes=config.source.subvolumes,
        sudo=config.source.sudo,
        timeshift_command=config.source.timeshift_command,
        btrfs_command=config.source.btrfs_command,
        include_btrfs_info=False,
    )
    return {snapshot.name: snapshot for snapshot in snapshots}


def _delete_source_timeshift_snapshot_for_prune(
    config: AppConfig,
    state: dict,
    source: SourceRunner,
    source_timeshift_index: dict[str, SnapshotMeta],
    snapshot_name: str,
    *,
    require_synced_state: bool = True,
) -> bool:
    """Delete one old app-created source O snapshot through Timeshift only.

    Tracked paired deletes require state to prove every configured subvolume
    completed sync. A current Timeshift listing must independently prove tag O
    plus the configured marker. Legacy source-only cleanup may bypass only the
    per-snapshot state check after the newest retained app-snapshot backup window
    has been independently proven complete on the live destination.
    """

    if require_synced_state and not snapshot_is_synced(
        state, snapshot_name, list(config.source.subvolumes)
    ):
        print("  warning: source Timeshift delete refused; state does not prove a complete transfer")
        return False

    current = source_timeshift_index.get(snapshot_name)
    if current is None:
        print("  source Timeshift: snapshot is no longer listed by Timeshift; no source delete needed")
        return True

    if not _is_current_source_app_created_ondemand(current, config.manual_snapshot.marker):
        print("  warning: source Timeshift delete refused; current Timeshift metadata no longer proves tag O + app marker")
        print(f"  current tags: {tags_text(current.tags)}")
        print(f"  required marker: {config.manual_snapshot.marker!r}")
        return False

    try:
        outcome = timeshift.delete_source_manual_snapshot(
            source,
            snapshot_root=config.source.snapshot_root,
            sudo=config.source.sudo,
            timeshift_command=config.source.timeshift_command,
            snapshot_name=snapshot_name,
            btrfs_command=config.source.btrfs_command,
            subvolume_count=len(config.source.subvolumes),
        )
    except RuntimeError as exc:
        print(f"  warning: Timeshift source deletion failed; keeping state for retry: {exc}")
        return False

    source_timeshift_index.pop(snapshot_name, None)
    print(f"  source Timeshift: confirmed gone via timeshift --delete --snapshot {snapshot_name}")
    _report_timeshift_qgroup_workaround(snapshot_name, outcome)
    return True


def _report_timeshift_qgroup_workaround(snapshot_name: str, outcome) -> None:
    """Classify a delete that needed the Timeshift qgroup workaround.

    Quotas off: the qgroup step had nothing to do, so the delete is clean and
    only noted. Quotas on (or unreadable): the snapshot is deleted, but the
    qgroup may stay as a stale accounting entry, so one warning is held back.
    """

    failed = list(getattr(outcome, "failed_qgroups", []) or [])
    if not failed:
        return
    qgroups = ", ".join(failed)
    attempts = getattr(outcome, "attempts", len(failed) + 1)
    quotas = getattr(outcome, "quotas", "unknown") or "unknown"
    if quotas == "off":
        print(f"  source Timeshift: Timeshift qgroup bug worked around ({attempts} attempts; "
              f"quotas are off, so qgroup {qgroups} needed no cleanup)")
        return
    state = "enabled" if quotas == "on" else "in an unknown state (btrfs qgroup show could not be read)"
    print(f"  source Timeshift: Timeshift qgroup bug worked around ({attempts} attempts); quotas are {state}")
    run_status.held_back(
        f"Timeshift could not destroy qgroup {qgroups} while deleting {snapshot_name}; the snapshot was deleted. "
        f"Quotas are {state} on the source: if the qgroup stays, run `sudo btrfs qgroup clear-stale /` there "
        "(Linux 6.10 and newer remove it automatically)",
        key=f"timeshift-qgroup:{snapshot_name}",
    )


def _destination_snapshot_is_proven_complete(
    config: AppConfig,
    state: dict,
    destination_index: inventory.BtrfsIndex,
    snapshot_name: str,
) -> bool:
    """Prove that state and the live destination contain every configured payload."""

    if not snapshot_is_synced(state, snapshot_name, list(config.source.subvolumes)):
        return False
    snapshot_state = state.get("snapshots", {}).get(snapshot_name, {})
    paths = dict(_destination_delete_paths(config, snapshot_state))
    if set(paths) != set(config.source.subvolumes):
        return False
    return all(destination_index.contains(paths[name]) for name in config.source.subvolumes)


def _source_app_retention_delete_names(
    config: AppConfig,
    source_timeshift_index: dict[str, SnapshotMeta],
    *,
    state: dict | None = None,
) -> set[str]:
    """Return the app's own Timeshift snapshots beyond ``manual_snapshot.retention_count``.

    The Timeshift snapshot folder is Timeshift's, except for the on-demand
    snapshots this app created (tag O plus the marker in the comment). Those
    are retired by count alone: the newest ``retention_count`` stay, every
    older one is a candidate. Tags (H/D/W/M/B) do not matter here, and the
    backup's retention rules do not either: the backup and send-cache copies
    follow the retention rules on their own.

    A tracked date (in the cache or backup but not a proven pair) and a date
    in ``retention.protected_snapshots`` are never candidates. A candidate is
    still deleted only after its backup is proven complete (see
    ``_authorized_source_timeshift_delete_names``).
    """

    if not config.manual_snapshot.cleanup_enabled:
        return set()
    marker = config.manual_snapshot.marker
    app_names = sorted(
        name
        for name, snapshot in source_timeshift_index.items()
        if _is_current_source_app_created_ondemand(snapshot, marker)
    )
    count = config.manual_snapshot.retention_count
    kept = set(app_names[-count:]) if count > 0 else set()
    excluded = set((state or {}).get("tracked_dates", {})) | set(config.retention.protected_snapshots)
    return {name for name in app_names if name not in kept and name not in excluded}


def _authorized_source_timeshift_delete_names(
    config: AppConfig,
    state: dict,
    source_timeshift_index: dict[str, SnapshotMeta],
    destination_index: inventory.BtrfsIndex,
    source_delete_candidates: set[str],
) -> tuple[set[str], bool]:
    """Authorize source deletion from direct backup proof or a backed retained window.

    Normal tracked prune candidates are authorized only when state plus the
    live destination prove a complete transfer.  For legacy 0.1.73 source
    leftovers whose state/destination entry was already pruned, an old source
    snapshot may still be retired when all newest ``retention_count``
    app-created source snapshots are currently proven complete on the backup.
    That migration rule cleans the historical one-sided retention backlog
    without allowing a failed/unsynced newest snapshot to trigger source loss.
    """

    authorized: set[str] = set()
    for name in source_delete_candidates:
        if _destination_snapshot_is_proven_complete(config, state, destination_index, name):
            authorized.add(name)

    manual_count = config.manual_snapshot.retention_count
    app_names = sorted(
        name
        for name, snapshot in source_timeshift_index.items()
        if _is_current_source_app_created_ondemand(snapshot, config.manual_snapshot.marker)
    )
    retained_window = app_names[-manual_count:] if manual_count > 0 else []
    retained_window_proven = bool(retained_window) and len(retained_window) == manual_count and all(
        _destination_snapshot_is_proven_complete(config, state, destination_index, name)
        for name in retained_window
    )

    if retained_window_proven:
        for name in source_delete_candidates:
            if name not in state.get("snapshots", {}):
                authorized.add(name)

    return authorized, retained_window_proven


_LEVEL_UNITS = {"H": "hours", "D": "days", "W": "weeks", "M": "months"}


def _snapshot_time(name: str) -> datetime | None:
    try:
        return datetime.strptime(name, "%Y-%m-%d_%H-%M-%S")
    except ValueError:
        return None


def _minus_units(moment: datetime, count: int, unit: str) -> datetime:
    """``moment`` minus ``count`` hours/days/weeks/months (months clamp the day, like GLib)."""

    if unit == "hours":
        return moment - timedelta(hours=count)
    if unit == "days":
        return moment - timedelta(days=count)
    if unit == "weeks":
        return moment - timedelta(weeks=count)
    month_index = moment.year * 12 + (moment.month - 1) - count
    year, month = divmod(month_index, 12)
    month += 1
    last_day = calendar.monthrange(year, month)[1]
    return moment.replace(year=year, month=month, day=min(moment.day, last_day))


def _retention_now(names: list[str], now: datetime | None) -> datetime:
    """Age reference: the current time, or the newest snapshot when its name is later (source clock ahead)."""

    reference = now or datetime.now()
    times = [moment for moment in (_snapshot_time(name) for name in names) if moment is not None]
    return max([reference, *times])


def timeshift_level_survivors(
    names: list[str], count: int, unit: str, *, now: datetime, commented: set[str],
) -> set[str]:
    """Which snapshots keep one H/D/W/M tag under Timeshift's own rule.

    Mirrors Timeshift's ``SnapshotRepo.auto_remove``: while more than ``count``
    snapshots carry the tag, the oldest ones older than ``count`` units lose
    it, one at a time; a snapshot with a comment never loses it (it still
    counts). Same in every Timeshift release from 24.01.1 to 26.11.2.
    """

    ordered = sorted(names)
    kept = set(ordered)
    remaining = len(ordered)
    if remaining <= count:
        return kept
    limit = _minus_units(now, count, unit)
    for name in ordered:
        if name in commented:
            continue
        moment = _snapshot_time(name)
        if moment is not None and moment < limit and remaining > count:
            kept.discard(name)
            remaining -= 1
    return kept


def retention_records(state: dict) -> dict[str, dict]:
    """Every date retention decides about: tracked dates plus proven pairs (pairs win)."""

    return {**state.get("tracked_dates", {}), **state.get("snapshots", {})}


def is_autosnap_apt(record: dict, marker: str) -> bool:
    """True when the saved Timeshift comment shows timeshift-autosnap-apt made the snapshot."""

    return bool(marker) and marker in str(record.get("comment") or "")


def autosnap_apt_removed(config: AppConfig, records: dict[str, dict], timeshift_names: set[str] | None) -> set[str]:
    """Dates timeshift-autosnap-apt made that Timeshift no longer lists.

    Empty unless ``retention.follow_autosnap_apt`` is on and Timeshift's list
    was read in this run (``timeshift_names`` is not None) and lists at least
    one snapshot: an empty or unread list proves nothing about what was removed.
    """

    if not config.retention.follow_autosnap_apt or not timeshift_names:
        return set()
    marker = config.retention.autosnap_apt_marker
    return {name for name, record in records.items() if name not in timeshift_names and is_autosnap_apt(record, marker)}


def removed_ondemand(
    config: AppConfig,
    state: dict,
    timeshift_names: set[str] | None,
) -> set[str]:
    """Your own on-demand snapshots you deleted in Timeshift that ``state.json`` still records.

    A date qualifies only when ``retention.follow_removed_ondemand`` is on and
    it is recorded in ``state.json`` (a proven pair or a tracked date), tagged
    O, not made by this app (``manual_snapshot.marker``) or by
    timeshift-autosnap-apt (``retention.autosnap_apt_marker``), and absent from
    a Timeshift list that was read and is non-empty. Its copies are then
    deleted wherever they are: send cache, backup or both. That includes a
    date only the backup still holds, so its last copy is removed too.
    """

    if not config.retention.follow_removed_ondemand or not timeshift_names:
        return set()
    app_marker = config.manual_snapshot.marker.lower().strip()
    apt_marker = config.retention.autosnap_apt_marker
    selected = set()
    for name, record in retention_records(state).items():
        if name in timeshift_names or "O" not in record.get("tags", []):
            continue
        if _is_app_created_ondemand(record, app_marker) or is_autosnap_apt(record, apt_marker):
            continue
        selected.add(name)
    return selected


def build_prune_plan(
    config: AppConfig,
    state: dict,
    *,
    common_parent_name: str | None = None,
    now: datetime | None = None,
    timeshift_names: set[str] | None = None,
) -> PrunePlan:
    """Build retention plan from state without deleting anything.

    Retention covers every date the app holds: proven pairs ("snapshots") and
    tracked dates that exist only in the cache and/or backup or could not be
    proven ("tracked_dates"). Tracked dates are kept or deleted by the same
    rules; they never count as the newest synced snapshot or a common parent.

    On-demand cleanup is intentionally split into two independent decisions:

    * manual_snapshot.cleanup_enabled controls app-created tag O snapshots whose
      saved Timeshift comment contains manual_snapshot.marker.
    * retention.cleanup_ondemand controls normal/user-created tag O snapshots.

    This prevents normal manual Timeshift snapshots from being deleted merely
    because the app also has its own on-demand snapshot retention rule.

    With ``retention.follow_autosnap_apt`` and ``timeshift_names`` (the dates
    Timeshift lists now), a timeshift-autosnap-apt date that Timeshift no
    longer lists is deleted whatever its tags: autosnap-apt retired it. Only
    ``protected_snapshots``, the newest synced snapshot and the latest common
    parent still keep it.

    With ``retention.follow_removed_ondemand``, your own on-demand snapshot
    that Timeshift no longer lists is deleted the same way, from the send cache
    and the backup wherever its copies are (see ``removed_ondemand``).
    """

    snapshots = state.get("snapshots", {})
    records = retention_records(state)
    names = sorted(records)
    proven = sorted(snapshots)
    plan = PrunePlan()
    if not names:
        return plan

    marker = config.manual_snapshot.marker.lower().strip()
    app_created_ondemand = {
        name for name in names if _is_app_created_ondemand(records[name], marker)
    }
    normal_ondemand = {
        name
        for name in names
        if "O" in records[name].get("tags", []) and name not in app_created_ondemand
    }

    for name in config.retention.protected_snapshots:
        if name in records:
            plan.add_keep(name, "protected")
    # A backup copy whose tags cannot be read is never deleted for lack of
    # information. (A cache-only date that Timeshift no longer lists has no
    # tag source at all, so no tag rule keeps it.)
    for name in names:
        record = records[name]
        if record.get("tags_source") == "unknown" and record.get("in_backup"):
            plan.add_keep(name, "tags unknown: backup info.json unreadable; kept until checked")
    if config.retention.keep_latest and proven:
        plan.add_keep(proven[-1], "newest synced snapshot")

    # App-created on-demand retention. This only affects snapshots with the
    # configured marker in the saved Timeshift comment.
    if config.manual_snapshot.cleanup_enabled:
        manual_count = config.manual_snapshot.retention_count
        selected = sorted(app_created_ondemand, reverse=True)
        for name in selected[:manual_count]:
            plan.add_keep(name, f"app-created on-demand retention count {manual_count}")
    else:
        for name in sorted(app_created_ondemand):
            plan.add_keep(name, "app-created on-demand cleanup disabled")

    # Normal/user-created on-demand retention. This is independent from the
    # app-created rule above and is disabled by default for safety.
    if config.retention.cleanup_ondemand:
        selected = sorted(normal_ondemand, reverse=True)
        for name in selected[: config.retention.ondemand]:
            plan.add_keep(name, f"normal on-demand retention count {config.retention.ondemand}")
    else:
        for name in sorted(normal_ondemand):
            plan.add_keep(name, "normal on-demand cleanup disabled")

    # Non-O Timeshift tag retention. Tag O is handled separately above so the
    # two on-demand cleanup switches stay independent.
    reference = _retention_now(names, now)
    commented = {
        name for name in names
        if config.retention.keep_commented
        and str(records[name].get("comment") or "").strip()
        and name not in app_created_ondemand
    }
    for tag, count in config.retention.counts_by_tag().items():
        if tag == "O":
            continue
        tagged = sorted(name for name in names if tag in records[name].get("tags", []))
        if tag in _LEVEL_UNITS and config.retention.timeshift_age_rule:
            unit = _LEVEL_UNITS[tag]
            survivors = timeshift_level_survivors(tagged, max(count, 0), unit, now=reference, commented=commented)
            by_rule = timeshift_level_survivors(tagged, max(count, 0), unit, now=reference, commented=set())
            for name in sorted(survivors):
                why = (f"newest {count} or younger than {count} {unit}" if name in by_rule
                       else "has a comment (Timeshift never drops its tags)")
                plan.add_keep(name, f"tag {tag}: {why}")
            continue
        if count > 0:
            for name in sorted(tagged, reverse=True)[:count]:
                plan.add_keep(name, f"tag {tag} retention count {count}")
        if tag != "B":
            for name in tagged:
                if name in commented:
                    plan.add_keep(name, f"tag {tag}: has a comment (Timeshift never drops its tags)")

    if config.retention.keep_latest_common_parent and proven:
        # Metadata-only selection uses the newest name as a provisional seed.
        # Actual pruning supplies the newest live UUID-confirmed complete pair.
        plan.add_keep(common_parent_name or proven[-1], "latest common parent safety")

    # timeshift-autosnap-apt removed these from Timeshift (its own maxSnapshots);
    # follow it in the backup and the send cache unless a safety keep applies.
    safety = set(config.retention.protected_snapshots)
    if config.retention.keep_latest and proven:
        safety.add(proven[-1])
    if config.retention.keep_latest_common_parent and proven:
        safety.add(common_parent_name or proven[-1])
    followed = {name: "timeshift-autosnap-apt removed it from Timeshift (retention.follow_autosnap_apt)"
                for name in autosnap_apt_removed(config, records, timeshift_names)}
    for name in removed_ondemand(config, state, timeshift_names):
        followed[name] = "on-demand snapshot removed from Timeshift (retention.follow_removed_ondemand)"
    for name in sorted(followed):
        if name in safety:
            continue
        plan.keep.discard(name)
        plan.reasons[name] = []
        plan.add_delete(name, followed[name])

    for name in names:
        if name not in plan.keep and name not in plan.delete:
            plan.add_delete(
                name,
                _delete_reason_for_snapshot(
                    config,
                    records,
                    name,
                    app_created_ondemand=app_created_ondemand,
                    normal_ondemand=normal_ondemand,
                ),
            )
    plan.delete -= plan.keep
    plan.delete_tracked = {name for name in plan.delete if name not in snapshots}
    plan.delete -= plan.delete_tracked
    return plan


def _delete_destination_snapshot_for_prune(config: AppConfig, snapshot_name: str) -> bool:
    """Delete one destination date through the shared tree engine."""

    snapshot_path = config.destination.target_root / "snapshots" / snapshot_name
    ops = BtrfsOps(
        CommandEndpoint.local("destination"),
        config.destination.sudo,
        config.destination.btrfs_command,
    )
    result = delete_subvolume_tree(
        ops,
        snapshot_path,
        allowed_regular_names={"info.json"},
        expected_subvolume_paths={snapshot_path / subvolume for subvolume in config.source.subvolumes},
        refuse_unknown_entries=True,
    )
    if result.success:
        print("  destination: confirmed gone; info.json was removed with the date subvolume")
        return True
    print("  warning: destination cleanup incomplete; keeping state entry for retry")
    for error in result.errors:
        print(f"    {error}")
    for path in result.remaining:
        print(f"    remaining: {path}")
    return False

def _delete_prune_item(
    config: AppConfig,
    state: dict,
    plan: PrunePlan,
    source_runner: SourceRunner | None,
    source_timeshift_index: dict[str, SnapshotMeta] | None,
    source_timeshift_delete_allowed: set[str],
    name: str,
    *,
    source_cache_index: inventory.BtrfsIndex | None = None,
    cleanup_result: PruneResult | None = None,
    source_timeshift_delete_candidates: set[str] | None = None,
) -> bool:
    """Execute one prune item and remove state only after every required side is gone.

    The backup and send-cache copies follow the retention rules. The app's own
    Timeshift original goes too only when it is beyond the app-snapshot count
    (``source_timeshift_delete_candidates``); within the count it stays in
    Timeshift and only the backup/cache copies are removed.
    """

    snapshot_state = state.get("snapshots", {}).get(name, {})
    delete_source_timeshift = (
        config.manual_snapshot.cleanup_enabled
        and _is_app_created_ondemand(snapshot_state, config.manual_snapshot.marker)
    )
    delete_cache = bool(
        source_runner
        and config.source.cleanup_superseded_cache
        and config.source.cache_root
    )

    timeshift_kept_by_count = False
    if delete_source_timeshift and source_timeshift_index is not None:
        current = source_timeshift_index.get(name)
        if (
            current is not None
            and source_timeshift_delete_candidates is not None
            and name not in source_timeshift_delete_candidates
        ):
            delete_source_timeshift = False
            timeshift_kept_by_count = True
        elif current is not None and name not in source_timeshift_delete_allowed:
            print()
            print("RETENTION DELETE")
            print(f"  snapshot: {name}")
            print("  skipped: paired source deletion is not safely authorized by current Timeshift + destination proof")
            print("  result: destination/cache/state are left untouched so this can be retried safely")
            return False

    print()
    print("RETENTION DELETE")
    print(f"  snapshot: {name}")
    print(f"  tags:     {tags_text(snapshot_state.get('tags', []))}")
    for reason in _delete_reasons(plan, name):
        print(f"  why:      {reason}")
    if timeshift_kept_by_count:
        print(f"  Timeshift: original kept (among the newest manual_snapshot.retention_count="
              f"{config.manual_snapshot.retention_count} app snapshots)")

    workflow = plan_prune_snapshot(
        name,
        delete_cache=delete_cache,
        delete_destination=True,
        delete_source_timeshift=delete_source_timeshift,
    )
    status = {"destination": True, "cache": True, "source_timeshift": True}

    def delete_source_timeshift_action(_action):
        print("\nRetention Delete Source Timeshift snapshot")
        if source_runner is None or source_timeshift_index is None:
            print("  warning: source Timeshift inventory is unavailable; keeping backup/state for retry")
            status["source_timeshift"] = False
            return False
        status["source_timeshift"] = _delete_source_timeshift_snapshot_for_prune(
            config,
            state,
            source_runner,
            source_timeshift_index,
            name,
        )
        if cleanup_result is not None and status["source_timeshift"]:
            cleanup_result.source_timeshift_cleanup_completed += 1
        return status["source_timeshift"]

    def delete_destination(_action):
        print("\nRetention Delete Destination")
        if not status["source_timeshift"]:
            print("  skipped: source Timeshift retention step was not confirmed")
            status["destination"] = False
            return False
        if cleanup_result is not None:
            cleanup_result.destination_cleanup_attempted += 1
        status["destination"] = _delete_destination_snapshot_for_prune(config, name)
        if cleanup_result is not None and status["destination"]:
            cleanup_result.destination_cleanup_completed += 1
        return status["destination"]

    def delete_cache_action(_action):
        print("\nRetention Delete Source send-cache")
        if not status["source_timeshift"] or not status["destination"]:
            print("  skipped: earlier source/destination retention step was not confirmed")
            status["cache"] = False
            return False
        assert source_runner is not None
        tracked_cache = bool(_source_cache_delete_paths(config, name, snapshot_state))
        if cleanup_result is not None and tracked_cache:
            cleanup_result.cache_cleanup_attempted += 1
        status["cache"] = _cleanup_source_cache_for_pruned_snapshot(
            config,
            source_runner,
            name,
            snapshot_state,
            source_cache_index=source_cache_index,
        )
        if cleanup_result is not None and tracked_cache and status["cache"]:
            cleanup_result.cache_cleanup_completed += 1
        return status["cache"]

    def remove_state(_action):
        print("\nState")
        if status["destination"] and status["cache"] and status["source_timeshift"]:
            remove_snapshot_from_state(state, name)
            print("  removed; all required destination/cache/source retention actions are confirmed")
            return True
        print("  kept; cleanup can be retried safely on the next prune")
        return False

    executor = WorkflowExecutor({
        ActionKind.DELETE_DESTINATION_TREE: delete_destination,
        ActionKind.DELETE_CACHE_TREE: delete_cache_action,
        ActionKind.DELETE_SOURCE_TIMESHIFT: delete_source_timeshift_action,
        ActionKind.REMOVE_STATE: remove_state,
    })
    results = executor.execute(workflow)
    return bool(results and results[-1][1])


def print_prune_plan(config: AppConfig, plan: PrunePlan, state: dict, *, dry_run: bool) -> None:
    """Write an easy-to-read retention summary to terminal and .succes."""

    snapshots = state.get("snapshots", {})
    tracked = state.get("tracked_dates", {})
    mode_text = "dry-run plan" if dry_run else "real deletion plan"
    lines = [
        "",
        "RETENTION SUMMARY",
        "=================",
        f"  mode:              {mode_text}",
        f"  snapshots in state:{len(snapshots):>5}",
        f"  tracked dates:     {len(tracked):>5}  (in cache/backup, not a proven pair)",
        f"  kept by rules:     {len(plan.keep):>5}",
        f"  delete candidates: {len(plan.delete) + len(plan.delete_tracked):>5}",
    ]

    if not plan.delete and not plan.delete_tracked:
        lines += ["  deletion:          none", ""]
        emit_success_summary("\n".join(lines))
        return

    lines += ["", "RETENTION DELETE PLAN", "---------------------"]
    for name in sorted(plan.delete):
        snapshot_state = snapshots.get(name, {})
        action = "WOULD DELETE" if dry_run else "DELETE"
        lines.append(f"  [{action}] {name}  tags={tags_text(snapshot_state.get('tags', []))}")
        destination_paths = _destination_delete_paths(config, snapshot_state)
        if destination_paths:
            lines.append("      destination subvolumes:")
            for subvol_name, destination_path in destination_paths:
                lines.append(f"        {subvol_name}: {destination_path}")
        cache_paths = _source_cache_delete_paths(config, name, snapshot_state)
        if cache_paths:
            lines.append("      app-owned source send-cache subvolumes:")
            for subvol_name, send_path in cache_paths:
                lines.append(f"        {subvol_name}: {send_path}")
        protected_paths = _protected_timeshift_send_paths(config, name, snapshot_state)
        if protected_paths:
            lines.append("      Timeshift original send paths protected from raw Btrfs deletion:")
            for subvol_name, send_path in protected_paths:
                lines.append(f"        {subvol_name}: {send_path}")
        if config.manual_snapshot.cleanup_enabled and _is_app_created_ondemand(
            snapshot_state, config.manual_snapshot.marker
        ):
            lines.append("      source Timeshift snapshot:")
            lines.append(
                f"        {config.source.snapshot_root}/{name} "
                "(real prune re-verifies current tag O + marker, then uses timeshift --delete)"
            )
        for reason in _delete_reasons(plan, name):
            lines.append(f"      why: {reason}")
    for name in sorted(plan.delete_tracked):
        record = tracked.get(name, {})
        action = "WOULD DELETE" if dry_run else "DELETE"
        lines.append(f"  [{action}] {name}  tags={tags_text(record.get('tags', []))}  (tracked date; tags from {record.get('tags_source', 'unknown')})")
        if record.get("in_backup"):
            lines.append(f"      backup date: {config.destination.target_root / 'snapshots' / name}")
        if record.get("in_cache") and config.source.cache_root:
            lines.append(f"      send-cache date: {cache_parent_path(config.source.cache_root, name)}")
        lines.append(f"      not a proven pair: {record.get('reason', '')}")
        for reason in _delete_reasons(plan, name):
            lines.append(f"      why: {reason}")
    lines.append("")
    emit_success_summary("\n".join(lines))


def _tracked_places(record: dict) -> str:
    places = [label for label, present in (("in the backup", record.get("in_backup")), ("in the send cache", record.get("in_cache"))) if present]
    return " and ".join(places) or "nowhere"


def _delete_tracked_date(
    config: AppConfig, state: dict, source_runner: SourceRunner | None, name: str,
) -> bool:
    """Delete one tracked date from the backup and the send cache; drop it from state only when both are gone.

    The backup copy goes first (same checks as paired retention: only the
    configured payloads and info.json, nothing unknown), then the cache copy
    (below cache_root, never below snapshot_root). Timeshift originals are
    never touched here.
    """

    tracked = state.setdefault("tracked_dates", {})
    record = tracked.get(name)
    if record is None:
        return True
    print()
    print("RETENTION DELETE (tracked date)")
    print(f"  snapshot: {name}")
    print(f"  tags:     {tags_text(record.get('tags', []))} (from {record.get('tags_source')})")
    print(f"  held:     {_tracked_places(record)}")
    if record.get("in_backup"):
        print("\nRetention Delete Destination")
        if not _delete_destination_snapshot_for_prune(config, name):
            return False
        record["in_backup"] = False
    if record.get("in_cache"):
        print("\nRetention Delete Source send-cache")
        if not config.source.cache_root or source_runner is None:
            print("  warning: the send cache cannot be reached; keeping the tracked date for retry")
            return False
        ops = BtrfsOps(CommandEndpoint.for_source(source_runner), config.source.sudo, config.source.btrfs_command)
        parent = cache_parent_path(config.source.cache_root, name)
        result = delete_subvolume_tree(ops, parent, protected_roots=[config.source.snapshot_root], refuse_unknown_entries=True)
        if not result.success:
            print("  warning: source send-cache cleanup incomplete; keeping the tracked date for retry")
            for error in result.errors:
                print(f"    {error}")
            for path in result.remaining:
                print(f"    remaining: {path}")
            return False
        print(f"  source send-cache: confirmed gone {parent}")
        record["in_cache"] = False
    tracked.pop(name, None)
    if not tracked:
        state.pop("tracked_dates", None)
    # The date is gone from both places, so a warning raised for it earlier in
    # this run ("now tracked for retention", "tags cannot be read") is settled.
    run_status.resolve(f"state-date:{name}")
    run_status.resolve(f"unknown-tags:{name}")
    print("\nState\n  tracked date removed; gone from the backup and the send cache")
    return True


def _report_autosnap_apt_follow(config: AppConfig, state: dict, timeshift_names: set[str] | None) -> None:
    """Say when ``follow_autosnap_apt`` cannot be applied in this prune; never skip it silently."""

    if not config.retention.follow_autosnap_apt:
        return
    marker = config.retention.autosnap_apt_marker
    held = sorted(name for name, record in retention_records(state).items() if is_autosnap_apt(record, marker))
    if not held:
        return
    if timeshift_names is None:
        reason = "Timeshift's snapshot list was not read in this prune"
    elif not timeshift_names:
        reason = "Timeshift lists no snapshots, which proves nothing about what autosnap-apt removed"
    else:
        return
    run_status.held_back(
        f"retention: follow_autosnap_apt not applied to {len(held)} autosnap-apt date(s): {reason}; "
        "they follow the ordinary retention rules in this run"
    )


def _report_removed_ondemand_follow(config: AppConfig, state: dict, timeshift_names: set[str] | None) -> None:
    """Say when ``follow_removed_ondemand`` cannot be applied in this prune; never skip it silently."""

    if not config.retention.follow_removed_ondemand or timeshift_names:
        return
    app_marker = config.manual_snapshot.marker.lower().strip()
    apt_marker = config.retention.autosnap_apt_marker
    own = [
        name for name, record in retention_records(state).items()
        if "O" in record.get("tags", [])
        and not _is_app_created_ondemand(record, app_marker)
        and not is_autosnap_apt(record, apt_marker)
    ]
    if not own:
        return
    reason = ("Timeshift's snapshot list was not read in this prune" if timeshift_names is None
              else "Timeshift lists no snapshots, which proves nothing about what was removed")
    run_status.held_back(
        f"retention: follow_removed_ondemand not applied to {len(own)} on-demand date(s): {reason}; "
        "they follow the ordinary retention rules in this run"
    )


def _confirmed_prune_parent(config: AppConfig, state: dict) -> str:
    """Prove a complete live send/receive anchor before pruning its siblings.

    Reuse sync's UUID/read-only proof so retention cannot keep an unusable newer
    hourly while deleting the last matching daily. The local import avoids the
    existing sync-to-retention module dependency during initialization.
    """

    from .sync import _find_confirmed_sync_floor, _snapshots_from_source_inventory

    source = SourceRunner.from_config(config)
    source_inventory = inventory.build_source_inventory(
        source,
        snapshot_root=config.source.snapshot_root,
        cache_root=config.source.cache_root,
        sudo=config.source.sudo,
        btrfs_command=config.source.btrfs_command,
        timeshift_command=config.source.timeshift_command,
        required=True,
    )
    destination_index = inventory.build_local_btrfs_index(
        config.destination.target_root / "snapshots",
        sudo=config.destination.sudo,
        btrfs_command=config.destination.btrfs_command,
        include_root=True,
    )
    name, reason = _find_confirmed_sync_floor(
        config, source, state,
        _snapshots_from_source_inventory(config, source, source_inventory),
        source_cache_index=source_inventory.cache_index,
        source_snapshot_index=source_inventory.snapshot_index,
        destination_index=destination_index,
    )
    if name is None:
        raise RuntimeError(
            "Refusing retention cleanup: keep_latest_common_parent is enabled, "
            "but no complete read-only UUID-matching source/destination parent is proven. "
            + reason
        )
    return name


def forecast_cleanup(config, state, source_by_name, cache_index, destination_index, pending_names, *, prune_plan=None) -> None:
    """Estimate post-send date jobs from existing inventory; never probe, authorize or delete."""
    progress = cleanup_progress()
    if progress is None or not progress.enabled:
        return
    try:
        from copy import deepcopy
        from .reconciliation import cache_cleanup_candidates, destination_cleanup_candidates
        projected = deepcopy(state)
        snapshots = projected.setdefault("snapshots", {})
        # Pending dates are hypothetical completed sends for retention counting only.
        for name in set(snapshots) | set(pending_names):
            meta = source_by_name.get(name)
            if meta is not None:
                snapshots.setdefault(name, {}).update(tags=list(meta.tags), comment=meta.comment)
        plan = prune_plan if prune_plan is not None else build_prune_plan(config, projected, timeshift_names=set(source_by_name))
        progress.plan("paired", plan.delete, estimated=True)
        source_only = _source_app_retention_delete_names(config, source_by_name, state=projected) - plan.delete
        progress.plan("source", source_only, estimated=True)
        for name in plan.delete:
            snapshots.pop(name, None)
        latest = max(snapshots, default=None)
        cache_enabled = bool(config.source.delete_redundant_snapshots and config.source.cleanup_superseded_cache and config.source.cache_root)
        if not cache_enabled or not latest:
            cache_names = []
        else:
            cache_names = None if cache_index is None else set(cache_cleanup_candidates(config, projected, cache_index, latest)) - plan.delete
        progress.plan("cache", cache_names, estimated=True)
        if not config.destination.delete_redundant_snapshots or not latest or not config.source.cache_root:
            destination_names = []
        else:
            destination_names = None if cache_index is None or destination_index is None else set(destination_cleanup_candidates(config, projected, cache_index, destination_index, latest)) - plan.delete
        progress.plan("destination", destination_names, estimated=True)
    except Exception:
        # Forecasting is optional; unknown is safer than a stale or fabricated zero.
        for group in progress.GROUPS:
            progress.plan(group, None, estimated=True)


def prune(
    config: AppConfig,
    state: dict,
    *,
    dry_run: bool,
    yes_delete: bool,
    source_timeshift_index: dict[str, SnapshotMeta] | None = None,
    reconcile_inventory: bool = False,
    successful_sync: bool = False,
) -> PruneResult:
    """Apply paired retention; CLI callers enable inventory reconciliation and bounded extra cache cleanup."""

    progress = None if dry_run else cleanup_progress()
    if progress:
        report_phase("cleanup_planning")
    context = None
    if reconcile_inventory:
        from .reconciliation import prepare_reconciliation
        context = prepare_reconciliation(config, state, dry_run=dry_run)
        source_timeshift_index = context.source_by_name

    timeshift_names = set(source_timeshift_index) if source_timeshift_index is not None else None
    _report_autosnap_apt_follow(config, state, timeshift_names)
    _report_removed_ondemand_follow(config, state, timeshift_names)
    plan = build_prune_plan(config, state, timeshift_names=timeshift_names)
    if plan.delete and config.retention.keep_latest_common_parent:
        common_parent_name = _confirmed_prune_parent(config, state)
        plan = build_prune_plan(config, state, common_parent_name=common_parent_name, timeshift_names=timeshift_names)
    state_names_before_prune = set(state.get("snapshots", {}))

    source_runner: SourceRunner | None = None
    source_delete_candidates: set[str] = set()
    source_delete_allowed: set[str] = set()
    retained_window_proven = False
    destination_index: inventory.BtrfsIndex | None = None
    legacy_source_only_candidates: set[str] = set()

    # Source app-snapshot retention must also find legacy 0.1.73 leftovers that
    # are no longer represented in state.  Therefore one current Timeshift list
    # is loaded whenever manual cleanup is enabled, even if destination state
    # currently has no delete candidate. Standalone prune can pass the list it
    # already read while refreshing metadata, avoiding a duplicate SSH call.
    if config.manual_snapshot.cleanup_enabled:
        source_runner = SourceRunner.from_config(config)
        if source_timeshift_index is None:
            print()
            print("Refreshing current source Timeshift metadata for app-snapshot retention...")
            source_timeshift_index = _load_source_timeshift_index(config, source_runner)
        source_delete_candidates = _source_app_retention_delete_names(config, source_timeshift_index, state=state)

        if source_delete_candidates:
            destination_index = inventory.build_local_btrfs_index(
                config.destination.target_root / "snapshots",
                sudo=config.destination.sudo,
                btrfs_command=config.destination.btrfs_command,
                include_root=True,
            )
            source_delete_allowed, retained_window_proven = _authorized_source_timeshift_delete_names(
                config,
                state,
                source_timeshift_index,
                destination_index,
                source_delete_candidates,
            )

    print_prune_plan(config, plan, state, dry_run=dry_run)
    for name, record in sorted(state.get("tracked_dates", {}).items()):
        if record.get("tags_source") == "unknown" and record.get("in_backup"):
            run_status.held_back(
                f"retention: backup date {name} is kept because its info.json tags cannot be read; check it",
                key=f"unknown-tags:{name}",
            )

    if source_delete_candidates:
        # Candidates the backup plan does not delete lose only their Timeshift
        # original: their backup/cache copies stay while retention keeps them,
        # and legacy source leftovers have no backup entry at all.
        legacy_source_only_candidates = source_delete_candidates - plan.delete
        legacy_candidates = sorted(name for name in legacy_source_only_candidates if name not in state_names_before_prune)
        print("SOURCE TIMESHIFT APP-SNAPSHOT RETENTION")
        print("=======================================")
        print(f"  current app-created O snapshots: {sum(1 for s in (source_timeshift_index or {}).values() if _is_current_source_app_created_ondemand(s, config.manual_snapshot.marker))}")
        print(f"  configured retention_count:      {config.manual_snapshot.retention_count}")
        print(f"  source delete candidates:        {len(source_delete_candidates)}")
        print(f"  safely authorized now:           {len(source_delete_allowed)}")
        kept_in_backup = len(legacy_source_only_candidates) - len(legacy_candidates)
        if kept_in_backup:
            print(f"  Timeshift only (backup keeps):   {kept_in_backup}")
        if legacy_candidates:
            print(f"  legacy source-only candidates:   {len(legacy_candidates)}")
            print(f"  newest retained backup window:   {'proven' if retained_window_proven else 'NOT PROVEN'}")
        for name in sorted(source_delete_candidates):
            action = "WOULD DELETE" if dry_run else "DELETE"
            authorization = "authorized" if name in source_delete_allowed else "blocked: backup proof incomplete"
            print(f"  [{action}] {name}: {authorization}")
        print()

    if progress:
        if context is not None:
            forecast_cleanup(config, state, context.source_by_name,
                             context.source_inventory.cache_index, context.destination_index,
                             [], prune_plan=plan)
        progress.plan("paired", plan.delete | plan.delete_tracked)
        progress.plan("source", legacy_source_only_candidates)
        if context is None or not successful_sync or not (config.source.delete_redundant_snapshots and config.source.cleanup_superseded_cache and config.source.cache_root):
            progress.plan("cache", [])
        if context is None or not successful_sync or not (config.destination.delete_redundant_snapshots and config.source.cache_root):
            progress.plan("destination", [])
        report_phase("cleanup")

    cleanup_result = PruneResult(
        plan=plan,
        dry_run=dry_run,
        source_delete_candidates=len(source_delete_candidates),
        source_delete_authorized=len(source_delete_allowed),
        remaining_state=len(state.get("snapshots", {})),
        cache_cleanup_enabled=bool(config.source.cleanup_superseded_cache and config.source.cache_root),
        redundant_destination_cleanup_enabled=bool(context is not None and config.destination.delete_redundant_snapshots),
        redundant_cache_cleanup_enabled=bool(context is not None and config.source.delete_redundant_snapshots and config.source.cleanup_superseded_cache and config.source.cache_root),
        cache_delete_candidates=sum(
            bool(_source_cache_delete_paths(config, name, state.get("snapshots", {}).get(name, {})))
            for name in plan.delete
        ),
    )
    if dry_run:
        if context is not None:
            _apply_redundant_cache_cleanup(config, state, context, cleanup_result, yes_delete=False, successful_sync=successful_sync)
            _apply_redundant_destination_cleanup(config, state, context, cleanup_result, yes_delete=False, successful_sync=successful_sync)
        print("Dry-run: no retention deletes were performed.")
        side_summary = format_prune_cleanup_summaries(cleanup_result)
        print(side_summary)
        logger = get_logger()
        if logger:
            logger.success_text(side_summary + "\n")
        return cleanup_result
    if (plan.delete or plan.delete_tracked or source_delete_candidates) and not yes_delete:
        raise RuntimeError("Refusing to delete without --yes-delete")

    needs_cache_cleanup = bool(
        plan.delete and config.source.cleanup_superseded_cache and config.source.cache_root
    )
    needs_tracked_cache = any(state.get("tracked_dates", {}).get(name, {}).get("in_cache") for name in plan.delete_tracked)
    if source_runner is None and (needs_cache_cleanup or needs_tracked_cache):
        source_runner = SourceRunner.from_config(config)

    source_cache_index = (
        inventory.build_source_btrfs_index(
            source_runner,
            config.source.cache_root,
            sudo=config.source.sudo,
            btrfs_command=config.source.btrfs_command,
            include_root=True,
        )
        if source_runner and needs_cache_cleanup and config.source.cache_root
        else None
    )
    if source_cache_index is not None:
        print()
        print(f"Source send-cache index: {len(source_cache_index.by_path)} indexed subvolume(s) below {source_cache_index.root}")

    deleted = 0
    not_deleted: list[str] = []
    for name in sorted(plan.delete):
        if progress:
            progress.current("paired", name)
        confirmed = _delete_prune_item(
            config,
            state,
            plan,
            source_runner,
            source_timeshift_index,
            source_delete_allowed,
            name,
            source_cache_index=source_cache_index,
            cleanup_result=cleanup_result,
            source_timeshift_delete_candidates=source_delete_candidates,
        )
        if progress:
            progress.complete("paired", name, confirmed)
        if confirmed:
            deleted += 1
        else:
            not_deleted.append(name)

    # Tracked dates (in the cache and/or backup, not proven pairs) outside the
    # rules: removed from both places, then from state.json.
    for name in sorted(plan.delete_tracked):
        if progress:
            progress.current("paired", name)
        confirmed = _delete_tracked_date(config, state, source_runner, name)
        if progress:
            progress.complete("paired", name, confirmed)
        if confirmed:
            deleted += 1
        else:
            not_deleted.append(name)

    # Clean source-only leftovers created by the old one-sided retention
    # behavior.  Only candidates absent from state are eligible here; tracked
    # candidates are handled transactionally with destination/cache/state above.
    legacy_deleted = 0
    legacy_not_deleted: list[str] = []
    if source_runner is not None and source_timeshift_index is not None:
        for name in sorted(legacy_source_only_candidates):
            if progress:
                progress.current("source", name)
            in_backup = name in state_names_before_prune
            label = "SOURCE TIMESHIFT APP-SNAPSHOT" if in_backup else "SOURCE TIMESHIFT LEGACY"
            if name not in source_delete_allowed:
                if progress:
                    progress.complete("source", name, False)
                print()
                print(f"{label} RETENTION SKIP: {name}")
                if in_backup:
                    print("  reason: the backup copy is not proven complete (state plus every live backup payload)")
                else:
                    print("  reason: newest retained app-snapshot backup window is not fully proven")
                legacy_not_deleted.append(name)
                continue
            print()
            print(f"{label} RETENTION DELETE: {name}")
            if in_backup:
                print(f"  beyond manual_snapshot.retention_count={config.manual_snapshot.retention_count}; "
                      "the backup and send-cache copies stay while the retention rules keep them")
            confirmed = _delete_source_timeshift_snapshot_for_prune(
                config,
                state,
                source_runner,
                source_timeshift_index,
                name,
                require_synced_state=in_backup,
            )
            if progress:
                progress.complete("source", name, confirmed)
            if confirmed:
                legacy_deleted += 1
                cleanup_result.source_timeshift_cleanup_completed += 1
            else:
                legacy_not_deleted.append(name)

    if context is not None:
        _apply_redundant_cache_cleanup(config, state, context, cleanup_result, yes_delete=yes_delete, successful_sync=successful_sync)
        _apply_redundant_destination_cleanup(config, state, context, cleanup_result, yes_delete=yes_delete, successful_sync=successful_sync)
    save_state(config.state_file, state)
    if progress:
        progress.finish()
    if not dry_run:
        # Everything outside the retention rules must be gone after a real
        # prune; whatever is not is reported, so the run cannot look green.
        if not_deleted:
            run_status.held_back(
                f"retention: {len(not_deleted)} date(s) outside the retention rules were not deleted and are kept "
                f"for retry (see RETENTION DELETE above): {', '.join(not_deleted)}"
            )
        if legacy_not_deleted:
            run_status.held_back(
                f"retention: {len(legacy_not_deleted)} app-created source Timeshift snapshot(s) outside the rules "
                f"were not deleted: {', '.join(legacy_not_deleted)}"
            )
        for label, blocked in (("source send-cache", cleanup_result.redundant_cache_blocked_items),
                               ("backup repository", cleanup_result.redundant_destination_blocked_items)):
            if blocked:
                run_status.held_back(
                    f"cleanup: {len(blocked)} untracked {label} date(s) could not be removed: " + "; ".join(blocked)
                )
    cleanup_result.destination_state_deleted = deleted
    cleanup_result.legacy_source_deleted = legacy_deleted
    cleanup_result.remaining_state = len(state.get("snapshots", {}))
    summary = "\n".join(
        [
            "",
            "RETENTION DELETE SUMMARY",
            "========================",
            f"  destination/state candidates: {len(plan.delete) + len(plan.delete_tracked)}",
            f"  completed paired/state items: {deleted}",
            f"  retry paired/state items:     {len(plan.delete) + len(plan.delete_tracked) - deleted}",
            f"  legacy source-only deleted:   {legacy_deleted}",
            f"  remaining in state:{len(state.get('snapshots', {})):>5}",
            "",
        ]
    )
    summary += "\n" + format_prune_cleanup_summaries(cleanup_result) + "\n"
    print(summary)
    logger = get_logger()
    if logger:
        logger.success_text(summary + "\n")
    return cleanup_result


def _apply_redundant_cache_cleanup(config: AppConfig, state: dict, context, result: PruneResult, *, yes_delete: bool, successful_sync: bool = False) -> None:
    """Merge cache-only counters without falsely increasing paired destination/state deletions."""

    from .reconciliation import cleanup_redundant_cache

    extra = cleanup_redundant_cache(config, state, context, dry_run=result.dry_run, yes_delete=yes_delete, successful_sync=successful_sync)
    result.redundant_cache_skip_reason = extra.skipped_reason
    result.redundant_cache_candidates = extra.candidates
    result.redundant_cache_completed = extra.completed
    result.redundant_cache_blocked = len(extra.blocked)
    result.redundant_cache_blocked_items = list(extra.blocked)
    result.cache_delete_candidates += extra.candidates
    result.cache_cleanup_attempted += extra.attempted
    result.cache_cleanup_completed += extra.completed


def _apply_redundant_destination_cleanup(config: AppConfig, state: dict, context, result: PruneResult, *, yes_delete: bool, successful_sync: bool = False) -> None:
    """Merge receiver-only counts without changing paired retention/state deletion totals."""

    from .reconciliation import cleanup_redundant_destination

    extra = cleanup_redundant_destination(config, state, context, dry_run=result.dry_run, yes_delete=yes_delete, successful_sync=successful_sync)
    result.redundant_destination_skip_reason = extra.skipped_reason
    result.redundant_destination_candidates = extra.candidates
    result.redundant_destination_completed = extra.completed
    result.redundant_destination_blocked = len(extra.blocked)
    result.redundant_destination_blocked_items = list(extra.blocked)
    result.destination_cleanup_attempted += extra.attempted
    result.destination_cleanup_completed += extra.completed
