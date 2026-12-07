"""Main destination-pull sync workflow.

The important performance/safety rule in this version is:

* Discovery is fast and only uses Timeshift names plus configured subvolume
  names. It does not run `btrfs subvolume show` for every snapshot unless
  source.verify_subvolumes_at_discovery is enabled.
* Before the first real incremental send for each subvolume name in a run, the
  selected parent is always verified with Btrfs metadata on both sides. Later
  incrementals in the same run reuse that verified chain and only refresh local
  destination metadata after receive.
"""

from __future__ import annotations

from pathlib import Path
from dataclasses import dataclass, field
import time
import os
import tempfile
from . import run_status, timeshift
from .monitor import transfer_reporter, SnapshotProgress, report_phase
from .btrfs_ops import BtrfsOps
from .cache_ops import CacheManager, cache_parent_path, cache_child_path
from .endpoint import CommandEndpoint
from .paths import is_under
from .tree_ops import delete_subvolume_tree
from .planning import ActionKind, plan_snapshot_recovery, plan_sync_queue
from .executor import WorkflowExecutor
from . import preflight, inventory
from .commands import CommandError, stream_pipeline
from .config import AppConfig
from .models import SnapshotMeta, SubvolumeMeta, send_stream_uuid, tags_text
from .source import SourceRunner
from .retention import initial_sync_keep_names
from .transfer_size import (
    TransferSizeError,
    destination_free_bytes,
    estimated_send_stream_size,
    exact_send_stream_size,
    format_bytes,
    parse_size_bytes,
    TransferSizeMeasurement,
)
from .state import (
    latest_synced_before,
    mark_subvolume_synced,
        refresh_state_metadata_and_report,
    remove_snapshot_from_state,
    resolve_destination_path,
    resolve_state_send_path,
    save_state,
    state_send_path_is_app_cache,
    snapshot_is_synced,
)


class SyncError(RuntimeError):
    """Raised for sync safety errors."""


def _local_meta(config: AppConfig, path: str | Path, name: str, required: bool = True) -> SubvolumeMeta | None:
    return BtrfsOps(
        CommandEndpoint.local(), config.destination.sudo, config.destination.btrfs_command
    ).meta(path, name=name, required=required)


def _source_meta(
    config: AppConfig,
    source: SourceRunner,
    path: str | Path,
    name: str,
    required: bool = True,
    *,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    source_cache_index: inventory.BtrfsIndex | None = None,
) -> SubvolumeMeta | None:
    """Return source metadata, preferring bulk indexes over one-off probes."""

    path_text = str(path)
    if source_cache_index is not None and is_under(path_text, config.source.cache_root):
        indexed = source_cache_index.meta(path_text)
        if indexed is not None:
            return indexed
    if source_snapshot_index is not None:
        indexed = source_snapshot_index.meta(path_text)
        if indexed is not None:
            return indexed
    return BtrfsOps(CommandEndpoint.for_source(source), config.source.sudo, config.source.btrfs_command).meta(path, name=name, required=required)


def _human_blank() -> None:
    """Print one blank line to separate human-readable status blocks."""

    print()


def _human_rule(text: str = "----") -> None:
    """Print a visual separator with blank lines around it."""

    print()
    print(text)
    print()


def _transfer_size_preflight(
    config: AppConfig,
    source_btrfs: BtrfsOps,
    destination_btrfs: BtrfsOps,
    *,
    snapshot_name: str,
    subvolume_name: str,
    current_path: str,
    parent_path: str | None,
) -> TransferSizeMeasurement | None:
    """Measure one planned send and refuse it when Btrfs free space is too small.

    Return the measurement so exact mode can also provide a truthful transfer
    byte count when mbuffer is disabled or suppresses its final summary.
    """

    if not config.stream.transfer_size_check:
        return None

    mode = config.stream.transfer_size_mode
    print()
    print("TRANSFER SIZE PREFLIGHT")
    print(f"  snapshot:     {snapshot_name}/{subvolume_name}")
    print(f"  send type:    {'incremental' if parent_path else 'full'}")
    if parent_path:
        print(f"  parent:       {parent_path}")
    print(f"  mode:         {mode}")

    try:
        if mode == "exact":
            print("  calculating:  real Btrfs send stream on source endpoint (stream is counted and discarded there)")
            measurement = exact_send_stream_size(
                source_btrfs,
                current_path,
                parent_path=parent_path,
                compressed_data=config.source.send_compressed_data,
                proto=config.source.send_proto,
            )
        else:
            print("  calculating:  fast parent-specific Btrfs metadata-only send estimate (file payload is not read)")
            measurement = estimated_send_stream_size(
                source_btrfs,
                current_path,
                parent_path=parent_path,
                compressed_data=config.source.send_compressed_data,
                proto=config.source.send_proto,
            )
        free_bytes = destination_free_bytes(destination_btrfs, config.destination.target_root)
        margin_bytes = parse_size_bytes(config.stream.transfer_size_safety_margin)
    except (TransferSizeError, ValueError) as exc:
        raise SyncError(
            f"Transfer-size preflight failed for {snapshot_name}/{subvolume_name}: {exc}"
        ) from exc

    required_bytes = measurement.size_bytes + margin_bytes
    print(f"  send size:    {format_bytes(measurement.size_bytes)}")
    print(f"  basis:        {measurement.basis}")
    print(f"  safety margin: {format_bytes(margin_bytes)}")
    print(f"  required:     {format_bytes(required_bytes)}")
    print(f"  Btrfs free:   {format_bytes(free_bytes)}")

    if mode == "estimate":
        print(
            "  warning:      estimate mode totals logical changed extents from a metadata-only send; "
            "compression/final allocation can differ, so the safety margin still matters"
        )

    if free_bytes < required_bytes:
        shortfall = required_bytes - free_bytes
        raise SyncError(
            "Transfer-size safety check refused the send before creating the destination snapshot.\n\n"
            f"Snapshot: {snapshot_name}/{subvolume_name}\n"
            f"Mode: {mode}\n"
            f"Calculated send size: {format_bytes(measurement.size_bytes)}\n"
            f"Configured safety margin: {format_bytes(margin_bytes)}\n"
            f"Required Btrfs free space: {format_bytes(required_bytes)}\n"
            f"Current Btrfs Free (estimated): {format_bytes(free_bytes)}\n"
            f"Shortfall: {format_bytes(shortfall)}\n\n"
            "Free space may still change between this read-only preflight and btrfs receive, and send-stream "
            "bytes are not guaranteed to equal final physical allocation. Increase destination free space or "
            "the safety margin as appropriate before retrying."
        )

    print("  result:       OK")
    return measurement



def _record_sync_event(
    events: list[dict],
    *,
    mode: str,
    snapshot: SnapshotMeta,
    subvolume_name: str,
    source_path: str,
    destination_path: Path,
    parent_name: str | None,
    parent_send_path: str | None,
    status: str,
    transferred_bytes: int | None = None,
    transferred_bytes_source: str | None = None,
) -> None:
    """Add one planned or completed transfer to the run summary."""

    events.append(
        {
            "mode": mode,
            "snapshot": snapshot.name,
            "tags": tags_text(snapshot.tags),
            "subvolume": subvolume_name,
            "source": source_path,
            "destination": str(destination_path),
            "parent": parent_name or "-",
            "parent_source": parent_send_path or "-",
            "status": status,
            "transferred_bytes": transferred_bytes,
            "transferred_bytes_source": transferred_bytes_source,
        }
    )


@dataclass(slots=True)
class SyncRunSummary:
    """Completed sync statistics retained until the final end-of-run report."""

    transferred: int
    events: list[dict]
    dry_run: bool
    skipped_by_floor: int
    already_synced: int
    snapshot_progress: dict | None = None
    clock_skew_skipped: list[str] = field(default_factory=list)


def format_duration(seconds: float) -> str:
    """Format a monotonic elapsed duration as human-readable wall time."""

    total_seconds = max(0, int(round(seconds)))
    days, remainder = divmod(total_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    if days:
        return f"{days}d {hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_transferred_snapshots(summary: SyncRunSummary) -> str:
    """Return the transfer list that must be third-from-last in sync output."""

    events = summary.events
    heading = "PLANNED SNAPSHOT TRANSFERS" if summary.dry_run else "TRANSFERRED SNAPSHOTS"
    rule = "=" * len(heading)
    if summary.dry_run:
        description = "The snapshot/subvolume payloads below would be transferred by this dry-run."
    else:
        description = "These are the snapshot/subvolume payloads transferred successfully during this sync run."
    lines = [heading, rule, description]

    if not events:
        lines += ["", "  none"]
        return "\n".join(lines)

    for event in events:
        action = "FULL" if event["mode"] == "full" else "INCREMENTAL"
        if summary.dry_run:
            action = "WOULD " + action
        lines.append("")
        lines.append(f"  [{action}] {event['snapshot']}  subvol={event['subvolume']}  tags={event['tags']}")
        lines.append(f"      parent:      {event['parent']}")
        if event["parent_source"] != "-":
            lines.append(f"      parent path: {event['parent_source']}")
        lines.append(f"      source:      {event['source']}")
        lines.append(f"      destination: {event['destination']}")
    return "\n".join(lines)


def format_transferred_bytes_total(value: int) -> str:
    """Format an actual successful-transfer total as MB, GB, or TB.

    The summary uses decimal display units because it describes transferred
    bytes rather than filesystem allocation. Small non-zero transfers below
    one megabyte are still shown as MB so the field has a stable unit family.
    """

    value = max(0, int(value))
    if value >= 1_000_000_000_000:
        return f"{value / 1_000_000_000_000:.2f} TB"
    if value >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f} GB"
    return f"{value / 1_000_000:.2f} MB"


def _summary_transferred_bytes(summary: SyncRunSummary) -> tuple[int, int, int]:
    """Return known bytes, known transfer count, and unknown transfer count."""

    completed = [event for event in summary.events if event.get("status") == "synced"]
    known = [event for event in completed if isinstance(event.get("transferred_bytes"), int)]
    total = sum(int(event["transferred_bytes"]) for event in known)
    return total, len(known), len(completed) - len(known)


def format_sync_summary(summary: SyncRunSummary, *, elapsed_seconds: float | None = None) -> str:
    """Return the compact sync summary that is second-from-last in sync output."""

    events = summary.events
    full_count = sum(1 for event in events if event.get("mode") == "full")
    incremental_count = sum(1 for event in events if event.get("mode") == "incremental")
    mode_text = "dry-run plan" if summary.dry_run else "completed transfers"
    lines = [
        "SYNC SUMMARY",
        "============",
        f"  mode:              {mode_text}",
        f"  full syncs:        {full_count}",
        f"  incremental syncs: {incremental_count}",
        f"  total listed:      {len(events)}",
        f"  already synced:    {summary.already_synced}",
        f"  skipped by floor:  {summary.skipped_by_floor}",
        f"  transferred:       {summary.transferred}",
    ]
    if summary.clock_skew_skipped:
        lines.append(f"  NOT backed up:     {len(summary.clock_skew_skipped)} newer snapshot(s) below the floor (source clock skew)")
    if summary.snapshot_progress is not None:
        progress = summary.snapshot_progress
        if summary.dry_run:
            lines.append(f"  planned snapshots: {progress['total_snapshots']}")
        else:
            lines.append(f"  snapshot progress: {progress['progress']}")
        lines.append(f"  snapshot skipped:  {progress['skipped_snapshots']} (source unavailable)")
        lines.append("  count basis:       snapshot dates; transferred/full/incremental above count payloads")
    known_bytes, known_count, unknown_count = _summary_transferred_bytes(summary)
    if summary.dry_run:
        lines.append("  total transferred: 0.00 MB (dry-run; no data transferred)")
    elif summary.transferred == 0:
        lines.append("  total transferred: 0.00 MB")
    elif unknown_count == 0 and known_count == summary.transferred:
        lines.append(f"  total transferred: {format_transferred_bytes_total(known_bytes)}")
    else:
        lines.append(
            "  total transferred: unavailable "
            f"(actual byte count missing for {unknown_count} of {summary.transferred} transfer(s); "
            "enable mbuffer or exact transfer-size checking)"
        )
    if elapsed_seconds is not None:
        lines.append(f"  total backup time: {format_duration(elapsed_seconds)}")
    return "\n".join(lines)

def prepare_destination(config: AppConfig) -> None:
    """Create/validate destination helper folders before writes.

    The destination target root itself is handled by sync path preflight. Helper
    The managed ``snapshots/`` hierarchy is required to be a Btrfs subvolume.
    State/lock and optional log helper paths may be ordinary directories or
    Btrfs subvolumes.
    """

    root = config.destination.target_root
    if not root.exists():
        raise SyncError(f"Destination target_root was not created by preflight: {root}")
    if not root.is_dir():
        raise SyncError(f"Destination target_root exists but is not a directory: {root}")
    try:
        preflight.prepare_destination_helper_paths(config, dry_run=False)
    except preflight.PathPreflightError as exc:
        raise SyncError(str(exc)) from exc


def list_source_snapshots(
    config: AppConfig,
    source: SourceRunner,
    *,
    include_btrfs_info: bool = True,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    timeshift_output: str | None = None,
) -> list[SnapshotMeta]:
    """Discover source Timeshift snapshots."""

    return timeshift.list_source_snapshots(
        source,
        snapshot_root=config.source.snapshot_root,
        subvolumes=config.source.subvolumes,
        sudo=config.source.sudo,
        timeshift_command=config.source.timeshift_command,
        btrfs_command=config.source.btrfs_command,
        include_btrfs_info=include_btrfs_info,
        btrfs_index=source_snapshot_index,
        timeshift_output=timeshift_output,
    )


def source_snapshot_index(snapshots) -> dict[str, SnapshotMeta]:
    return {snap.name: snap for snap in snapshots if snap.subvolumes}


def _snapshots_from_source_inventory(
    config: AppConfig,
    source: SourceRunner,
    inventory: inventory.SourceInventory,
) -> dict[str, SnapshotMeta]:
    """Build Timeshift snapshot objects from one coherent source inventory."""

    return source_snapshot_index(
        list_source_snapshots(
            config,
            source,
            include_btrfs_info=config.source.verify_subvolumes_at_discovery,
            source_snapshot_index=inventory.snapshot_index,
            timeshift_output=inventory.timeshift_output,
        )
    )


def _required_pipeline_source_changes(
    before: inventory.SourceInventory,
    after: inventory.SourceInventory,
    *,
    current_path: str,
    parent_path: str | None,
    additional_paths: tuple[tuple[str, str | None], ...] = (),
) -> list[str]:
    """Return identity changes to source paths required by current work.

    Unrelated Timeshift churn is not enough to reinterpret a network, mbuffer,
    cache-creation, or destination failure as a source-change retry. Automatic
    continuation is allowed only when a path required by the failed operation
    disappeared or changed Btrfs UUID between coherent inventory generations.
    """

    changes: list[str] = []
    required_paths = (
        ("current send path", current_path),
        ("incremental parent path", parent_path),
        *additional_paths,
    )
    seen: set[str] = set()
    for label, path in required_paths:
        if not path or path in seen:
            continue
        seen.add(path)
        old_meta = before.meta(path)
        new_meta = after.meta(path)
        if old_meta is not None and new_meta is None:
            changes.append(f"{label} disappeared: {path}")
            continue
        if old_meta is not None and new_meta is not None and old_meta.uuid and new_meta.uuid != old_meta.uuid:
            changes.append(
                f"{label} UUID changed: {path}: {old_meta.uuid} -> {new_meta.uuid or '-'}"
            )
    return changes



_DESTINATION_RECEIVE_FATAL_PATTERNS: tuple[tuple[str, str], ...] = (
    ("no space left on device", "destination reported no allocatable space (ENOSPC)"),
    ("disk quota exceeded", "destination reported a disk/quota limit"),
    ("read-only file system", "destination filesystem is read-only"),
)


def _terminal_destination_receive_failure_reason(exc: CommandError) -> str | None:
    """Return a clear destination-side reason that must not be source-retried.

    A failed Btrfs receive can make the upstream sender and mbuffer fail with
    broken-pipe errors.  Those secondary failures must not cause the sync loop
    to reinterpret a definitive local storage error as source churn.
    """

    receive_rc = exc.stage_returncodes.get("receive")
    receive_stderr = exc.stage_stderr.get("receive", "")
    if receive_rc in (None, 0):
        return None
    lowered = receive_stderr.lower()
    for needle, reason in _DESTINATION_RECEIVE_FATAL_PATTERNS:
        if needle in lowered:
            return reason
    return None


def _revalidate_missing_required_pipeline_paths(
    config: AppConfig,
    source: SourceRunner,
    before: inventory.SourceInventory,
    after: inventory.SourceInventory,
    *,
    current_path: str,
    parent_path: str | None,
    additional_paths: tuple[tuple[str, str | None], ...] = (),
) -> list[str]:
    """Exact-probe required source paths omitted by the refreshed bulk index.

    Source-change recovery is destructive to the app-owned cache/destination
    version, so a bulk-index omission alone is not enough to declare a required
    send path gone.  On a failed pipeline only, exact ``btrfs subvolume show``
    probes revalidate paths that existed before the send but are absent from the
    refreshed combined inventory.  Confirmed paths are put back into that
    inventory before the normal identity comparison runs.
    """

    notes: list[str] = []
    required_paths = (
        ("current send path", current_path),
        ("incremental parent path", parent_path),
        *additional_paths,
    )
    seen: set[str] = set()
    ops = BtrfsOps(
        CommandEndpoint.for_source(source),
        config.source.sudo,
        config.source.btrfs_command,
    )
    for label, path in required_paths:
        if not path or path in seen:
            continue
        seen.add(path)
        old_meta = before.meta(path)
        if old_meta is None or after.meta(path) is not None:
            continue

        target_index = (
            after.cache_index
            if after.cache_index is not None and is_under(path, config.source.cache_root)
            else after.snapshot_index
        )
        exact = inventory.refresh_path(
            target_index,
            ops,
            path,
            name=Path(path).name,
        )
        if exact is None:
            notes.append(f"{label}: exact Btrfs probe confirms absent: {path}")
            continue
        if old_meta.uuid and exact.uuid == old_meta.uuid:
            notes.append(
                f"{label}: bulk inventory omitted path, but exact Btrfs probe confirms the same UUID still exists: "
                f"{path} ({exact.uuid})"
            )
        elif old_meta.uuid:
            notes.append(
                f"{label}: exact Btrfs probe found a different UUID: {path}: "
                f"{old_meta.uuid} -> {exact.uuid or '-'}"
            )
        else:
            notes.append(f"{label}: exact Btrfs probe confirms path still exists: {path}")
    return notes

def confirm_source_identity_before_manual_snapshot(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta] | None = None,
    load_source_index=None,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> tuple[str | None, str]:
    """Print and enforce the shared manual-snapshot source identity guard."""

    print("MANUAL SNAPSHOT SOURCE IDENTITY CHECK")
    if not _destination_has_existing_snapshots(config):
        print("  destination: no existing snapshots found")
        print("  first full seed is allowed; later snapshots in the same run become incremental")
        return None, "empty destination; first full seed allowed"

    print("  destination: existing snapshots found")
    print("  checking existing source Timeshift list against state.json UUID history")
    if source_by_name is None:
        if load_source_index is None:
            raise SyncError("Internal error: source Timeshift index is required for manual snapshot identity check")
        source_by_name = load_source_index()

    confirmed_name, reason = _find_confirmed_sync_floor(
        config,
        source,
        state,
        source_by_name,
        source_cache_index=source_cache_index,
        source_snapshot_index=source_snapshot_index,
        destination_index=destination_index,
    )
    if not confirmed_name:
        raise SyncError(
            "Refusing to create manual Timeshift snapshot.\n\n"
            "Source and destination do not match in any UUID-confirmed snapshot. "
            "The configured source could not be matched to any already received "
            "snapshot in state.json.\n"
            "This may be the wrong mounted OS, wrong snapshot_root, wrong source host, "
            "or a backup target from another source.\n"
            f"Reason: {reason}\n\n"
            "Use an empty/separate target_root for a new full backup, or repair "
            "state/cache so a matching source/destination parent can be proven."
        )
    print(f"  confirmed source anchor: {confirmed_name}")
    print(f"  reason: {reason}")
    return confirmed_name, reason



def _is_app_manual_snapshot(snapshot: SnapshotMeta, marker: str) -> bool:
    """Return True for source Timeshift O snapshots created by this app.

    The app cannot rely on state.json for interrupted runs, because an on-demand
    snapshot may have been created before any destination receive completed. The
    source Timeshift list still contains the comment/tag, so this source-side
    check lets the next run notice older pending app-created snapshots and keep
    them in the normal oldest-to-newest send order.
    """

    marker_text = (marker or "").strip().lower()
    if not marker_text:
        return False
    return "O" in snapshot.tags and marker_text in str(snapshot.comment or "").lower()


def _pending_app_manual_snapshots(
    config: AppConfig,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
) -> list[SnapshotMeta]:
    """Return app-created on-demand snapshots that still need syncing.

    This protects interrupted retry behavior. If a previous run created an
    automatic Timeshift on-demand snapshot and then failed before completing the
    send/receive, the next run should still process that existing source
    snapshot in normal oldest-to-newest order. It must not suppress creation of
    a fresh on-demand snapshot, because the previous one may be old.
    """

    pending: list[SnapshotMeta] = []
    for snapshot in source_by_name.values():
        if not _is_app_manual_snapshot(snapshot, config.manual_snapshot.marker):
            continue
        expected = [name for name in config.source.subvolumes if name in snapshot.subvolumes]
        if not expected:
            continue
        if not snapshot_is_synced(state, snapshot.name, expected):
            pending.append(snapshot)
    return _snapshots_in_sync_order(pending)

def _maybe_create_manual_snapshot(
    config: AppConfig,
    source: SourceRunner,
    *,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    dry_run: bool,
    only_snapshot: str | None,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> bool:
    """Optionally create a source Timeshift tag O snapshot before sync.

    This function only creates the source-side Timeshift snapshot. It never
    sends it directly and never turns it into a special targeted sync. After a
    real creation the caller must re-read ``timeshift --list``; the newly
    created snapshot is then handled by the normal oldest-to-newest sync loop,
    exactly like any other Timeshift snapshot.

    For safety, the source list is read before this function is called. If the
    destination already contains snapshots, the app walks state.json
    newest-to-oldest and requires a UUID-confirmed match between the configured
    source and an already received destination snapshot before it asks Timeshift
    to create a new snapshot. If the destination is empty, the first full seed
    is allowed.

    Returns True only when a real source snapshot was created and the caller
    should read `timeshift --list` again.
    """

    manual = config.manual_snapshot
    if not manual.enabled:
        return False
    if only_snapshot:
        print("Manual snapshot creation: skipped because --snapshot was specified.")
        _human_rule("----")
        return False

    pending_manual = _pending_app_manual_snapshots(config, state, source_by_name)
    if pending_manual:
        _human_blank()
        print("PENDING APP ON-DEMAND SNAPSHOT(S)")
        print(f"  existing pending: {', '.join(snapshot.name for snapshot in pending_manual)}")
        print("  recovery:         they remain in the normal oldest-to-newest sync order")
        print("  create policy:    still create a fresh on-demand snapshot for this run")
        print("  reason:           the previous app-created on-demand snapshot may be old after an interrupted run")
        _human_rule("----")

    _human_blank()
    confirm_source_identity_before_manual_snapshot(
        config,
        source,
        state,
        source_by_name,
        source_cache_index=source_cache_index,
        source_snapshot_index=source_snapshot_index,
        destination_index=destination_index,
    )
    _human_rule("----")

    _human_blank()
    print("MANUAL SNAPSHOT CREATE")
    print(f"  tag:     O (Timeshift default; --tags O is intentionally omitted)")
    print(f"  comment: {manual.comment}")

    if manual.marker and manual.marker.lower() not in manual.comment.lower():
        print()
        print(f"WARNING: manual_snapshot.comment does not contain marker {manual.marker!r};")
        print("         marker-based retention may not recognize this snapshot later.")

    if dry_run:
        print()
        print("Dry-run: would run source Timeshift --create --scripted --comments ...")
        _human_rule("----")
        return False

    timeshift.create_source_manual_snapshot(
        source,
        sudo=config.source.sudo,
        timeshift_command=config.source.timeshift_command,
        comment=manual.comment,
    )
    print()
    print("Requested source Timeshift on-demand snapshot. Reading source list after creation.")
    _human_rule("----")
    return True


# After `timeshift --create` reports success, its new snapshot must be listed.
# Each check re-reads the source inventory (waiting while Timeshift is busy).
MANUAL_SNAPSHOT_VERIFY_CHECKS = 4
MANUAL_SNAPSHOT_VERIFY_WAIT_SECONDS = 30


def _new_manual_snapshot_names(config: AppConfig, source_by_name: dict[str, SnapshotMeta], before: set[str]) -> list[str]:
    """New snapshots since the create that carry tag O and the app's comment text.

    The app marker identifies the snapshot when the configured comment
    contains it; otherwise the configured comment itself does.
    """

    comment = (config.manual_snapshot.comment or "").lower().strip()
    marker = (config.manual_snapshot.marker or "").lower().strip()
    expected = marker if marker and marker in comment else comment
    names = []
    for name in sorted(set(source_by_name) - before):
        snapshot = source_by_name[name]
        if "O" not in snapshot.tags:
            continue
        if expected and expected not in (snapshot.comment or "").lower():
            continue
        names.append(name)
    return names


def _snapshots_in_sync_order(snapshots) -> list[SnapshotMeta]:
    """Return source snapshots oldest-to-newest for Btrfs send."""

    return sorted(snapshots, key=lambda s: s.sort_key())


def _select_initial_sync_snapshots(
    config: AppConfig,
    source_by_name: dict[str, SnapshotMeta],
    *,
    state: dict | None = None,
) -> list[SnapshotMeta]:
    """Select retained snapshots for any sync, plus completed metadata refreshes.

    The historical helper name is retained for callers. Existing destinations
    use the same retention selection as full seeds, avoiding transfers of old
    hourlies that pruning would immediately remove. Completed copies still get
    current Timeshift tags/comments/info.json before retention is applied.
    """

    keep_names = initial_sync_keep_names(config, source_by_name.values())
    refresh_names = {
        name for name in source_by_name
        if state is not None
        and snapshot_is_synced(state, name, config.source.subvolumes)
        and _snapshot_destination_paths_exist(config, name, config.source.subvolumes)
    }
    selected = [source_by_name[name] for name in sorted(keep_names | refresh_names) if name in source_by_name]
    skipped = len(source_by_name) - len(selected)
    _human_blank()
    print("SYNC RETENTION SELECTION")
    print(f"  source snapshots:  {len(source_by_name)}")
    print(f"  selected by rules: {len(keep_names)}")
    print(f"  metadata refresh:  {len(refresh_names - keep_names)}")
    print(f"  skipped by rules:  {skipped}")
    if selected:
        print(f"  first selected:    {selected[0].name}")
        print(f"  newest selected:   {selected[-1].name}")
    print("  sending order:     oldest selected to newest selected")
    print("  reason:            transfer retained snapshots; refresh metadata for existing completed copies")
    _human_rule("----")
    return selected

def print_snapshot_table(snapshots: list[SnapshotMeta]) -> None:
    """Print source snapshots in table form."""

    if not snapshots:
        print("No source snapshots found.")
        return
    print(f"{'SNAPSHOT':<22} {'TAGS':<8} {'SUBVOLUMES':<20} COMMENT")
    for snap in snapshots:
        print(f"{snap.name:<22} {''.join(snap.tags) or '-':<8} {','.join(snap.subvolumes.keys()) or '-':<20} {snap.comment or ''}")


def _dest_subvolume_path(config: AppConfig, snapshot_name: str, subvolume_name: str) -> Path:
    """Return the final local path for one received subvolume.

    Example:
      <target_root>/snapshots/2026-06-22_18-00-01/@
    """

    return config.destination.target_root / "snapshots" / snapshot_name / subvolume_name


def _target_snapshot_dir(config: AppConfig, snapshot_name: str) -> Path:
    """Return the managed destination date subvolume passed to `btrfs receive`.

    ``btrfs receive <date-subvolume>`` creates the incoming ``@`` or
    ``@home`` child subvolume inside this app-owned Btrfs container.
    """

    return config.destination.target_root / "snapshots" / snapshot_name


def _destination_info_json_path(config: AppConfig, snapshot_name: str) -> Path:
    """Return the destination Timeshift control-file path for one snapshot."""

    return _target_snapshot_dir(config, snapshot_name) / "info.json"


def _ensure_destination_snapshot_subvolume(
    config: AppConfig,
    snapshot_name: str,
    destination_index: inventory.BtrfsIndex | None,
) -> Path:
    """Create or validate one managed destination date subvolume.

    Every managed ``snapshots/<date>`` path is a Btrfs subvolume.
    Ordinary date directories are refused because managed date paths must have
    Btrfs subvolume identity and Btrfs-only cleanup semantics.
    """

    snapshot_dir = _target_snapshot_dir(config, snapshot_name)
    if snapshot_dir.is_symlink():
        raise SyncError(f"Refusing symlinked destination snapshot date path: {snapshot_dir}")
    if snapshot_dir.exists():
        indexed = destination_index.meta(snapshot_dir) if destination_index is not None else None
        if indexed:
            return snapshot_dir
        meta = inventory.refresh_path(
            destination_index, BtrfsOps(CommandEndpoint.local(), config.destination.sudo, config.destination.btrfs_command), snapshot_dir, name=snapshot_dir.name
        )
        if not meta:
            raise SyncError(
                "Unsupported destination layout: snapshot date path is an ordinary directory, "
                "not a Btrfs subvolume. Move or remove it manually before retrying; automatic "
                "conversion and ordinary recursive deletion are disabled:\n"
                f"  {snapshot_dir}"
            )
        return snapshot_dir

    parent = snapshot_dir.parent
    if not parent.exists() or not parent.is_dir():
        raise SyncError(f"Destination snapshots parent is unavailable: {parent}")
    try:
        BtrfsOps(CommandEndpoint.local(), config.destination.sudo, config.destination.btrfs_command).create(snapshot_dir)
    except Exception as exc:
        raise SyncError(f"Could not create destination snapshot date Btrfs subvolume {snapshot_dir}: {exc}") from exc
    meta = inventory.refresh_path(
        destination_index,
        BtrfsOps(CommandEndpoint.local(), config.destination.sudo, config.destination.btrfs_command),
        snapshot_dir,
        name=snapshot_dir.name,
    )
    if not meta:
        raise SyncError(f"Destination date path was created but is not a Btrfs subvolume: {snapshot_dir}")
    print(f"  destination date subvolume: created {snapshot_dir}")
    return snapshot_dir


def _validate_destination_snapshot_layout(
    config: AppConfig,
    destination_index: inventory.BtrfsIndex,
) -> None:
    """Refuse ordinary/symlinked date entries after exact Btrfs verification.

    The bulk index is an optimization, not the authority for destructive layout
    classification. Mounted-subvolume path prefixes can vary between systems, so
    any direct date entry missed by the bulk list is probed with exact
    ``btrfs subvolume show`` before it can be called an ordinary directory.
    """

    snapshots_root = config.destination.target_root / "snapshots"
    if not snapshots_root.exists():
        return
    try:
        entries = list(snapshots_root.iterdir())
    except OSError as exc:
        raise SyncError(f"Could not inspect destination snapshots root {snapshots_root}: {exc}") from exc

    ops = BtrfsOps(
        CommandEndpoint.local(),
        config.destination.sudo,
        config.destination.btrfs_command,
    )
    invalid: list[str] = []
    exact_recovered = 0
    for entry in entries:
        if entry.is_symlink() or not entry.is_dir():
            invalid.append(str(entry))
            continue
        if destination_index.contains(entry):
            continue
        meta = inventory.refresh_path(
            destination_index,
            ops,
            entry,
            name=entry.name,
        )
        if meta is None:
            invalid.append(str(entry))
        else:
            exact_recovered += 1

    if exact_recovered:
        print(
            "Destination inventory fallback: exact Btrfs verification recovered "
            f"{exact_recovered} date subvolume(s) missed by the bulk path mapping."
        )
        _human_rule("----")
    if invalid:
        raise SyncError(
            "Unsupported destination layout detected. Every entry directly below destination "
            "snapshots/ must be a Btrfs date subvolume. Each unindexed directory was checked with "
            "an exact btrfs subvolume show probe before rejection. Ordinary date folders/files and "
            "symlinks are outside the managed layout and are not deleted automatically. Inspect and "
            "move/remove them manually:\n  "
            + "\n  ".join(sorted(invalid))
        )


def _atomic_write_snapshot_info_json(path: Path, content: str) -> None:
    """Atomically write one captured Timeshift ``info.json`` file.

    The temporary file is created in the destination snapshot directory so the
    final ``os.replace`` stays on the same filesystem. A failed write therefore
    leaves either the previous complete file or no file, never a partial JSON
    document under the final name.
    """

    if not path.parent.exists():
        raise OSError(f"destination snapshot date subvolume is missing: {path.parent}")
    fd, tmp_name = tempfile.mkstemp(prefix=".info.json.", suffix=".tmp", dir=str(path.parent))
    raw_fd_open = True
    try:
        os.fchmod(fd, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            raw_fd_open = False
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    finally:
        if raw_fd_open:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def _require_snapshot_info_json(
    inventory: inventory.SourceInventory,
    snapshot_name: str,
) -> str:
    """Return captured control-file content or raise a precise sync error."""

    if snapshot_name in inventory.snapshot_info_json:
        return inventory.snapshot_info_json[snapshot_name]
    reason = inventory.snapshot_info_errors.get(snapshot_name, "info.json was not captured")
    source_user_name = inventory.source_user_name or "unknown"
    source_user_uid = str(inventory.source_user_uid) if inventory.source_user_uid is not None else "unknown"
    account_role = (
        "remote SSH source account used by this destination"
        if inventory.snapshot_index.location == "remote"
        else "local source process account"
    )
    raise SyncError(
        "Timeshift snapshot metadata could not be copied. The app refuses to complete "
        "this snapshot without its shared control file:\n"
        f"  snapshot: {snapshot_name}\n"
        f"  source:   {inventory.snapshot_index.root}/{snapshot_name}/info.json\n"
        f"  reason:   {reason}\n"
        f"  {account_role}: {source_user_name} (uid {source_user_uid})\n\n"
        "The source inventory reads info.json with ordinary non-sudo cat permissions "
        "inside the same combined source request used for Timeshift and Btrfs discovery.\n"
        "The source Timeshift-Btrfs filesystem must be mounted at a path this account "
        "can traverse and read. The account needs execute/search permission on every "
        "parent directory and read permission on info.json. A privileged administrator "
        "can create a stable mount in /etc/fstab and grant this user access by ownership, "
        "normal mode bits, or a narrow POSIX ACL. For Btrfs, use filesystem permissions "
        "or ACLs rather than assuming uid=/gid= mount options will change ownership."
    )


def _sync_snapshot_info_json(
    config: AppConfig,
    inventory: inventory.SourceInventory,
    snapshot_name: str,
    *,
    dry_run: bool,
) -> bool:
    """Create or refresh destination ``info.json`` for one complete snapshot.

    One Timeshift snapshot date has one shared control file beside its ``@`` and
    optional ``@home`` subvolumes. The helper is therefore called once only
    after all subvolumes configured for that date are present and marked synced.
    It also backfills or refreshes the file for already-complete snapshots.
    """

    content = _require_snapshot_info_json(inventory, snapshot_name)
    destination = _destination_info_json_path(config, snapshot_name)
    if destination.is_symlink():
        raise SyncError(f"Refusing to read or replace symlinked destination info.json: {destination}")
    existing: str | None = None
    if destination.exists():
        try:
            existing = destination.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise SyncError(f"Could not read existing destination info.json {destination}: {exc}") from exc
    if existing == content:
        return False
    if dry_run:
        action = "update" if destination.exists() else "create"
        print(f"  info.json: would {action} {destination}")
        return True
    try:
        _atomic_write_snapshot_info_json(destination, content)
    except OSError as exc:
        raise SyncError(f"Could not write destination info.json {destination}: {exc}") from exc
    action = "updated" if existing is not None else "created"
    print(f"  info.json: {action} {destination}")
    return True


def _destination_has_existing_snapshots(config: AppConfig) -> bool:
    """Return true only when a date directory contains a configured payload subvolume.

    The helper directory itself is not backup content. Counting only ``@``,
    ``@home``, or other configured payload names ensures an empty prepared
    destination still starts with a full send.
    """

    snapshots_root = config.destination.target_root / "snapshots"
    if not snapshots_root.exists():
        return False
    for child in snapshots_root.iterdir():
        if not child.is_dir():
            continue
        for subvol_name in config.source.subvolumes:
            if (child / subvol_name).exists():
                return True
    return False



def _snapshot_destination_paths_exist(config: AppConfig, snapshot_name: str, subvolume_names: list[str]) -> bool:
    """Return True only when every expected destination subvolume path exists."""

    return all(_dest_subvolume_path(config, snapshot_name, name).exists() for name in subvolume_names)

def _preview_send_path(config: AppConfig, snapshot_name: str, subvolume: SubvolumeMeta) -> str:
    """Return the send path that would be used, without creating cache snapshots.

    Dry-run uses this so it can show paths without changing source or
    destination.
    """

    if subvolume.readonly is True:
        return subvolume.path
    if config.source.cache_root:
        return cache_child_path(config.source.cache_root, snapshot_name, subvolume.name)
    return "<no-cache-root-configured>"


def _send_path_kind_text(config: AppConfig, send_path: str, original_path: str) -> str:
    """Return human text explaining who owns the selected send path."""

    if Path(send_path) == Path(original_path):
        return "Timeshift original read-only snapshot; protected from app prune"
    if is_under(send_path, config.source.cache_root):
        return "app-created source send-cache snapshot; prune may delete with paired retention"
    return "external read-only send path; protected from app prune"


def _ensure_source_send_path(
    config: AppConfig,
    source: SourceRunner,
    snapshot_name: str,
    subvolume: SubvolumeMeta,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
) -> str:
    """Resolve one real send path through the shared cache operation."""

    manager = CacheManager(
        BtrfsOps(
            CommandEndpoint.for_source(source),
            config.source.sudo,
            config.source.btrfs_command,
        ),
        cache_root=config.source.cache_root,
        create_enabled=config.source.create_readonly_cache,
    )
    return manager.ensure_send_snapshot(
        original_path=subvolume.path,
        snapshot_name=snapshot_name,
        subvolume_name=subvolume.name,
        cache_index=source_cache_index,
        original_index=source_snapshot_index,
    ).path

# A receive that cannot be proven is cleaned up and sent once more in the same
# run; a second unproven receive of the same payload stops the run.
RECEIVE_VERIFY_ATTEMPTS = 2


def _read_meta_with_one_retry(read, *, label: str) -> tuple[SubvolumeMeta | None, str | None]:
    """Run one metadata read, retrying once after an error; return (meta, error).

    ``meta`` None with ``error`` None means the read worked and found nothing.
    """

    error: str | None = None
    for attempt in (1, 2):
        try:
            return read(), None
        except Exception as exc:
            error = f"{label} could not be read: {exc}"
            if attempt == 1:
                print(f"  {label}: read failed ({exc}); retrying once")
    return None, error


def _received_payload_problem(
    received_meta: SubvolumeMeta | None, send_meta: SubvolumeMeta | None, *, send_error: str | None = None,
) -> str | None:
    """Return why a just-received payload is not proven complete, or None when it is.

    A finished ``btrfs receive`` leaves a read-only subvolume whose Received UUID
    equals the send stream identity. Exit codes alone are not proof, and an
    unreadable send side is not proof either: without its UUID the comparison
    cannot run, so the payload is not verified.
    """

    if received_meta is None:
        return "received subvolume is missing or its Btrfs metadata could not be read"
    if received_meta.readonly is not True:
        return "received subvolume is not read-only (receive did not finish)"
    if not received_meta.received_uuid:
        return "received subvolume has no Received UUID"
    if send_meta is None:
        return send_error or "send-side subvolume metadata could not be read, so the Received UUID cannot be compared"
    expected = send_stream_uuid(send_meta)
    if not expected:
        return "send-side subvolume has no readable UUID, so the Received UUID cannot be compared"
    if received_meta.received_uuid != expected:
        return f"Received UUID {received_meta.received_uuid} does not match send stream UUID {expected}"
    return None


def _cleanup_incomplete_destination_receive(
    config: AppConfig,
    dest_path: Path,
    subvolume_name: str,
    destination_index: inventory.BtrfsIndex | None = None,
) -> None:
    """Delete one exact incomplete destination Btrfs child before retrying."""

    if not dest_path.exists():
        return
    if not config.destination.cleanup_incomplete_receive:
        raise SyncError(f"Destination path already exists but is not recorded as synced: {dest_path}")
    ops = BtrfsOps(
        CommandEndpoint.local("destination"),
        config.destination.sudo,
        config.destination.btrfs_command,
    )
    if ops.meta(dest_path, name=subvolume_name, required=False) is None:
        raise SyncError(
            "Destination path exists but is not a Btrfs subvolume. Ordinary cleanup is disabled:\n"
            f"  {dest_path}"
        )
    print(f"LOCAL INCOMPLETE BTRFS DELETE: {dest_path}")
    ops.delete(dest_path)
    if destination_index is not None:
        destination_index.remove_tree(dest_path)
    print("  incomplete destination Btrfs subvolume removed")



def _cleanup_source_cache_snapshot_version(
    config: AppConfig,
    source: SourceRunner,
    snapshot_name: str,
    source_cache_index: inventory.BtrfsIndex | None = None,
) -> None:
    """Delete one app-owned cache date through the shared tree engine."""

    if not config.source.cache_root:
        return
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
    if not result.success:
        raise SyncError(
            "Source send-cache recovery cleanup did not complete:\n  "
            + "\n  ".join(result.errors or [f"root was not verified absent: {parent}"])
        )
    if source_cache_index is not None:
        source_cache_index.remove_tree(parent)
    print(f"  recovery source cache: confirmed gone {parent}")

def _cleanup_destination_snapshot_version(
    config: AppConfig,
    snapshot_name: str,
    destination_index: inventory.BtrfsIndex | None = None,
) -> None:
    """Delete one destination date through the shared tree engine."""

    snapshot_dir = _target_snapshot_dir(config, snapshot_name)
    ops = BtrfsOps(
        CommandEndpoint.local("destination"),
        config.destination.sudo,
        config.destination.btrfs_command,
    )
    result = delete_subvolume_tree(
        ops,
        snapshot_dir,
        allowed_regular_names={"info.json"},
        expected_subvolume_paths={snapshot_dir / name for name in config.source.subvolumes},
        refuse_unknown_entries=True,
    )
    if not result.success:
        raise SyncError(
            "Destination snapshot recovery cleanup did not complete:\n  "
            + "\n  ".join(result.errors or [f"root was not verified absent: {snapshot_dir}"])
        )
    if destination_index is not None:
        destination_index.remove_tree(snapshot_dir)
    print(f"  recovery destination: confirmed gone {snapshot_dir}; info.json removed with date subvolume")

def _refresh_snapshot_source_subvolumes_live(
    config: AppConfig,
    source: SourceRunner,
    snapshot: SnapshotMeta,
    source_snapshot_index: inventory.BtrfsIndex | None,
) -> tuple[dict[str, SubvolumeMeta], list[tuple[str, str]]]:
    """Return configured source subvolumes, preferring the bulk index.

    Normal sync passes use the coherent bulk source inventory and therefore do
    not open one SSH session per snapshot child. A targeted metadata probe is
    used only when no inventory was supplied by a caller.
    """

    found: dict[str, SubvolumeMeta] = {}
    missing: list[tuple[str, str]] = []
    for subvol_name in config.source.subvolumes:
        path = snapshot.subvolumes.get(subvol_name).path if subvol_name in snapshot.subvolumes else _expected_original_source_path(config, snapshot.name, subvol_name)
        meta = source_snapshot_index.meta(path) if source_snapshot_index is not None else None
        if source_snapshot_index is None:
            meta = inventory.refresh_path(
                source_snapshot_index, BtrfsOps(CommandEndpoint.for_source(source), config.source.sudo, config.source.btrfs_command), path, name=subvol_name
            )
        if meta:
            found[subvol_name] = meta
        else:
            missing.append((subvol_name, path))
    return found, missing


def _snapshot_destination_has_any_path(config: AppConfig, snapshot_name: str) -> bool:
    """Return True when the destination date folder or configured children exist."""

    snapshot_dir = _target_snapshot_dir(config, snapshot_name)
    if snapshot_dir.exists():
        return True
    return any(_dest_subvolume_path(config, snapshot_name, name).exists() for name in config.source.subvolumes)


def _snapshot_state_is_complete_with_destination(config: AppConfig, state: dict, snapshot_name: str) -> bool:
    """Return True only when state and destination contain every configured subvolume."""

    expected = list(config.source.subvolumes)
    return snapshot_is_synced(state, snapshot_name, expected) and _snapshot_destination_paths_exist(config, snapshot_name, expected)


def _recover_snapshot_version(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    snapshot_name: str,
    *,
    reason: str,
    source_still_exists: bool,
    dry_run: bool,
    source_cache_index: inventory.BtrfsIndex | None,
    destination_index: inventory.BtrfsIndex | None,
) -> None:
    """Remove stale current-version traces from cache, destination, and state."""

    _human_blank()
    print("SNAPSHOT RECOVERY")
    print(f"  snapshot: {snapshot_name}")
    print(f"  reason:   {reason}")
    if source_still_exists:
        print("  source:   configured subvolumes still exist in source.snapshot_root")
        print("  action:   clear failed current cache/destination/state, then recreate cache and transfer again")
    else:
        print("  source:   missing from source.snapshot_root")
        print("  action:   remove stale cache/destination/state for this snapshot and continue")

    plan = plan_snapshot_recovery(snapshot_name)
    if dry_run:
        WorkflowExecutor({}, dry_run=True, preview=lambda action: print(
            f"  dry-run:  would {action.kind.value} for {snapshot_name}"
        )).execute(plan)
        _human_rule("---")
        return

    def handle(action):
        if action.kind is ActionKind.DELETE_CACHE_TREE:
            return _cleanup_source_cache_snapshot_version(config, source, snapshot_name, source_cache_index)
        if action.kind is ActionKind.DELETE_DESTINATION_TREE:
            return _cleanup_destination_snapshot_version(config, snapshot_name, destination_index)
        if action.kind is ActionKind.REMOVE_STATE:
            if snapshot_name in state.get("snapshots", {}):
                remove_snapshot_from_state(state, snapshot_name)
                save_state(config.state_file, state)
                print("  state:    removed snapshot entry from state.json")
            else:
                print("  state:    no snapshot entry to remove")
            return None
        raise SyncError(f"Unsupported recovery action: {action.kind.value}")

    WorkflowExecutor({kind: handle for kind in (
        ActionKind.DELETE_CACHE_TREE, ActionKind.DELETE_DESTINATION_TREE, ActionKind.REMOVE_STATE
    )}).execute(plan)
    print("  indexes:  source-cache and destination metadata cache updated")
    _human_rule("---")


def _prepare_snapshot_for_transfer_or_recover(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    snapshot: SnapshotMeta,
    *,
    dry_run: bool,
    source_cache_index: inventory.BtrfsIndex | None,
    source_snapshot_index: inventory.BtrfsIndex | None,
    destination_index: inventory.BtrfsIndex | None,
) -> bool:
    """Return True when a snapshot can be transferred, False when skipped.

    Partial snapshot versions are recovered at the snapshot level. This keeps
    ``@`` and ``@home`` paired by the same Timeshift date: if either configured
    source subvolume vanished, the whole failed version is removed from cache,
    destination, and state. If all source subvolumes still exist, any failed
    destination/current-cache version is cleared so the transfer can start over.
    """

    expected = list(config.source.subvolumes)
    state_complete = snapshot_is_synced(state, snapshot.name, expected)
    dest_complete = _snapshot_destination_paths_exist(config, snapshot.name, expected)
    has_state = snapshot.name in state.get("snapshots", {})
    has_destination = _snapshot_destination_has_any_path(config, snapshot.name)

    # Already-complete snapshots do not need source probing. Timeshift may have
    # pruned old hourly sources, but a complete destination backup remains valid
    # until retention safely retires it.
    if state_complete and dest_complete:
        return True

    found, missing = _refresh_snapshot_source_subvolumes_live(config, source, snapshot, source_snapshot_index)
    if missing:
        missing_text = ", ".join(f"{name}={path}" for name, path in missing)
        _recover_snapshot_version(
            config,
            source,
            state,
            snapshot.name,
            reason="source Timeshift subvolume missing during retry/preflight: " + missing_text,
            source_still_exists=False,
            dry_run=dry_run,
            source_cache_index=source_cache_index,
            destination_index=destination_index,
        )
        return False

    # Replace path-only discovery records with live metadata before parent
    # selection and send-cache creation. This also removes stale index entries
    # for hourly snapshots that disappeared and then reappeared in Timeshift.
    snapshot.subvolumes = found

    if has_state or has_destination:
        reason_parts: list[str] = []
        if has_state and not state_complete:
            reason_parts.append("state.json has only a partial current snapshot")
        if has_destination and not dest_complete:
            reason_parts.append("destination version is missing at least one configured subvolume")
        if reason_parts:
            _recover_snapshot_version(
                config,
                source,
                state,
                snapshot.name,
                reason="; ".join(reason_parts),
                source_still_exists=True,
                dry_run=dry_run,
                source_cache_index=source_cache_index,
                destination_index=destination_index,
            )
    return True


def _recover_stale_state_snapshots_missing_from_source(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    *,
    dry_run: bool,
    source_cache_index: inventory.BtrfsIndex | None,
    destination_index: inventory.BtrfsIndex | None,
) -> int:
    """Clean incomplete state entries whose Timeshift source name is gone."""

    recovered = 0
    for snapshot_name in sorted(list(state.get("snapshots", {}))):
        if snapshot_name in source_by_name:
            continue
        if _snapshot_state_is_complete_with_destination(config, state, snapshot_name):
            continue
        _recover_snapshot_version(
            config,
            source,
            state,
            snapshot_name,
            reason="incomplete state entry has no matching source Timeshift snapshot",
            source_still_exists=False,
            dry_run=dry_run,
            source_cache_index=source_cache_index,
            destination_index=destination_index,
        )
        recovered += 1
    return recovered

def _read_local_destination_parent_metadata(
    config: AppConfig,
    *,
    parent_name: str,
    subvolume_name: str,
    destination_index: inventory.BtrfsIndex | None = None,
) -> SubvolumeMeta:
    """Read metadata for the destination snapshot that would be the receiver parent."""

    local_parent_path = _dest_subvolume_path(config, parent_name, subvolume_name)
    indexed_meta = destination_index.meta(local_parent_path) if destination_index is not None else None
    if indexed_meta:
        return indexed_meta
    if not local_parent_path.exists():
        raise SyncError(f"Incremental parent is recorded but missing on destination: {local_parent_path}")

    try:
        return _local_meta(config, local_parent_path, subvolume_name)
    except Exception as exc:
        raise SyncError(f"Cannot read destination parent metadata: {local_parent_path}: {exc}") from exc


def _match_source_path_to_destination_received_uuid(
    config: AppConfig,
    source: SourceRunner,
    *,
    source_path: str,
    subvolume_name: str,
    destination_meta: SubvolumeMeta | None = None,
    destination_path: Path | None = None,
    label: str = "source path",
    expected_uuids: set[str] | None = None,
    require_readonly: bool = False,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> tuple[bool, str]:
    """Check whether a source send-stream UUID matches destination identity.

    Received source snapshots carry their stream identity in ``Received UUID``;
    native source snapshots use their local UUID.
    """

    if destination_meta is None:
        if destination_path is None:
            raise ValueError("destination_meta or destination_path is required")
        destination_meta = destination_index.meta(destination_path) if destination_index is not None else None
        if destination_meta is None:
            try:
                destination_meta = _local_meta(config, destination_path, subvolume_name)
            except Exception as exc:
                return False, f"cannot read destination metadata for {destination_path}: {exc}"

    remote_meta = _source_meta(
        config,
        source,
        source_path,
        subvolume_name,
        required=False,
        source_snapshot_index=source_snapshot_index,
        source_cache_index=source_cache_index,
    )
    remote_send_uuid = send_stream_uuid(remote_meta)
    if not remote_meta or not remote_send_uuid:
        return False, f"{label} not found or has no usable send-stream UUID: {source_path}"

    # Saved state is a recovery hint, never authority over the live receiver.
    # A stale state UUID must not authorize an unrelated or modified destination.
    if not destination_meta.received_uuid:
        return False, "destination parent has no received_uuid; cannot prove matching source parent"
    if remote_send_uuid != destination_meta.received_uuid:
        return False, (
            f"{label} send UUID {remote_send_uuid} does not match destination received_uuid "
            f"{destination_meta.received_uuid}: {source_path}"
        )
    if destination_meta.readonly is not True:
        return False, "destination parent is not confirmed read-only"
    if require_readonly and remote_meta.readonly is not True:
        return False, f"{label} UUID matches, but it is not confirmed read-only: {source_path}"

    readonly_note = "read-only confirmed" if remote_meta.readonly is True else "source read-only not required"
    return True, f"destination received_uuid matches {label} send UUID ({readonly_note})"


def _select_verified_parent_send_path(
    config: AppConfig,
    source: SourceRunner,
    *,
    parent_name: str,
    parent_subvol: SubvolumeMeta | None,
    subvolume_name: str,
    state_parent: dict | None,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> tuple[str | None, str]:
    """Select a safe source parent path for incremental send without recreating it.

    The safest recovery path is an existing source-cache snapshot whose
    effective send-stream UUID equals the destination parent's Received UUID.
    Native snapshots use local UUID; received snapshots use Received UUID. The
    match is accepted only when the indexed source-cache subvolume is read-only
    and carries the exact destination parent identity.
    """

    local_parent = _read_local_destination_parent_metadata(
        config,
        parent_name=parent_name,
        subvolume_name=subvolume_name,
        destination_index=destination_index,
    )
    candidates: list[tuple[str, str]] = []

    def add_candidate(label: str, path: str | None) -> None:
        if isinstance(path, str) and path and all(existing != path for _, existing in candidates):
            candidates.append((label, path))

    # Prefer an indexed cache path whose UUID is exactly the identity recorded
    # by the destination. This allows either source transport to reuse the same
    # valid read-only cache snapshot.
    if source_cache_index is not None and local_parent.received_uuid:
        indexed_parent = source_cache_index.find_send_uuid(local_parent.received_uuid)
        if indexed_parent and indexed_parent.path:
            add_candidate("indexed source-cache UUID match", indexed_parent.path)

    saved_send_path = None
    saved_send_path_error: str | None = None
    if state_parent and state_parent.get("send_path"):
        try:
            saved_send_path = resolve_state_send_path(
                state_parent,
                snapshot_root=config.source.snapshot_root,
                cache_root=config.source.cache_root,
                snapshot_name=parent_name,
                subvolume_name=subvolume_name,
            )
        except ValueError as exc:
            saved_send_path_error = f"saved state send_path is invalid: {exc}"
    add_candidate("saved state send_path", saved_send_path)

    # State stores the exact UUID that was streamed. If that subvolume now has
    # a different path below the configured cache root, use the indexed UUID
    # match before considering the Timeshift original.
    if source_cache_index is not None and state_parent:
        value = state_parent.get("send_source_uuid")
        if isinstance(value, str) and value:
            indexed_parent = source_cache_index.find_send_uuid(value)
            if indexed_parent and indexed_parent.path:
                add_candidate("indexed source-cache state UUID", indexed_parent.path)

    original_source_path = parent_subvol.path if parent_subvol else ""
    add_candidate("original Timeshift source path", original_source_path)

    failures: list[str] = []
    if saved_send_path_error:
        failures.append(saved_send_path_error)
    for label, path in candidates:
        ok, reason = _match_source_path_to_destination_received_uuid(
            config,
            source,
            source_path=path,
            subvolume_name=subvolume_name,
            destination_meta=local_parent,
            label=label,
            require_readonly=True,
            source_cache_index=source_cache_index,
            source_snapshot_index=source_snapshot_index,
            destination_index=destination_index,
        )
        if ok:
            return path, reason
        failures.append(reason)

    cache_hint = ""
    if state_parent and state_send_path_is_app_cache(state_parent):
        cache_hint = (
            "\n\nThe saved source parent was a read-only cache snapshot. If that exact "
            "cache UUID still exists anywhere below source.cache_root, the app can "
            "use it as an incremental parent. If the cache snapshot was deleted "
            "and recreated, the recreated cache snapshot gets a new Btrfs UUID and "
            "cannot be used as the parent for this destination snapshot."
        )

    destination_path = _dest_subvolume_path(config, parent_name, subvolume_name)
    reason = "; ".join(failures) if failures else "no source parent candidates were available"
    return (
        None,
        f"destination parent {destination_path} has received_uuid={local_parent.received_uuid}; "
        f"no source parent path matched. {reason}{cache_hint}",
    )

def _state_uuid_values_for_path(
    state_subvol: dict,
    *,
    path: str,
    source_path: str,
    send_path: str | None,
) -> set[str]:
    """Return a saved UUID hint for a candidate; never authorize receiver identity."""

    if path == send_path:
        value = state_subvol.get("send_source_uuid")
    elif path == source_path:
        value = state_subvol.get("original_source_uuid")
    else:
        value = None
    return {value} if isinstance(value, str) and value and value != "-" else set()

def _find_confirmed_sync_floor(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    *,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> tuple[str | None, str]:
    """Return the newest complete state date with a proven immutable shared parent.

    After pruning, source snapshots can still exist when Timeshift/user retention
    keeps them or app-created source cleanup is disabled/blocked. Without a floor,
    sync would see destination-pruned snapshots as missing and
    send them again. Instead of adding a long list of tombstones, we walk
    state.json newest-to-oldest and find the newest snapshot that:

    * has an available original or UUID-matching send-cache on the source,
    * is fully synced locally for the configured subvolumes,
    * has matching Btrfs UUID identity between source and destination.

    Source snapshots older than or equal to this confirmed floor are skipped by
    normal sync. If the original Timeshift snapshot no longer exists, the search
    can still confirm a floor through an indexed UUID-matching send-cache path.
    """

    state_snapshots = state.get("snapshots", {})
    if not state_snapshots:
        return None, "state is empty"

    source_names = source_by_name.keys()
    checked_missing = 0
    checked_mismatch: list[str] = []

    for name in sorted(state_snapshots.keys(), reverse=True):
        source_snapshot = source_by_name.get(name)
        if name not in source_names:
            checked_missing += 1
        if not snapshot_is_synced(state, name, config.source.subvolumes):
            continue

        state_snapshot = state_snapshots.get(name, {})
        state_subvolumes = state_snapshot.get("subvolumes", {})

        reasons: list[str] = []
        ok = True
        for subvolume_name in config.source.subvolumes:
            source_subvol = source_snapshot.subvolumes.get(subvolume_name) if source_snapshot else None
            state_subvol = state_subvolumes.get(subvolume_name)
            if not state_subvol:
                ok = False
                reasons.append(f"{subvolume_name}: missing state subvolume")
                break
            destination_path_text = state_subvol.get("destination_path")
            if not isinstance(destination_path_text, str) or not destination_path_text:
                ok = False
                reasons.append(f"{subvolume_name}: state has no destination_path")
                break
            try:
                destination_path = resolve_destination_path(config.destination.target_root, destination_path_text)
            except ValueError as exc:
                ok = False
                reasons.append(f"{subvolume_name}: invalid destination_path in state: {exc}")
                break

            # Share the incremental-parent proof, including UUID-indexed cache
            # recovery when Timeshift pruned the original or the saved path moved.
            try:
                parent_path, reason = _select_verified_parent_send_path(
                    config,
                    source,
                    parent_name=name,
                    parent_subvol=source_subvol,
                    subvolume_name=subvolume_name,
                    state_parent=state_subvol,
                    source_cache_index=source_cache_index,
                    source_snapshot_index=source_snapshot_index,
                    destination_index=destination_index,
                )
            except SyncError as exc:
                parent_path, reason = None, str(exc)
            reasons.append(f"{subvolume_name}: {reason}")
            if not parent_path:
                ok = False
                break

        if ok:
            if name not in source_names:
                return name, "newest state snapshot is no longer in Timeshift, but source send-cache UUIDs are confirmed"
            if checked_missing:
                return name, f"newest state snapshot was not on source; walked back {checked_missing} entr{'y' if checked_missing == 1 else 'ies'} and confirmed UUIDs"
            return name, "newest state/source snapshot confirmed by UUIDs"

        checked_mismatch.append(f"{name}: {'; '.join(reasons)}")

    if checked_mismatch:
        return None, "no state/source snapshot passed UUID confirmation; latest mismatch: " + checked_mismatch[0]
    if checked_missing:
        return None, f"no state snapshot still exists on source; checked {checked_missing} missing entr{'y' if checked_missing == 1 else 'ies'}"
    return None, "no usable fully synced state snapshot found"


def _destination_snapshot_names(config: AppConfig) -> list[str]:
    """Return destination snapshot folder names sorted oldest-to-newest."""

    snapshots_root = config.destination.target_root / "snapshots"
    if not snapshots_root.exists():
        return []
    return sorted(child.name for child in snapshots_root.iterdir() if child.is_dir())


def _expected_original_source_path(config: AppConfig, snapshot_name: str, subvolume_name: str) -> str:
    """Return the Timeshift-owned original source path for one snapshot/subvolume."""

    return str(Path(config.source.snapshot_root) / snapshot_name / subvolume_name)


def _source_cache_meta_by_uuid(
    source_cache_index: inventory.BtrfsIndex | None,
    uuid: str | None,
) -> SubvolumeMeta | None:
    """Return indexed read-only source-cache metadata for one send UUID.

    The combined inventory contains local UUID, Received UUID, and read-only metadata.
    Mutating operations refresh that index, and source-change recovery rebuilds
    it before retrying work.
    """

    if not uuid or source_cache_index is None:
        return None
    indexed = source_cache_index.find_send_uuid(uuid)
    if indexed and indexed.path and indexed.readonly is True:
        return indexed
    return None


def _match_existing_destination_to_source(
    config: AppConfig,
    source: SourceRunner,
    source_by_name: dict[str, SnapshotMeta],
    *,
    snapshot_name: str,
    subvolume_name: str,
    destination_meta: SubvolumeMeta,
    source_cache_index: inventory.BtrfsIndex | None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
) -> tuple[SnapshotMeta | None, SubvolumeMeta | None, str | None, SubvolumeMeta | None, SubvolumeMeta | None, str]:
    """Match one existing destination subvolume to an exact source/cache UUID.

    Returns ``(snapshot, original_subvol, send_path, original_meta, send_meta,
    reason)``. ``send_path`` is non-empty only when the destination can be
    adopted into state safely. Adoption requires the destination Received UUID
    to equal the effective send-stream UUID of either the original Timeshift
    source subvolume or an existing read-only source-cache subvolume.
    """

    if not destination_meta.received_uuid:
        return None, None, None, None, None, "destination has no Received UUID"
    if destination_meta.readonly is not True:
        return None, None, None, None, None, "destination is not confirmed read-only"

    source_snapshot = source_by_name.get(snapshot_name)
    source_subvol = source_snapshot.subvolumes.get(subvolume_name) if source_snapshot else None
    original_path = source_subvol.path if source_subvol else _expected_original_source_path(config, snapshot_name, subvolume_name)
    original_subvol = source_subvol or SubvolumeMeta(name=subvolume_name, path=original_path)

    original_meta = None
    if source_subvol:
        # Timeshift lists this date, so its original must be proven too: an
        # unreadable original is never silently replaced by the cache alone.
        original_meta, original_error = _read_meta_with_one_retry(
            lambda: _source_meta(
                config,
                source,
                original_path,
                subvolume_name,
                required=False,
                source_snapshot_index=source_snapshot_index,
                source_cache_index=source_cache_index,
            ),
            label=f"Timeshift original {original_path}",
        )
        if original_error:
            return None, None, None, None, None, original_error
        if original_meta is None or not original_meta.uuid:
            return None, None, None, None, None, (
                f"Timeshift lists this date, but its original {original_path} is not a readable Btrfs subvolume with a UUID"
            )
        if original_meta.readonly is True and send_stream_uuid(original_meta) == destination_meta.received_uuid:
            return (
                source_snapshot,
                original_subvol,
                original_path,
                original_meta,
                original_meta,
                "matched original Timeshift send-stream UUID",
            )

    cache_meta = _source_cache_meta_by_uuid(
        source_cache_index,
        destination_meta.received_uuid,
    )
    if cache_meta and cache_meta.path:
        if source_snapshot is None:
            source_snapshot = SnapshotMeta(
                name=snapshot_name,
                path=str(Path(config.source.snapshot_root) / snapshot_name),
                tags=[],
                comment=None,
                created=None,
                subvolumes={subvolume_name: original_subvol},
            )
        return source_snapshot, original_subvol, cache_meta.path, original_meta, cache_meta, "matched existing source-cache UUID"

    return (
        source_snapshot,
        original_subvol,
        None,
        original_meta,
        None,
        f"no source/cache UUID matched destination Received UUID {destination_meta.received_uuid}",
    )


def _recover_state_from_existing_destination(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    *,
    dry_run: bool,
    source_cache_index: inventory.BtrfsIndex | None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
    destination_records: dict | None = None,
) -> tuple[str | None, str]:
    """Bring state.json up to date with what the cache and backup really hold.

    First every missing date that is a complete UUID-proven pair is adopted
    into "snapshots". Then every other date present in the send cache or the
    backup repository is recorded in "tracked_dates", so nothing the app holds
    is ever outside state.json and retention; it leaves state.json only when
    retention has removed it from both places.
    """

    skip_reasons: dict[str, list[str]] = {}
    result = _adopt_proven_destination_dates(
        config, source, state, source_by_name, dry_run=dry_run,
        source_cache_index=source_cache_index, source_snapshot_index=source_snapshot_index,
        destination_index=destination_index, destination_records=destination_records, skip_reasons=skip_reasons,
    )
    changed = _track_repository_dates(
        config, state, source_by_name, source_cache_index=source_cache_index, destination_index=destination_index,
        destination_records=destination_records, skip_reasons=skip_reasons,
    )
    if changed and not dry_run:
        save_state(config.state_file, state)
    elif changed:
        print("  dry-run: tracked dates used in memory; state.json not written")
    return result


def _repository_dates(index: inventory.BtrfsIndex | None, root: str) -> set[str]:
    """Snapshot-date names directly below ``root`` in a Btrfs index."""

    from pathlib import PurePosixPath

    names: set[str] = set()
    if index is None:
        return names
    base = PurePosixPath(str(root))
    for path in index.by_path:
        try:
            relative = PurePosixPath(path).relative_to(base)
        except ValueError:
            continue
        if relative.parts and timeshift.SNAPSHOT_RE.fullmatch(relative.parts[0]):
            names.add(relative.parts[0])
    return names


def _track_repository_dates(
    config: AppConfig,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    *,
    source_cache_index: inventory.BtrfsIndex | None,
    destination_index: inventory.BtrfsIndex | None,
    destination_records: dict | None,
    skip_reasons: dict[str, list[str]],
) -> bool:
    """Record every cache/backup date that is not a proven pair in state.json "tracked_dates".

    Tags (for retention) come from Timeshift when it still lists the date,
    otherwise from the backup's own info.json, otherwise they are unknown (no
    tag rule then keeps the date). A newly tracked date is reported once as
    held back; a date the same run then transfers completely withdraws it.
    Returns whether the tracked map changed.
    """

    from copy import deepcopy
    from .listing import _read_listing_metadata, _snapshot_description
    from .restore import BackupDirectoryRecord

    backup_root = str(config.destination.target_root / "snapshots")
    if destination_index is not None:
        backup_dates = _repository_dates(destination_index, backup_root)
    else:
        backup_dates = {name for name in _destination_snapshot_names(config) if timeshift.SNAPSHOT_RE.fullmatch(name)}
    cache_dates = (
        _repository_dates(source_cache_index, config.source.cache_root)
        if source_cache_index is not None and config.source.cache_root and not source_cache_index.errors
        else set()
    )
    proven = set(state.get("snapshots", {}))
    tracked = state.setdefault("tracked_dates", {})
    before = deepcopy(tracked)
    wanted = sorted((backup_dates | cache_dates) - proven)
    for name in list(tracked):
        if name not in wanted:
            tracked.pop(name)

    records = dict(destination_records or {})
    unread = {
        name: records.get(name) or BackupDirectoryRecord(name, "directory", {}, None)
        for name in wanted
        if name not in source_by_name and name in backup_dates
        and (records.get(name) is None or (records[name].info_content is None and records[name].info_error is None))
    }
    if unread:
        _read_listing_metadata(CommandEndpoint.local(), backup_root, unread)
        records.update(unread)

    for name in wanted:
        in_backup, in_cache = name in backup_dates, name in cache_dates
        if name in source_by_name:
            snapshot = source_by_name[name]
            tags, comment, tags_source = list(snapshot.tags), snapshot.comment, "timeshift"
        elif in_backup:
            tag_text, info_comment, error = _snapshot_description(records.get(name))
            if error:
                tags, comment, tags_source = [], None, "unknown"
            else:
                tags = [] if tag_text == "-" else tag_text.split()
                comment, tags_source = info_comment or None, "backup info.json"
        else:
            tags, comment, tags_source = [], None, "unknown"
        if skip_reasons.get(name):
            reason = "; ".join(skip_reasons[name])
        elif in_backup and in_cache:
            reason = "backup and send-cache copies were not proven as a pair"
        elif in_backup:
            reason = "backup copy without a send-cache copy or read-only Timeshift original that proves it"
        else:
            reason = "send-cache copy without a backup copy"
        tracked[name] = {
            "name": name, "tags": tags, "comment": comment, "created": name, "tags_source": tags_source,
            "in_backup": in_backup, "in_cache": in_cache, "reason": reason,
        }
        if name not in before:
            run_status.held_back(
                f"state.json: date {name} ({'backup' if in_backup else ''}{' + ' if in_backup and in_cache else ''}"
                f"{'send cache' if in_cache else ''}) is not a proven pair and is now tracked for retention: {reason}",
                key=f"state-date:{name}",
            )
    if not tracked:
        state.pop("tracked_dates", None)
    if tracked:
        _human_blank()
        print("TRACKED DATES (in the backup and/or send cache, not proven pairs; retention decides)")
        for name in sorted(tracked):
            record = tracked[name]
            places = " + ".join(label for label, present in (("backup", record["in_backup"]), ("send cache", record["in_cache"])) if present)
            new = "  [new]" if name not in before else ""
            print(f"  {name}  {places:<19} tags={''.join(record['tags']) or '-'} ({record['tags_source']}){new}")
            print(f"      {record['reason']}")
        _human_rule("----")
    return (tracked or {}) != before


def _adopt_proven_destination_dates(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    *,
    dry_run: bool,
    source_cache_index: inventory.BtrfsIndex | None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
    destination_records: dict | None = None,
    skip_reasons: dict[str, list[str]] | None = None,
) -> tuple[str | None, str]:
    """Merge missing complete UUID-proven dates into empty or populated state without inventing parents."""

    from copy import deepcopy
    from dataclasses import replace
    from pathlib import PurePosixPath
    from .listing import _read_listing_metadata, _snapshot_description
    from .restore import BackupDirectoryRecord

    if destination_index is not None:
        if destination_index.errors or (source_cache_index is not None and source_cache_index.errors):
            raise SyncError("Incomplete repository indexes; state adoption refused")
        names = set()
        root = PurePosixPath(str(config.destination.target_root / "snapshots"))
        for path in destination_index.by_path:
            try:
                relative = PurePosixPath(path).relative_to(root)
            except ValueError:
                continue
            if relative.parts and timeshift.SNAPSHOT_RE.fullmatch(relative.parts[0]):
                names.add(relative.parts[0])
    else:
        names = {name for name in _destination_snapshot_names(config) if timeshift.SNAPSHOT_RE.fullmatch(name)}
    missing = sorted(names - set(state.get("snapshots", {})))
    if not missing:
        return None, "no missing destination dates to reconcile"
    skipped = []
    safe_missing = []
    for name in missing:
        parent = _target_snapshot_dir(config, name)
        if parent.is_symlink():
            skipped.append(f"{name}: symlinked destination date preserved")
            continue
        container = destination_index.meta(parent) if destination_index is not None else None
        if container is None:
            container = _local_meta(config, parent, name, required=False)
        if container is None:
            skipped.append(f"{name}: destination date is not a verified Btrfs container")
            continue
        safe_missing.append(name)
    missing = safe_missing
    records = destination_records or {name: BackupDirectoryRecord(name, "directory", {}, None) for name in missing}
    metadata_records = {name: records[name] for name in missing if name not in source_by_name and name in records}
    _read_listing_metadata(CommandEndpoint.local(), str(config.destination.target_root / "snapshots"), metadata_records)
    adopted = []
    for name in missing:
        matches = []
        for payload in config.source.subvolumes:
            path = _dest_subvolume_path(config, name, payload)
            received = destination_index.meta(path) if destination_index is not None else _local_meta(config, path, payload, required=False)
            if received is None:
                skipped.append(f"{name}/{payload}: no verified destination payload")
                break
            match = _match_existing_destination_to_source(
                config, source, source_by_name, snapshot_name=name, subvolume_name=payload,
                destination_meta=received, source_cache_index=source_cache_index,
                source_snapshot_index=source_snapshot_index,
            )
            snapshot, original, send_path, original_meta, send_meta, reason = match
            if not send_path or snapshot is None or original is None or send_meta is None:
                skipped.append(f"{name}/{payload}: {reason}")
                break
            # State paths must remain canonical same-date paths; a UUID found
            # under another date is not permission to relabel that cache.
            expected_paths = {_expected_original_source_path(config, name, payload)}
            if config.source.cache_root:
                expected_paths.add(cache_child_path(config.source.cache_root, name, payload))
            if send_path not in expected_paths:
                skipped.append(f"{name}/{payload}: matching stream is outside the canonical date/payload path")
                break
            is_cache = bool(config.source.cache_root and send_path == cache_child_path(config.source.cache_root, name, payload))
            if is_cache and name in source_by_name and (original_meta is None or not original_meta.uuid):
                skipped.append(f"{name}/{payload}: Timeshift lists this date but its original could not be proven; pair preserved")
                break
            if is_cache and original_meta and original_meta.uuid and send_meta.parent_uuid != original_meta.uuid:
                skipped.append(f"{name}/{payload}: cache lineage differs from current Timeshift original; pair preserved")
                break
            original_uuid = send_meta.parent_uuid if is_cache else (original_meta.uuid if original_meta else None) or original.uuid
            if not original_uuid:
                skipped.append(f"{name}/{payload}: original UUID cannot be recovered without guessing")
                break
            matches.append((replace(original, uuid=original_uuid), send_path, original_meta, send_meta, received))
        if len(matches) != len(config.source.subvolumes):
            continue
        snapshot = source_by_name.get(name)
        if snapshot is None:
            tags, comment, error = _snapshot_description(records.get(name))
            if error:
                skipped.append(f"{name}: retention metadata unknown; complete pair preserved without adoption")
                continue
            snapshot = SnapshotMeta(name, str(Path(config.source.snapshot_root) / name),
                                    tags=[] if tags == "-" else tags.split(), comment=comment,
                                    created=name, subvolumes={meta.name: meta for meta, *_rest in matches})
        draft = deepcopy(state)
        for original, send_path, original_meta, send_meta, received in matches:
            mark_subvolume_synced(
                draft, snapshot=snapshot, subvolume=original,
                destination_path=_dest_subvolume_path(config, name, original.name),
                destination_root=config.destination.target_root, snapshot_root=config.source.snapshot_root,
                cache_root=config.source.cache_root, parent_snapshot=None, parent_source_path=None,
                send_path=send_path, received_meta=received, original_meta=original_meta, send_meta=send_meta,
            )
        # Commit a whole configured date only after every payload is proven.
        state.setdefault("snapshots", {})[name] = draft["snapshots"][name]
        state.get("tracked_dates", {}).pop(name, None)
        state["version"] = draft["version"]
        adopted.append(name)
    print("STATE RECONCILIATION")
    print("  rule: complete readonly UUID matches only; existing records preserved")
    print(f"  recovered dates: {len(adopted)}; skipped dates/payloads: {len(skipped)}")
    for reason in skipped:
        print(f"  [KEEP] {reason}")
    # Dates that could not be proven are recorded as tracked dates (with these
    # reasons) by _track_repository_dates, so retention still governs them.
    if skip_reasons is not None:
        for reason in skipped:
            skip_reasons.setdefault(reason.split("/", 1)[0].split(":", 1)[0], []).append(reason)
    if adopted and not dry_run:
        save_state(config.state_file, state)
    elif adopted:
        print("  dry-run: recovered dates used in memory; state.json not written")
    return (adopted[-1], "reconciled complete missing repository pairs") if adopted else (None, "no safe complete missing pairs")

def _filesystem_parent_candidates(config: AppConfig, snapshot_name: str, subvolume_name: str, source_names: set[str]) -> list[str]:
    """Find local destination parent candidates by matching snapshot names.

    This lets the app recover/adopt a valid parent even if state.json is missing
    or incomplete, as long as local Btrfs `Received UUID` matches the source
    parent's UUID.
    """

    snapshots_root = config.destination.target_root / "snapshots"
    if not snapshots_root.exists():
        return []
    candidates: list[str] = []
    for child in snapshots_root.iterdir():
        if not child.is_dir():
            continue
        name = child.name
        if name >= snapshot_name or name not in source_names:
            continue
        if (child / subvolume_name).exists():
            candidates.append(name)
    candidates.sort(reverse=True)
    return candidates


def _select_parent(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    snapshot: SnapshotMeta,
    subvolume_name: str,
    *,
    dry_run: bool,
    trusted_parent_send_paths: set[str] | None = None,
    allow_full_seed: bool = False,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> tuple[str | None, str | None]:
    """Choose the newest valid incremental parent.

    Source parent paths are selected by UUID identity without recreating cache
    snapshots. All date candidates are searched newest-first across state and
    filesystem discovery. Each candidate tries an indexed cache UUID match,
    saved state path, indexed state-UUID cache and original Timeshift path.
    The chosen source stream UUID must equal the destination Received UUID,
    and both parents must be confirmed read-only. Missing or mismatching
    candidates are rejected so the next older shared snapshot can be tried.

    If the destination was empty when this sync run started, missing parents are
    allowed to fall back to full send. This is needed while seeding the first
    backup snapshot: after @ is received, the destination is no longer globally
    empty, but @home may still need its first full send.
    """

    source_names = source_by_name.keys()
    state_parent = latest_synced_before(state, snapshot.name, subvolume_name, source_names)

    candidate_names: list[str] = []
    state_parent_data: dict[str, dict] = {}
    if state_parent:
        parent_name, parent_state = state_parent
        candidate_names.append(parent_name)
        state_parent_data[parent_name] = parent_state

    # If the newest state parent no longer matches because its source cache was
    # deleted, an earlier snapshot recorded in state can still be a valid incremental parent. Add
    # every older synced state candidate, newest first. A candidate may be used
    # through its saved send_path even if Timeshift already pruned the original.
    for name in sorted(state.get("snapshots", {}).keys(), reverse=True):
        if name >= snapshot.name or name in candidate_names:
            continue
        item = state.get("snapshots", {}).get(name, {})
        sub = item.get("subvolumes", {}).get(subvolume_name) if isinstance(item, dict) else None
        if isinstance(sub, dict) and sub.get("status") == "ok" and (name in source_names or sub.get("send_path")):
            candidate_names.append(name)
            state_parent_data[name] = sub

    # Also look at the filesystem for matching date-named snapshots. This helps
    # if state.json is missing but destination snapshots are present.
    for name in _filesystem_parent_candidates(config, snapshot.name, subvolume_name, source_names):
        if name not in candidate_names:
            candidate_names.append(name)

    candidate_names.sort(reverse=True)
    candidate_failures: list[str] = []
    for parent_name in candidate_names:
        parent_snapshot = source_by_name.get(parent_name)
        parent_subvol = parent_snapshot.subvolumes.get(subvolume_name) if parent_snapshot else None
        parent_state = state_parent_data.get(parent_name)
        saved_send_path: str | None = None
        if parent_state and parent_state.get("send_path"):
            try:
                saved_send_path = resolve_state_send_path(
                    parent_state,
                    snapshot_root=config.source.snapshot_root,
                    cache_root=config.source.cache_root,
                    snapshot_name=parent_name,
                    subvolume_name=subvolume_name,
                )
            except ValueError as exc:
                candidate_failures.append(f"{parent_name}/{subvolume_name}: invalid saved send_path: {exc}")
        if not parent_subvol and not saved_send_path:
            continue

        if dry_run:
            # Dry-run remains fast. It explains that real mode will verify the
            # parent before using it.
            if isinstance(saved_send_path, str) and saved_send_path:
                return parent_name, saved_send_path
            return parent_name, _preview_send_path(config, parent_name, parent_subvol)

        if (
            isinstance(saved_send_path, str)
            and saved_send_path
            and trusted_parent_send_paths is not None
            and config.source.verify_incremental_parent_once_per_run
            and saved_send_path in trusted_parent_send_paths
        ):
            _human_blank()
            print(
                f"  {subvolume_name}: parent guard already proven in this run for {parent_name}; "
                "using the just-sent source parent path"
            )
            _human_blank()
            return parent_name, saved_send_path

        try:
            parent_send_path, reason = _select_verified_parent_send_path(
                config,
                source,
                parent_name=parent_name,
                parent_subvol=parent_subvol,
                subvolume_name=subvolume_name,
                state_parent=parent_state,
                source_cache_index=source_cache_index,
                source_snapshot_index=source_snapshot_index,
                destination_index=destination_index,
            )
        except SyncError as exc:
            # A missing/unreadable newer receive is one failed candidate, not
            # evidence that all older shared snapshots are unusable.
            parent_send_path, reason = None, str(exc)

        if parent_send_path:
            _human_blank()
            print(f"  {subvolume_name}: parent guard ok for {parent_name} ({reason})")
            _human_blank()
            return parent_name, parent_send_path

        candidate_failures.append(f"{parent_name}/{subvolume_name}: {reason}")

    # No usable parent was found. Full send is allowed when the destination was
    # empty at run start, because all snapshots/subvolumes created during that
    # run belong to this newly seeded chain. This fixes first-run multi-subvolume
    # seeding where @ makes the destination non-empty before @home is sent.
    if allow_full_seed:
        return None, None

    # Full-send permission is based only on whether the destination was empty at
    # run start (allow_full_seed). Do not re-check current destination emptiness:
    # recovery may have removed a partial version during this run, and temporary
    # emptiness must never turn an existing backup into a new seed.
    details = ""
    if candidate_failures:
        details = "\n\nChecked parent candidate(s):\n  " + "\n  ".join(candidate_failures)
    raise SyncError(
        "Source and destination do not match in any usable snapshot for incremental send. "
        "This run did not start with an empty destination, so a full send is refused even "
        "if recovery cleanup has made the destination temporarily empty. Use an empty/separate "
        "target_root for a new full backup, or restore/repair state.json and the exact source "
        "cache so at least one source snapshot UUID matches a destination Received UUID."
        + details
    )


def _verify_sync_viability_before_manual_snapshot(
    config: AppConfig,
    source: SourceRunner,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    *,
    destination_empty_at_start: bool,
    only_snapshot: str | None,
    only_missing: bool,
    source_cache_index: inventory.BtrfsIndex | None = None,
    source_snapshot_index: inventory.BtrfsIndex | None = None,
    destination_index: inventory.BtrfsIndex | None = None,
) -> None:
    """Prove sync can start before asking Timeshift to create a snapshot.

    Creating a Timeshift on-demand snapshot is a source-side change. The app
    must therefore verify the current source/destination chain first. For an
    existing destination, this check requires an exact UUID-proven parent for
    the next pending transfer, or for a future manual snapshot when there are
    no current pending transfers. It performs metadata checks only; it never
    creates source cache snapshots and never starts send/receive.
    """

    if not config.manual_snapshot.enabled or only_snapshot:
        return

    _human_blank()
    print("PRE-MANUAL SNAPSHOT SYNC CHECK")
    print("  purpose: prove the current source/destination chain can continue before creating a new Timeshift snapshot")

    if destination_empty_at_start:
        print("  result:  destination has no existing snapshots; the first selected snapshot can start as a full seed")
        _human_rule("----")
        return

    sync_floor_name, sync_floor_reason = _find_confirmed_sync_floor(
        config,
        source,
        state,
        source_by_name,
        source_cache_index=source_cache_index,
        source_snapshot_index=source_snapshot_index,
        destination_index=destination_index,
    )
    if not sync_floor_name:
        print(f"  result:  failed; no UUID-confirmed sync floor ({sync_floor_reason})")
        _human_rule("----")
        raise SyncError(
            "Refusing to create a new Timeshift on-demand snapshot because source "
            "and destination do not match in any complete UUID-confirmed snapshot. Fix "
            "the parent/state/source-cache problem first, or use an empty/separate "
            "target_root for a new full backup.\n\n"
            f"Sync-floor check: {sync_floor_reason}"
        )

    print(f"  sync floor: {sync_floor_name} ({sync_floor_reason})")

    def verify_parent_for(snapshot: SnapshotMeta, subvolume_name: str, *, future_manual: bool = False) -> tuple[str | None, str | None]:
        try:
            return _select_parent(
                config,
                source,
                state,
                source_by_name,
                snapshot,
                subvolume_name,
                dry_run=False,
                trusted_parent_send_paths=set(),
                allow_full_seed=False,
                source_cache_index=source_cache_index,
                source_snapshot_index=source_snapshot_index,
                destination_index=destination_index,
            )
        except SyncError as exc:
            context = "future manual snapshot" if future_manual else f"pending snapshot {snapshot.name}"
            print(f"  result:  failed while checking {context}/{subvolume_name}")
            _human_rule("----")
            raise SyncError(
                "Refusing to create a new Timeshift on-demand snapshot because "
                "the app cannot prove that sync can continue from the current "
                "destination/source chain. No new source snapshot was created.\n\n"
                f"Failed check: {context}/{subvolume_name}\n"
                f"Reason: {exc}"
            ) from exc

    # If there is already a pending source snapshot newer than the confirmed
    # floor, verify that the first transfer in the normal oldest-to-newest order
    # can select a UUID-proven parent. This catches broken state/cache/destination
    # chains before Timeshift creates another snapshot.
    for snapshot in _snapshots_in_sync_order(source_by_name.values()):
        if snapshot.name <= sync_floor_name:
            continue
        expected = [name for name in config.source.subvolumes if name in snapshot.subvolumes]
        if not expected:
            continue
        if only_missing and snapshot_is_synced(state, snapshot.name, expected) and _snapshot_destination_paths_exist(config, snapshot.name, expected):
            continue
        for subvolume_name in config.source.subvolumes:
            if subvolume_name not in snapshot.subvolumes:
                continue
            parent_name, _parent_path = verify_parent_for(snapshot, subvolume_name)
            print(f"  result:  existing pending transfer can start: {snapshot.name}/{subvolume_name} parent={parent_name or 'full'}")
            _human_rule("----")
            return

    # No existing snapshot needs transfer. A fresh manual snapshot would be newer
    # than every current source snapshot, so verify that each configured subvolume
    # has a usable parent for that future snapshot before asking Timeshift to
    # create it. The sentinel name sorts after normal Timeshift timestamps.
    future_snapshot = SnapshotMeta(
        name="9999-12-31_23-59-59",
        path="<future manual Timeshift snapshot>",
        tags=[],
        comment=None,
        created=None,
        subvolumes={},
    )
    verified: list[str] = []
    for subvolume_name in config.source.subvolumes:
        parent_name, _parent_path = verify_parent_for(future_snapshot, subvolume_name, future_manual=True)
        verified.append(f"{subvolume_name}: parent={parent_name or 'full'}")

    print("  result:  no current pending transfers; future manual snapshot parent chain is verified")
    for line in verified:
        print(f"    - {line}")
    _human_rule("----")


def _clock_skew_unsynced_snapshots(
    config: AppConfig,
    state: dict,
    source_by_name: dict[str, SnapshotMeta],
    source_cache_index: inventory.BtrfsIndex | None,
    floor_name: str | None,
    skipped_names: set[str],
) -> list[str]:
    """Return floor-skipped, never-backed-up dates whose creation order contradicts their names.

    Timestamp names follow the source wall clock. If that clock was ahead when
    a snapshot was taken (wrong RTC, dual-boot time offset before NTP,
    restored VM), later snapshots get older names and fall below the floor.
    Btrfs subvolume IDs grow in creation order regardless of the clock. A
    never-synced date created after some backed-up date with a *later* name is
    therefore new data, not an old pruned snapshot, and would otherwise never be
    backed up while the run reports success. Genuinely old snapshots were
    created before every later-named snapshot and are never reported.
    """

    if not floor_name or not skipped_names:
        return []
    subvolumes = list(config.source.subvolumes)

    def creation_ids(name: str) -> list[int]:
        snapshot = source_by_name.get(name)
        ids = [snapshot.subvolumes[sub].subvolume_id for sub in subvolumes
               if snapshot and sub in snapshot.subvolumes and snapshot.subvolumes[sub].subvolume_id]
        if not ids and config.source.cache_root and source_cache_index is not None:
            # The original is gone; its cache was created even later, which
            # only makes the comparison more conservative.
            for sub in subvolumes:
                cached = source_cache_index.meta(cache_child_path(config.source.cache_root, name, sub))
                if cached and cached.subvolume_id:
                    ids.append(cached.subvolume_id)
        return ids

    synced_first_id: dict[str, int] = {}
    for name in state.get("snapshots", {}):
        if snapshot_is_synced(state, name, subvolumes):
            ids = creation_ids(name)
            if ids:
                synced_first_id[name] = min(ids)
    found: list[str] = []
    for name in sorted(skipped_names):
        if name >= floor_name or name not in source_by_name or snapshot_is_synced(state, name, subvolumes):
            continue
        ids = creation_ids(name)
        if len(ids) != len(subvolumes):
            continue
        later_named = [first for other, first in synced_first_id.items() if other > name]
        if later_named and min(ids) > min(later_named):
            found.append(name)
    return found


def _print_clock_skew_warning(config: AppConfig, floor_name: str, names: list[str]) -> None:
    """Explain clock-skew-skipped snapshots and the exact recovery command."""

    _human_blank()
    print("WARNING: NEW SNAPSHOTS NOT BACKED UP (SOURCE CLOCK SKEW)")
    print(f"  newest backup (sync floor): {floor_name}")
    print("  These source snapshots were created AFTER that backup (Btrfs creation order),")
    print("  but their timestamp names are older, so the normal sync skips them:")
    for name in names:
        print(f"    {name}")
    print("  Cause: the source clock was ahead when the floor snapshot was created.")
    print("  Fix the source clock, then back up each listed snapshot explicitly, for example:")
    print(f"    ts-btrfs sync --config <config> --run --snapshot {names[-1]}")
    print("  Snapshots created after the clock passes the floor time are synced normally again.")
    _human_rule("----")


def sync_once(config: AppConfig, state: dict, *, dry_run: bool, limit: int | None = None, only_snapshot: str | None = None, only_missing: bool = True) -> SyncRunSummary:
    """Run one sync pass.

    A sync pass processes source snapshots oldest-to-newest. After every
    successful subvolume receive, state.json is updated immediately. That is how
    later snapshots in the same run can become incremental.
    """


    if dry_run:
        print("Strict dry-run: destination preparation is skipped; no target directories or internal metadata directories are created/changed.")
        _human_rule("----")

    # Create one source runner. In ssh mode it wraps SSH; in local mode it runs
    # the same source-side sudo+btrfs/timeshift commands locally and skips SSH.
    source = SourceRunner.from_config(config)
    startup_inventory: inventory.SourceInventory | None = None
    if source.uses_ssh:
        # ONE SSH session instead of three: it proves the connection (and that no
        # login banner pollutes output), runs the source path preflight, and only
        # when every source path check passed, reads the full source inventory.
        # It runs at the same point as the old connection test, so the source is
        # still verified before anything is prepared on the backup side.
        path_check_script, cache_path_invalid = preflight.source_path_check_script(config, dry_run=dry_run)
        startup = inventory.build_source_inventory_with_startup_checks(
            source,
            snapshot_root=config.source.snapshot_root,
            cache_root=config.source.cache_root,
            sudo=config.source.sudo,
            btrfs_command=config.source.btrfs_command,
            timeshift_command=config.source.timeshift_command,
            path_check_script=path_check_script,
            required=True,
        )
        source_path_results = preflight.parse_source_path_checks(
            config, source.location, startup.path_check_returncode, startup.path_check_stdout, "",
            cache_path_invalid=cache_path_invalid,
        )
        startup_inventory = startup.inventory
        print("SSH: one session checked the connection and the source paths and read the source inventory.")
    else:
        source_path_results = None
        print("Source mode: local; SSH setup/test skipped. Source commands run on this machine.")
        _human_rule("----")

    # Before Timeshift creates a fresh on-demand snapshot, before source cache
    # snapshots are created, and before any send/receive pipeline starts,
    # preflight verifies required roots. In real-run mode, missing configured
    # roots are created here first; if creation or Btrfs verification fails, the
    # exact configured path is reported as a hard error. In SSH mode the source
    # checks above already ran; this adds the local destination checks.
    preflight.check_required_sync_paths(config, source, dry_run=dry_run, source_results=source_path_results)

    if not dry_run:
        prepare_destination(config)

    destination_snapshots_root = config.destination.target_root / "snapshots"
    destination_index = inventory.build_local_btrfs_index(
        destination_snapshots_root,
        sudo=config.destination.sudo,
        btrfs_command=config.destination.btrfs_command,
        include_root=True,
    )
    _validate_destination_snapshot_layout(config, destination_index)
    destination_empty_at_start = not _destination_has_existing_snapshots(config)

    def load_source_inventory(reason: str) -> tuple[inventory.SourceInventory, dict[str, SnapshotMeta]]:
        """Build and report one coherent source inventory generation."""

        nonlocal startup_inventory
        if startup_inventory is not None:
            # Read moments ago in the SSH startup session; nothing has changed
            # on the source since (only local destination checks ran).
            built_inventory, startup_inventory = startup_inventory, None
            print(f"Using the source inventory read in the SSH startup session ({reason}).")
            return built_inventory, _snapshots_from_source_inventory(config, source, built_inventory)
        print(f"Reading one combined source inventory ({reason})...")
        built_inventory = inventory.build_source_inventory(
            source,
            snapshot_root=config.source.snapshot_root,
            cache_root=config.source.cache_root,
            sudo=config.source.sudo,
            btrfs_command=config.source.btrfs_command,
            timeshift_command=config.source.timeshift_command,
            required=True,
        )
        snapshots = _snapshots_from_source_inventory(config, source, built_inventory)
        return built_inventory, snapshots

    source_inventory, source_by_name = load_source_inventory("initial Timeshift/snapshot/cache scan")
    snapshot_root_btrfs_index = source_inventory.snapshot_index
    source_cache_index = source_inventory.cache_index
    _human_blank()
    print("SOURCE INDEX CACHE")
    if snapshot_root_btrfs_index.root_missing:
        print(f"  source snapshots: missing or not listable; indexed 0 subvolumes below {snapshot_root_btrfs_index.root}")
    else:
        print(f"  source snapshots: indexed {len(snapshot_root_btrfs_index.by_path)} subvolume(s) below {snapshot_root_btrfs_index.root}")
    print(
        f"  Timeshift metadata: captured {len(source_inventory.snapshot_info_json)} info.json file(s) "
        "inside the same source inventory request"
    )
    if source_inventory.snapshot_info_errors:
        print(f"  Timeshift metadata warnings: {len(source_inventory.snapshot_info_errors)} unreadable/missing file(s)")
    if source_cache_index is None:
        print("  source cache: disabled; no source.cache_root configured")
    elif source_cache_index.root_missing:
        print(f"  source cache: missing or not listable; indexed 0 subvolumes below {source_cache_index.root}")
    else:
        print(f"  source cache: indexed {len(source_cache_index.by_path)} subvolume(s) below {source_cache_index.root}")
    if destination_index.root_missing:
        print(f"  destination:  missing or not listable; indexed 0 subvolumes below {destination_index.root}")
    else:
        print(f"  destination:  indexed {len(destination_index.by_path)} subvolume(s) below {destination_index.root}")
    print("  purpose:      reuse per-run path/UUID lookups instead of repeated source btrfs probes")
    _human_rule("----")

    _human_blank()
    print(
        "Discovery verification: bulk metadata is already loaded for every configured source path."
        if config.source.verify_subvolumes_at_discovery
        else "Discovery verification: bulk metadata is loaded once; missing paths are handled from the inventory and refreshed only after source change/failure."
    )
    print("SSH policy: Timeshift list, all readable per-snapshot info.json files, snapshot_root metadata, and cache_root metadata came from one source inventory command.")
    _human_rule("----")

    before_manual_snapshot_names = set(source_by_name)

    state_empty_at_start = not state.get("snapshots")
    if not destination_empty_at_start:
        from .reconciliation import refresh_repository_indexes
        destination_index, destination_records = refresh_repository_indexes(
            config, source, source_inventory, destination_index=destination_index,
        )
        _validate_destination_snapshot_layout(config, destination_index)
        source_cache_index = source_inventory.cache_index
        snapshot_root_btrfs_index = source_inventory.snapshot_index
        _recover_state_from_existing_destination(
            config, source, state, source_by_name, dry_run=dry_run,
            source_cache_index=source_cache_index, source_snapshot_index=snapshot_root_btrfs_index,
            destination_index=destination_index, destination_records=destination_records,
        )

    # A destination that was already populated when this run started must have a
    # complete UUID-confirmed source/destination anchor before snapshot recovery
    # may delete partial destination versions. This also prevents cleanup from
    # making an existing destination look empty and enabling a full send later.
    confirmed_existing_floor_name: str | None = None
    confirmed_existing_floor_reason = "destination was empty at run start"
    if not destination_empty_at_start:
        confirmed_existing_floor_name, confirmed_existing_floor_reason = _find_confirmed_sync_floor(
            config,
            source,
            state,
            source_by_name,
            source_cache_index=source_cache_index,
            source_snapshot_index=snapshot_root_btrfs_index,
            destination_index=destination_index,
        )
        if not confirmed_existing_floor_name:
            raise SyncError(
                "Source and destination do not match in any complete UUID-confirmed snapshot. "
                "The destination was not empty when this run started, so the app refuses to "
                "delete/recover destination snapshot versions or start a full send. Use an "
                "empty/separate target_root for a new full backup, or restore/repair state.json "
                "and the exact source cache so a source snapshot UUID matches a destination "
                "Received UUID.\n\n"
                f"Match check: {confirmed_existing_floor_reason}"
            )

    stale_recovered = _recover_stale_state_snapshots_missing_from_source(
        config,
        source,
        state,
        source_by_name,
        dry_run=dry_run,
        source_cache_index=source_cache_index,
        destination_index=destination_index,
    )
    if stale_recovered:
        print(f"Recovered {stale_recovered} stale incomplete state snapshot(s) before manual-snapshot checks.")
        _human_rule("----")

    _verify_sync_viability_before_manual_snapshot(
        config,
        source,
        state,
        source_by_name,
        destination_empty_at_start=destination_empty_at_start,
        only_snapshot=only_snapshot,
        only_missing=only_missing,
        source_cache_index=source_cache_index,
        source_snapshot_index=snapshot_root_btrfs_index,
        destination_index=destination_index,
    )

    created_manual_snapshot = _maybe_create_manual_snapshot(
        config,
        source,
        state=state,
        source_by_name=source_by_name,
        dry_run=dry_run,
        only_snapshot=only_snapshot,
        source_cache_index=source_cache_index,
        source_snapshot_index=snapshot_root_btrfs_index,
        destination_index=destination_index,
    )
    if created_manual_snapshot:
        # Timeshift reported success. The new on-demand snapshot must now be
        # in its list (tag O, with the app marker); every re-read waits while
        # Timeshift is busy. Not appearing is an error, never a warning.
        created_names: list[str] = []
        for check in range(1, MANUAL_SNAPSHOT_VERIFY_CHECKS + 1):
            source_inventory, source_by_name = load_source_inventory(
                "after manual snapshot creation" if check == 1 else f"manual snapshot check {check}"
            )
            snapshot_root_btrfs_index = source_inventory.snapshot_index
            source_cache_index = source_inventory.cache_index
            created_names = _new_manual_snapshot_names(config, source_by_name, before_manual_snapshot_names)
            if created_names or check == MANUAL_SNAPSHOT_VERIFY_CHECKS:
                break
            print(f"  new on-demand snapshot not listed yet; checking again in {MANUAL_SNAPSHOT_VERIFY_WAIT_SECONDS} seconds "
                  f"(check {check} of {MANUAL_SNAPSHOT_VERIFY_CHECKS})")
            time.sleep(MANUAL_SNAPSHOT_VERIFY_WAIT_SECONDS)
        if not created_names:
            other_new = sorted(set(source_by_name) - before_manual_snapshot_names)
            raise SyncError(
                "Timeshift reported that it created the on-demand snapshot, but no new snapshot with tag O"
                + f" and the comment {config.manual_snapshot.comment!r}"
                + f" appeared in `timeshift --list` after {MANUAL_SNAPSHOT_VERIFY_CHECKS} checks "
                f"over {(MANUAL_SNAPSHOT_VERIFY_CHECKS - 1) * MANUAL_SNAPSHOT_VERIFY_WAIT_SECONDS} seconds."
                + (f" Other new snapshots: {', '.join(other_new)}." if other_new else "")
                + " Nothing was sent. Check the Timeshift log on the source."
            )
        _human_blank()
        print("MANUAL SNAPSHOT SYNC ORDER")
        print(f"  confirmed new on-demand snapshot: {', '.join(created_names)}")
        print("  sending rule: no special early send; snapshots are processed in normal oldest-to-newest order")
        _human_rule("----")

    refreshed_metadata = refresh_state_metadata_and_report(state, source_by_name.values(), config.state_file, dry_run=dry_run)
    if refreshed_metadata:
        _human_rule("----")


    sync_floor_name: str | None = None
    if not destination_empty_at_start and not only_snapshot:
        sync_floor_name = confirmed_existing_floor_name
        sync_floor_reason = confirmed_existing_floor_reason
        print(f"Sync floor: confirmed {sync_floor_name} ({sync_floor_reason})")
        print("Source snapshots older than or equal to this floor are skipped, so pruned destination snapshots are not re-sent.")
        _human_rule("----")

    progress = SnapshotProgress()
    processed_names: set[str] = set()
    transferred = 0

    def pending_snapshot_names(queue: list[SnapshotMeta]) -> list[str]:
        """Count only dates needing sends, respecting floor, completed work and limit.

        Uses existing state/path checks and metadata only, without measuring a
        stream. The historical --limit applies at date boundaries to payload
        count; one multi-payload date can cross that limit and still counts once.
        """
        pending = []
        payload_count = transferred
        for item in queue:
            if item.name in progress.completed or item.name in processed_names:
                continue
            if sync_floor_name and item.name <= sync_floor_name:
                continue
            if _snapshot_state_is_complete_with_destination(config, state, item.name):
                continue
            if limit is not None and payload_count >= limit:
                break
            pending.append(item.name)
            payload_count += len(config.source.subvolumes)
        return pending

    def build_snapshot_queue(*, require_requested_snapshot: bool) -> list[SnapshotMeta]:
        """Build one pure oldest-to-newest sync plan, then return its snapshot queue."""

        if only_snapshot:
            selected = source_by_name.get(only_snapshot)
            if selected is None:
                if require_requested_snapshot:
                    raise SyncError(f"Source snapshot not found: {only_snapshot}")
                selected_snapshots: list[SnapshotMeta] = []
            else:
                selected_snapshots = [selected]
        else:
            selected_snapshots = _snapshots_in_sync_order(
                _select_initial_sync_snapshots(config, source_by_name, state=state)
            )

        plan = plan_sync_queue(
            source_by_name,
            [snapshot.name for snapshot in selected_snapshots],
            config.source.subvolumes,
        )
        ordered_names: list[str] = []
        for action in plan.actions:
            if action.snapshot and action.snapshot not in ordered_names:
                ordered_names.append(action.snapshot)
        queue = [source_by_name[name] for name in ordered_names if name in source_by_name
                 and name not in progress.completed and name not in processed_names]
        progress.replan(pending_snapshot_names(queue))
        if not dry_run:
            from .retention import forecast_cleanup
            forecast_cleanup(config, state, source_by_name, source_cache_index,
                             destination_index, progress.pending)
        return queue

    snapshot_queue = build_snapshot_queue(require_requested_snapshot=True)
    already_synced = 0
    sync_events: list[dict] = []

    # Tracks source parent paths that were successfully sent and received during
    # this run. When verify_incremental_parent_once_per_run is true, those freshly
    # created paths can be reused as the next parent without re-reading metadata.
    # Parent paths from previous runs are still validated against destination
    # received_uuid before use.
    trusted_parent_send_paths: set[str] = set()

    skipped_by_floor_names: set[str] = set()
    counted_already: set[tuple[str, str]] = set()
    source_change_retries: dict[tuple[str, str], int] = {}

    def recover_from_source_inventory_change(
        *,
        failed_snapshot: SnapshotMeta,
        subvolume_name: str,
        refreshed_inventory: inventory.SourceInventory,
        refreshed_source_by_name: dict[str, SnapshotMeta],
        required_changes: list[str],
        inventory_changes: list[str],
        operation: str,
        original_error: Exception,
    ) -> None:
        """Recover one failed snapshot version and rebuild all source lists.

        Recovery is deliberately snapshot-wide because configured subvolumes
        such as ``@`` and ``@home`` must remain one Timeshift date version. The
        helper also removes in-run success accounting for that version because
        recovery deletes its cache, destination paths, and state entries before
        the rebuilt oldest-to-newest queue is evaluated again.
        """

        nonlocal source_inventory
        nonlocal source_by_name
        nonlocal snapshot_root_btrfs_index
        nonlocal source_cache_index
        nonlocal snapshot_queue
        nonlocal transferred
        nonlocal already_synced

        retry_key = (failed_snapshot.name, subvolume_name)
        retry_number = source_change_retries.get(retry_key, 0) + 1
        source_change_retries[retry_key] = retry_number

        _human_blank()
        print("SOURCE INVENTORY CHANGED DURING TRANSFER PREPARATION" if operation != "send/receive" else "SOURCE INVENTORY CHANGED DURING TRANSFER")
        print(f"  failed item: {failed_snapshot.name}/{subvolume_name}")
        print(f"  operation:   {operation}")
        retry_limit = config.source.source_change_retry_count
        print(f"  retry event: {retry_number}")
        print(f"  retry limit: {retry_limit}")
        print("  required path change(s):")
        for change in required_changes:
            print(f"    - {change}")
        if inventory_changes:
            print("  complete inventory difference:")
            for change in inventory_changes:
                print(f"    - {change}")

        if retry_number > retry_limit:
            print("  action:      stop; automatic source-change retry limit was already exhausted")
            _human_rule("---")
            raise SyncError(
                "Source Timeshift/cache metadata kept changing while work was in progress and the automatic "
                f"retry limit was exhausted for {failed_snapshot.name}/{subvolume_name}. "
                f"Configured source.source_change_retry_count={config.source.source_change_retry_count}.\n\n"
                + "\n".join(required_changes)
            ) from original_error

        print("  action:      clean the incomplete snapshot version, rebuild all source lists, and continue oldest-to-newest")
        _human_rule("---")

        source_inventory = refreshed_inventory
        source_by_name = refreshed_source_by_name
        snapshot_root_btrfs_index = source_inventory.snapshot_index
        source_cache_index = source_inventory.cache_index
        restart_snapshot_version(
            failed_snapshot,
            subvolume_name,
            reason=f"required source path changed during {operation}: " + "; ".join(required_changes),
        )

    def restart_snapshot_version(failed_snapshot: SnapshotMeta, subvolume_name: str, *, reason: str) -> None:
        """Delete one snapshot version's cache/destination/state traces, rebuild lists, restart the queue.

        Shared by source changes during transfer and by a receive that could
        not be proven (Received UUID not matching the send stream). The caller
        has already loaded the current source inventory.
        """

        nonlocal source_inventory
        nonlocal source_by_name
        nonlocal snapshot_root_btrfs_index
        nonlocal source_cache_index
        nonlocal snapshot_queue
        nonlocal transferred
        nonlocal already_synced

        refreshed_snapshot = source_by_name.get(failed_snapshot.name)
        source_still_exists = bool(
            refreshed_snapshot
            and all(
                snapshot_root_btrfs_index.meta(
                    _expected_original_source_path(config, failed_snapshot.name, required_name)
                )
                for required_name in config.source.subvolumes
            )
        )

        progress.invalidate(failed_snapshot.name)
        removed_events = [event for event in sync_events if event.get("snapshot") == failed_snapshot.name]
        removed_transfers = sum(1 for event in removed_events if event.get("status") == "synced")
        if removed_events:
            sync_events[:] = [event for event in sync_events if event.get("snapshot") != failed_snapshot.name]
        if removed_transfers:
            transferred = max(0, transferred - removed_transfers)
            print(f"  accounting:  removed {removed_transfers} prior in-run success event(s) because recovery deletes the whole snapshot version")
        counted_already.difference_update(
            key for key in tuple(counted_already) if key[0] == failed_snapshot.name
        )
        already_synced = len(counted_already)

        _recover_snapshot_version(
            config,
            source,
            state,
            failed_snapshot.name,
            reason=reason,
            source_still_exists=source_still_exists,
            dry_run=False,
            source_cache_index=source_cache_index,
            destination_index=destination_index,
        )

        # Recovery changed source.cache_root and destination.target_root. Rebuild
        # the complete combined source inventory once more so parent comparison
        # and the restarted queue never use pre-cleanup metadata.
        source_inventory, source_by_name = load_source_inventory(
            f"after recovery cleanup for {failed_snapshot.name}/{subvolume_name}"
        )
        snapshot_root_btrfs_index = source_inventory.snapshot_index
        source_cache_index = source_inventory.cache_index
        trusted_parent_send_paths.intersection_update(
            path for path in tuple(trusted_parent_send_paths) if source_inventory.meta(path) is not None
        )
        snapshot_queue = build_snapshot_queue(require_requested_snapshot=False)
        print(f"  rebuilt queue: {len(snapshot_queue)} snapshot(s) currently available")
        print("  continuation:  restarting queue evaluation; surviving completed destination/state entries will be skipped")
        _human_rule("---")

    receive_verify_retries: dict[tuple[str, str], int] = {}

    def recover_from_unverified_receive(failed_snapshot: SnapshotMeta, subvolume_name: str, *, problem: str, dest_path: Path) -> None:
        """Never record an unproven receive: clean the version and send it again, once.

        ``btrfs receive`` exited 0, but the received payload's Received UUID
        could not be proven equal to the send stream UUID. The version is
        cleaned up and re-sent within this run; a second unproven receive of
        the same payload stops the run.
        """

        nonlocal source_inventory
        nonlocal source_by_name
        nonlocal snapshot_root_btrfs_index
        nonlocal source_cache_index

        retry_key = (failed_snapshot.name, subvolume_name)
        attempt = receive_verify_retries.get(retry_key, 0) + 1
        receive_verify_retries[retry_key] = attempt
        _human_blank()
        print("RECEIVED PAYLOAD NOT VERIFIED")
        print(f"  item:        {failed_snapshot.name}/{subvolume_name}")
        print(f"  destination: {dest_path}")
        print(f"  problem:     {problem}")
        print(f"  attempt:     {attempt} of {RECEIVE_VERIFY_ATTEMPTS}")
        if attempt >= RECEIVE_VERIFY_ATTEMPTS:
            print("  action:      stop; the payload was NOT recorded as synced")
            _human_rule("---")
            raise SyncError(
                "Btrfs send/receive exited successfully, but the received payload could not be verified "
                f"after {RECEIVE_VERIFY_ATTEMPTS} attempt(s); it was NOT recorded as synced:\n"
                f"  destination: {dest_path}\n"
                f"  problem:     {problem}\n"
                "The incomplete destination path is handled by cleanup_incomplete_receive on the next sync."
            )
        print("  action:      delete this snapshot version's incomplete copy, rebuild the lists and send it again")
        _human_rule("---")
        source_inventory, source_by_name = load_source_inventory(
            f"after unverified receive {failed_snapshot.name}/{subvolume_name}"
        )
        snapshot_root_btrfs_index = source_inventory.snapshot_index
        source_cache_index = source_inventory.cache_index
        restart_snapshot_version(failed_snapshot, subvolume_name, reason=f"received payload not verified: {problem}")

    while snapshot_queue:
        snapshot = snapshot_queue.pop(0)
        expected = list(config.source.subvolumes)

        # Backfill or refresh metadata for every complete destination snapshot
        # still present in the current source inventory, including snapshots at
        # or below the prune-safe sync floor.
        if _snapshot_state_is_complete_with_destination(config, state, snapshot.name):
            _sync_snapshot_info_json(
                config,
                source_inventory,
                snapshot.name,
                dry_run=dry_run,
            )

        if sync_floor_name and snapshot.name <= sync_floor_name:
            skipped_by_floor_names.add(snapshot.name)
            processed_names.add(snapshot.name)
            continue

        if only_missing and snapshot_is_synced(state, snapshot.name, expected):
            if _snapshot_destination_paths_exist(config, snapshot.name, expected):
                for subvolume_name in expected:
                    counted_already.add((snapshot.name, subvolume_name))
                already_synced = len(counted_already)
                processed_names.add(snapshot.name)
                continue
            print(f"Snapshot {snapshot.name}: state says synced, but at least one destination path is missing; recovering the whole date version before retry.")
            _human_blank()
        if limit is not None and transferred >= limit:
            break

        progress.current(snapshot.name)
        report_phase("transfer")
        _require_snapshot_info_json(source_inventory, snapshot.name)
        target_dir = _target_snapshot_dir(config, snapshot.name)
        print(f"Snapshot {snapshot.name} tags={''.join(snapshot.tags) or '-'}")
        _human_blank()
        if dry_run:
            print(f"  would ensure destination date Btrfs subvolume: {target_dir}")
            print(f"  info.json: would create or refresh {target_dir / 'info.json'} after all configured subvolumes succeed")
            _human_blank()

        if not _prepare_snapshot_for_transfer_or_recover(
            config,
            source,
            state,
            snapshot,
            dry_run=dry_run,
            source_cache_index=source_cache_index,
            source_snapshot_index=snapshot_root_btrfs_index,
            destination_index=destination_index,
        ):
            processed_names.add(snapshot.name)
            progress.drop(snapshot.name)
            continue

        for subvol_name in config.source.subvolumes:
            # Incomplete destination cleanup is intentionally performed here,
            # inside the already sorted snapshot loop. This matters for failed
            # on-demand snapshots too: the app does not jump them ahead or
            # handle them specially. It deletes only the partial destination
            # path for the current snapshot/subvolume, then sends it when the
            # normal oldest-to-newest order reaches that exact item.
            subvolume = snapshot.subvolumes.get(subvol_name)
            if not subvolume:
                continue
            progress.current(snapshot.name, subvol_name)
            dest_path = _dest_subvolume_path(config, snapshot.name, subvol_name)
            already = state.get("snapshots", {}).get(snapshot.name, {}).get("subvolumes", {}).get(subvol_name)
            if already and already.get("status") == "ok" and dest_path.exists():
                counted_already.add((snapshot.name, subvol_name))
                already_synced = len(counted_already)
                print(f"  {subvol_name}: already synced")
                _human_blank()
                continue
            if dest_path.exists() and not dry_run:
                if state_empty_at_start:
                    raise SyncError(
                        "Destination subvolume exists but state.json was missing/empty and this "
                        "subvolume could not be adopted by exact UUID match. Refusing to delete it "
                        "as an incomplete receive because it may be a valid backup. Inspect or move "
                        "the existing path, or restore the matching state/source cache before retrying:\n"
                        f"  {dest_path}"
                    )
                _cleanup_incomplete_destination_receive(config, dest_path, subvol_name, destination_index)

            parent_name, parent_send_path = _select_parent(
                config,
                source,
                state,
                source_by_name,
                snapshot,
                subvol_name,
                dry_run=dry_run,
                trusted_parent_send_paths=trusted_parent_send_paths,
                allow_full_seed=destination_empty_at_start,
                source_cache_index=source_cache_index,
                source_snapshot_index=snapshot_root_btrfs_index,
                destination_index=destination_index,
            )
            if dry_run:
                current_send_path = _preview_send_path(config, snapshot.name, subvolume)
            else:
                inventory_before_prepare = source_inventory
                try:
                    current_send_path = _ensure_source_send_path(
                        config,
                        source,
                        snapshot.name,
                        subvolume,
                        source_cache_index,
                        snapshot_root_btrfs_index,
                    )
                except Exception as prepare_exc:
                    try:
                        refreshed_inventory, refreshed_source_by_name = load_source_inventory(
                            f"after failed send-path preparation {snapshot.name}/{subvol_name}"
                        )
                    except Exception as refresh_exc:
                        raise SyncError(
                            "Send-path preparation failed and the source inventory could not be rebuilt. "
                            "The app cannot safely decide whether a Timeshift/cache path disappeared.\n\n"
                            f"Preparation error: {prepare_exc}\n"
                            f"Inventory refresh error: {refresh_exc}"
                        ) from prepare_exc

                    inventory_changes = inventory.describe_source_inventory_changes(
                        inventory_before_prepare,
                        refreshed_inventory,
                    )
                    sibling_paths = tuple(
                        (
                            f"snapshot sibling {required_name}",
                            _expected_original_source_path(config, snapshot.name, required_name),
                        )
                        for required_name in config.source.subvolumes
                        if required_name != subvol_name
                    )
                    required_changes = _required_pipeline_source_changes(
                        inventory_before_prepare,
                        refreshed_inventory,
                        current_path=subvolume.path,
                        parent_path=parent_send_path,
                        additional_paths=sibling_paths,
                    )
                    cache_candidate = _preview_send_path(config, snapshot.name, subvolume)
                    if (
                        cache_candidate != subvolume.path
                        and inventory_before_prepare.meta(cache_candidate) is None
                        and refreshed_inventory.meta(cache_candidate) is not None
                    ):
                        required_changes.append(
                            f"send-cache target appeared concurrently: {cache_candidate}"
                        )

                    if required_changes:
                        recover_from_source_inventory_change(
                            failed_snapshot=snapshot,
                            subvolume_name=subvol_name,
                            refreshed_inventory=refreshed_inventory,
                            refreshed_source_by_name=refreshed_source_by_name,
                            required_changes=required_changes,
                            inventory_changes=inventory_changes,
                            operation="send-path/cache preparation",
                            original_error=prepare_exc,
                        )
                        break

                    if inventory_changes:
                        _human_blank()
                        print("SOURCE INVENTORY CHANGED, BUT NOT THE FAILED PREPARATION PATHS")
                        for change in inventory_changes:
                            print(f"  - {change}")
                        print("  action: unrelated churn is not a source-change retry reason; preserving the existing one-time cache cleanup/retry policy")
                        _human_rule("---")

                    # Preserve the existing one-time cleanup/retry behavior for a
                    # cache/probe failure when all required source identities are
                    # unchanged. Use the newly rebuilt inventory rather than stale
                    # per-path metadata, then let a second failure propagate.
                    source_inventory = refreshed_inventory
                    source_by_name = refreshed_source_by_name
                    snapshot_root_btrfs_index = source_inventory.snapshot_index
                    source_cache_index = source_inventory.cache_index
                    refreshed_snapshot = source_by_name.get(snapshot.name)
                    if refreshed_snapshot is None:
                        raise prepare_exc
                    snapshot = refreshed_snapshot
                    found, missing = _refresh_snapshot_source_subvolumes_live(
                        config,
                        source,
                        snapshot,
                        snapshot_root_btrfs_index,
                    )
                    if missing:
                        raise prepare_exc
                    snapshot.subvolumes = found
                    _recover_snapshot_version(
                        config,
                        source,
                        state,
                        snapshot.name,
                        reason=f"send-cache creation/probe failed while source identities remained unchanged: {prepare_exc}",
                        source_still_exists=True,
                        dry_run=False,
                        source_cache_index=source_cache_index,
                        destination_index=destination_index,
                    )
                    source_inventory, source_by_name = load_source_inventory(
                        f"after unchanged-source preparation recovery for {snapshot.name}/{subvol_name}"
                    )
                    snapshot_root_btrfs_index = source_inventory.snapshot_index
                    source_cache_index = source_inventory.cache_index
                    snapshot = source_by_name.get(snapshot.name) or snapshot
                    subvolume = snapshot.subvolumes[subvol_name]
                    current_send_path = _ensure_source_send_path(
                        config,
                        source,
                        snapshot.name,
                        subvolume,
                        source_cache_index,
                        snapshot_root_btrfs_index,
                    )
            mode = "incremental" if parent_send_path else "full"

            if dry_run:
                _record_sync_event(
                    sync_events,
                    mode=mode,
                    snapshot=snapshot,
                    subvolume_name=subvol_name,
                    source_path=current_send_path,
                    destination_path=dest_path,
                    parent_name=parent_name,
                    parent_send_path=parent_send_path,
                    status="planned",
                )
                parent_text = f" parent={parent_name}" if parent_name else ""
                print(f"  {subvol_name}: would {mode} send{parent_text}")
                print()
                print(f"    source: {current_send_path}")
                print(f"    source-kind: {_send_path_kind_text(config, current_send_path, subvolume.path)}")
                print()
                print(f"    dest:   {dest_path}")
                if parent_name:
                    print()
                    print("    safety: real run verifies the selected parent send_path or original source UUID against destination received_uuid")
                if config.stream.transfer_size_check:
                    print()
                    print(
                        "    size-check: real run would "
                        f"{config.stream.transfer_size_mode} measure this {mode} send and require "
                        f"the result + {config.stream.transfer_size_safety_margin} safety margin "
                        "to fit within destination Btrfs Free (estimated)"
                    )
                if config.stream.use_mbuffer:
                    print()
                    print(f"    stream: would use {' '.join(config.stream.command() or [])}")
                if config.stream.btrfs_verbose:
                    print()
                    print("    btrfs: would add -v to send/receive and show operation output live")
                _human_rule("---")
                continue

            # Save the exact path that will be streamed. After receive, state is
            # updated with both original-source and send-path UUID metadata so a
            # later run can establish a prune-safe high-watermark without keeping
            # tombstones for every deleted destination snapshot.

            source_btrfs = BtrfsOps(
                CommandEndpoint.for_source(source), config.source.sudo, config.source.btrfs_command
            )
            destination_btrfs = BtrfsOps(
                CommandEndpoint.local(), config.destination.sudo, config.destination.btrfs_command
            )

            # Capacity preflight happens before the destination date container is
            # created. Exact mode generates the same stream once on the source
            # endpoint and counts it there; only the byte count crosses SSH.
            transfer_size_measurement = _transfer_size_preflight(
                config,
                source_btrfs,
                destination_btrfs,
                snapshot_name=snapshot.name,
                subvolume_name=subvol_name,
                current_path=current_send_path,
                parent_path=parent_send_path,
            )

            # Create the local receive directory only after parent selection and
            # transfer-size capacity approval. This prevents an empty in-progress
            # directory from being mistaken as an existing backup by the safety guard.
            target_dir = _ensure_destination_snapshot_subvolume(config, snapshot.name, destination_index)
            _human_blank()
            print(f"  {subvol_name}: {mode} send/receive")
            print(f"    source-kind: {_send_path_kind_text(config, current_send_path, subvolume.path)}")
            # Build source send command. If parent_send_path is set, btrfs send
            # receives `-p <parent>` and sends an incremental stream.
            send_cmd = source_btrfs.send_command(
                current_send_path,
                parent_path=parent_send_path,
                compressed_data=config.source.send_compressed_data,
                proto=config.source.send_proto,
                verbose=config.stream.btrfs_verbose,
            )

            # Build local receive command. Destination compression is left to
            # the filesystem mount/property policy outside this app.
            receive_cmd = destination_btrfs.receive_command(
                target_dir, verbose=config.stream.btrfs_verbose
            )

            # Optional mbuffer is inserted as the middle command. Password auth
            # environment is passed to the source side so streamed sends work
            # with sshpass in SSH mode. Local mode uses no extra environment.
            inventory_before_send = source_inventory
            try:
                pipeline_result = stream_pipeline(
                    send_cmd,
                    receive_cmd,
                    middle_cmd=config.stream.command(),
                    verbose=True,
                    left_env=source.environment(),
                    # If stream.btrfs_verbose is enabled, let Btrfs operation
                    # output appear live in the terminal. mbuffer remains the real
                    # byte/throughput progress display.
                    passthrough_right_stdout=config.stream.btrfs_verbose,
                    progress_callback=transfer_reporter(),
                    progress_interval=config.mqtt_monitor.progress_interval,
                )
            except CommandError as pipeline_exc:
                terminal_receive_reason = _terminal_destination_receive_failure_reason(pipeline_exc)
                if terminal_receive_reason:
                    _human_blank()
                    print("DESTINATION RECEIVE FAILURE")
                    print(f"  primary error: {terminal_receive_reason}")
                    print(f"  destination:   {config.destination.target_root}")
                    print("  action:        stop immediately; source-change recovery will not run")
                    _human_rule("---")
                    raise SyncError(
                        "Local Btrfs receive failed with a destination-side storage error. "
                        "Automatic source-change recovery is intentionally not attempted because recreating "
                        "source cache snapshots cannot fix this failure.\n\n"
                        f"Reason: {terminal_receive_reason}.\n"
                        f"Destination root: {config.destination.target_root}\n"
                        "The failed destination version is left incomplete and will be handled by the existing "
                        "cleanup_incomplete_receive recovery on the next sync after the destination problem is fixed.\n"
                        "Check destination capacity with `df -h` and `btrfs filesystem usage` (including Btrfs "
                        "metadata allocation), then rerun the sync."
                    ) from pipeline_exc

                try:
                    refreshed_inventory, refreshed_source_by_name = load_source_inventory(
                        f"after failed transfer {snapshot.name}/{subvol_name}"
                    )
                except Exception as refresh_exc:
                    raise SyncError(
                        "The send/receive pipeline failed and the source inventory could not be rebuilt. "
                        "The app cannot safely decide whether a Timeshift/cache parent disappeared.\n\n"
                        f"Pipeline error: {pipeline_exc}\n"
                        f"Inventory refresh error: {refresh_exc}"
                    ) from pipeline_exc

                exact_revalidation = _revalidate_missing_required_pipeline_paths(
                    config,
                    source,
                    inventory_before_send,
                    refreshed_inventory,
                    current_path=current_send_path,
                    parent_path=parent_send_path,
                )
                if exact_revalidation:
                    _human_blank()
                    print("REQUIRED SOURCE PATH REVALIDATION AFTER PIPELINE FAILURE")
                    for note in exact_revalidation:
                        print(f"  - {note}")
                    _human_rule("---")

                inventory_changes = inventory.describe_source_inventory_changes(
                    inventory_before_send,
                    refreshed_inventory,
                )
                required_changes = _required_pipeline_source_changes(
                    inventory_before_send,
                    refreshed_inventory,
                    current_path=current_send_path,
                    parent_path=parent_send_path,
                )
                if not required_changes:
                    if inventory_changes:
                        _human_blank()
                        print("SOURCE INVENTORY CHANGED, BUT NOT THE FAILED PIPELINE PATHS")
                        for change in inventory_changes:
                            print(f"  - {change}")
                        print("  action: preserving the original pipeline failure; unrelated snapshot churn is not treated as a retry reason")
                        _human_rule("---")
                    raise

                recover_from_source_inventory_change(
                    failed_snapshot=snapshot,
                    subvolume_name=subvol_name,
                    refreshed_inventory=refreshed_inventory,
                    refreshed_source_by_name=refreshed_source_by_name,
                    required_changes=required_changes,
                    inventory_changes=inventory_changes,
                    operation="send/receive",
                    original_error=pipeline_exc,
                )
                break
            _human_rule("---")

            received_meta = None
            original_meta = None
            send_meta = None
            if dest_path.exists():
                received_meta, _received_error = _read_meta_with_one_retry(
                    lambda: inventory.refresh_path(
                        destination_index, BtrfsOps(CommandEndpoint.local(), config.destination.sudo, config.destination.btrfs_command), dest_path, name=subvol_name
                    ),
                    label="received payload metadata",
                )

            # Save both the original Timeshift source UUID and the exact send-path
            # UUID. When source cache is used, those are different subvolumes. This
            # metadata lets later runs establish a prune-safe high-watermark without
            # maintaining tombstones for every deleted destination snapshot.
            original_meta, _original_error = _read_meta_with_one_retry(
                lambda: _source_meta(
                    config,
                    source,
                    subvolume.path,
                    subvol_name,
                    required=False,
                    source_snapshot_index=snapshot_root_btrfs_index,
                    source_cache_index=source_cache_index,
                ),
                label="Timeshift original metadata",
            )

            def _read_send_meta():
                if source_cache_index is not None and is_under(current_send_path, config.source.cache_root):
                    return source_cache_index.meta(current_send_path) or inventory.refresh_path(
                        source_cache_index, BtrfsOps(CommandEndpoint.for_source(source), config.source.sudo, config.source.btrfs_command), current_send_path, name=subvol_name
                    )
                return _source_meta(
                    config,
                    source,
                    current_send_path,
                    subvol_name,
                    required=False,
                    source_snapshot_index=snapshot_root_btrfs_index,
                    source_cache_index=source_cache_index,
                )

            send_meta, send_error = _read_meta_with_one_retry(_read_send_meta, label="send-side metadata")

            receive_problem = _received_payload_problem(received_meta, send_meta, send_error=send_error)
            if receive_problem:
                recover_from_unverified_receive(snapshot, subvol_name, problem=receive_problem, dest_path=dest_path)
                break

            mark_subvolume_synced(
                state,
                snapshot=snapshot,
                subvolume=subvolume,
                destination_path=dest_path,
                destination_root=config.destination.target_root,
                snapshot_root=config.source.snapshot_root,
                cache_root=config.source.cache_root,
                parent_snapshot=parent_name,
                parent_source_path=parent_send_path,
                send_path=current_send_path,
                received_meta=received_meta,
                original_meta=original_meta,
                send_meta=send_meta,
            )
            save_state(config.state_file, state)
            trusted_parent_send_paths.add(current_send_path)
            transferred_bytes = pipeline_result.transferred_bytes
            transferred_bytes_source = getattr(pipeline_result, "transferred_bytes_source", None) or ("mbuffer" if transferred_bytes is not None else None)
            if (
                transferred_bytes is None
                and transfer_size_measurement is not None
                and transfer_size_measurement.mode == "exact"
            ):
                # The source and parent are read-only and are guarded against
                # identity changes around the send, so an exact preflight is
                # the same Btrfs stream size as the successful real transfer.
                transferred_bytes = transfer_size_measurement.size_bytes
                transferred_bytes_source = "exact-preflight"

            _record_sync_event(
                sync_events,
                mode=mode,
                snapshot=snapshot,
                subvolume_name=subvol_name,
                source_path=current_send_path,
                destination_path=dest_path,
                parent_name=parent_name,
                parent_send_path=parent_send_path,
                status="synced",
                transferred_bytes=transferred_bytes,
                transferred_bytes_source=transferred_bytes_source,
            )

            # Keep every source-side read-only cache snapshot created by this
            # run. Cache snapshots are pruned only by the retention step, using
            # the same keep/delete decision as destination snapshots. This avoids
            # losing the newest common source/destination UUID merely because a
            # short-lived hourly parent was superseded during sync.

            transferred += 1
            progress.payload_done(snapshot.name, subvol_name, transferred_bytes)

        if _snapshot_state_is_complete_with_destination(config, state, snapshot.name):
            _sync_snapshot_info_json(
                config,
                source_inventory,
                snapshot.name,
                dry_run=dry_run,
            )
            if not dry_run:
                processed_names.add(snapshot.name)
                run_status.resolve(f"state-date:{snapshot.name}")
            if not dry_run and snapshot.name in progress.pending:
                progress.complete(snapshot.name)
                if limit is not None and transferred >= limit:
                    progress.replan([])
                else:
                    # A successful date can overlap Timeshift creation/expiry.
                    # Reuse complete inventory/queue builders before the next
                    # date; keep all completed dates in run progress even if
                    # they no longer appear in the current retention selection.
                    report_phase("inventory-refresh")
                    previous_inventory = source_inventory
                    source_inventory, source_by_name = load_source_inventory(
                        f"after completed snapshot {snapshot.name}"
                    )
                    snapshot_root_btrfs_index = source_inventory.snapshot_index
                    source_cache_index = source_inventory.cache_index
                    trusted_parent_send_paths.intersection_update(
                        path for path in tuple(trusted_parent_send_paths)
                        if (before := previous_inventory.meta(path)) is not None
                        and (after := source_inventory.meta(path)) is not None
                        and after.readonly is True
                        and (before.uuid, before.received_uuid, before.parent_uuid)
                        == (after.uuid, after.received_uuid, after.parent_uuid)
                    )
                    snapshot_queue = build_snapshot_queue(require_requested_snapshot=False)

    clock_skew_skipped = _clock_skew_unsynced_snapshots(
        config, state, source_by_name, source_cache_index, sync_floor_name, skipped_by_floor_names,
    )
    if clock_skew_skipped and sync_floor_name:
        _print_clock_skew_warning(config, sync_floor_name, clock_skew_skipped)
    _human_rule("----")
    skipped_by_floor = len(skipped_by_floor_names)
    if skipped_by_floor:
        print(f"Skipped {skipped_by_floor} source snapshot(s) at or below confirmed sync floor.")
    print("No missing subvolumes to sync." if transferred == 0 else f"Synced {transferred} subvolume(s).")
    print()
    return SyncRunSummary(
        transferred=transferred,
        events=sync_events,
        dry_run=dry_run,
        skipped_by_floor=skipped_by_floor,
        already_synced=already_synced,
        snapshot_progress=progress.view(),
        clock_skew_skipped=clock_skew_skipped,
    )
