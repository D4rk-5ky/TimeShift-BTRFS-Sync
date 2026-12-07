"""Timeshift command wrappers and parser for `timeshift --list`."""

from __future__ import annotations

from pathlib import Path
import re
import time
from typing import Callable, TypeVar
from .commands import CommandError, Completed, quote_join, remote_double_quote, sudo_prefix
from .btrfs_ops import BtrfsOps
from .endpoint import CommandEndpoint
from .models import SnapshotMeta, SubvolumeMeta
from .source import SourceRunner

SNAPSHOT_RE = re.compile(r"(?P<name>\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})")
TAG_CHARS = set("HDWMBO")
DELETE_VERIFY_MARKER = "TSBTRFS_TIMESHIFT_DELETE_VERIFY"


TIMESHIFT_RETRY_SECONDS = 60
TIMESHIFT_BUSY_RE = re.compile(
    r"Another instance of this application is running\s*\(PID=(\d+)\)",
    re.IGNORECASE,
)
_Result = TypeVar("_Result")


class TimeshiftBusyError(RuntimeError):
    """Signal Timeshift's startup lock denial, before any command work occurs."""

    def __init__(self, pid: str):
        """Retain the reported PID solely for the normal wait message."""

        self.pid = pid
        super().__init__(f"Timeshift is busy (PID={pid})")


def raise_if_timeshift_busy(returncode: int, stdout: str, stderr: str = "") -> None:
    """Recognize only exit-1 startup lock denial; transport/other errors stay fatal.

    The reported PID is diagnostic only. Never signal that process or modify
    Timeshift locks. A running scheduler job and an open GUI share this lock.
    """

    if returncode == 1:
        text = re.sub(r"\x1b\[[0-9;]*m", "", stdout + "\n" + stderr)
        match = TIMESHIFT_BUSY_RE.search(text)
        if match:
            raise TimeshiftBusyError(match.group(1))


def wait_for_timeshift(operation: Callable[[], _Result], *, label: str) -> _Result:
    """Retry a complete operation every minute only after startup lock denial.

    Discard each failed inventory and rebuild every view on the next attempt.
    No timeout is imposed; Ctrl+C interrupts sleep and existing CLI handling
    unwinds the app lock. Any different failure propagates immediately.
    """

    waited = False
    while True:
        try:
            result = operation()
        except TimeshiftBusyError as exc:
            print(
                f"{label}: Timeshift is busy (PID={exc.pid}). "
                f"Waiting {TIMESHIFT_RETRY_SECONDS} seconds before retrying; Ctrl+C to cancel.",
                flush=True,
            )
            waited = True
            time.sleep(TIMESHIFT_RETRY_SECONDS)
        else:
            if waited:
                print(f"{label}: Timeshift is available; continuing with fresh results.", flush=True)
            return result


def run_source_timeshift_command(source: SourceRunner, command: str) -> Completed:
    """Wait for a single list/create command denied at Timeshift startup.

    Only use this with standalone commands: replaying a delete-plus-list shell
    could repeat a deletion that succeeded before its verification list failed.
    """

    def attempt() -> Completed:
        """Capture one startup result and reject every non-busy command failure."""

        result = source.run(command, check=False, log_stderr=False, mirror_stderr=False)
        raise_if_timeshift_busy(result.returncode, result.stdout, result.stderr)
        if result.returncode != 0:
            raise CommandError(command, result.returncode, result.stdout, result.stderr)
        return result

    return wait_for_timeshift(attempt, label="Source Timeshift")


def timeshift_cmd(sudo: str, timeshift_command: str, args: list[str]) -> str:
    """Build a source-side shell command that invokes sudo+timeshift."""

    return quote_join(sudo_prefix(sudo) + [timeshift_command] + args)


def normalize_tags(text: str | None) -> list[str]:
    """Return unique Timeshift tag letters found in text."""

    tags: list[str] = []
    for ch in (text or "").upper():
        if ch in TAG_CHARS and ch not in tags:
            tags.append(ch)
    return tags


TIMESHIFT_HEADER_RE = re.compile(r"^\s*Num\b.*\bName\b.*\bTags\b.*\bDescription\b")


def _is_tag_token(token: str) -> bool:
    """Return True for one non-empty token made only of distinct Timeshift tag letters."""

    upper = token.upper()
    return bool(upper) and all(ch in TAG_CHARS for ch in upper) and len(set(upper)) == len(upper)


def _split_tags_by_tokens(after: str) -> tuple[list[str], str | None]:
    """Split header-less ``TAGS DESCRIPTION`` text without swallowing tag-like words.

    Timeshift renders tags as single letters separated by spaces (``O B D``).
    Some older renderings used one compact token (``DWM``). Only these two
    shapes are accepted: either a run of single-letter tokens, or exactly one
    compact first token. A later multi-letter word such as ``DB`` in
    ``O DB migration`` therefore stays part of the description.
    """

    tokens = after.split()
    if not tokens or not _is_tag_token(tokens[0]):
        return [], after or None
    if len(tokens[0]) > 1:
        tag_tokens, rest = [tokens[0]], tokens[1:]
    else:
        tag_tokens, rest = [], list(tokens)
        while rest and len(rest[0]) == 1 and _is_tag_token(rest[0]) and rest[0].upper() not in "".join(tag_tokens).upper():
            tag_tokens.append(rest.pop(0))
    return normalize_tags("".join(tag_tokens)), (" ".join(rest) if rest else None)


def parse_timeshift_list(output: str, snapshot_root: str) -> list[SnapshotMeta]:
    """Parse Timeshift snapshot names and tag/comment text.

    ``timeshift --list`` prints a padded grid with a ``Num Name Tags
    Description`` header. When that header is present, its column offsets are
    authoritative: the Tags column cannot absorb words from the Description
    column, so a comment such as ``DB migration`` cannot become tags D and B.
    Output without a header uses conservative token rules.
    """

    snapshots: list[SnapshotMeta] = []
    seen: set[str] = set()
    tags_col: int | None = None
    desc_col: int | None = None
    for line in output.splitlines():
        if TIMESHIFT_HEADER_RE.match(line):
            tags_col = line.index("Tags")
            desc_col = line.index("Description")
            continue
        match = SNAPSHOT_RE.search(line)
        if not match:
            continue
        name = match.group("name")
        if name in seen:
            continue
        seen.add(name)
        tags: list[str] = []
        comment: str | None = None
        parsed = False
        if tags_col is not None and desc_col is not None and match.end() <= tags_col:
            tag_text = line[match.end():desc_col]
            if (all(ch in TAG_CHARS or ch.isspace() for ch in tag_text.upper())
                    and (len(line) <= desc_col or line[desc_col - 1].isspace())):
                tags = normalize_tags(tag_text)
                comment = line[desc_col:].strip() or None
                parsed = True
        if not parsed:
            tags, comment = _split_tags_by_tokens(line[match.end():].strip())
        snapshots.append(SnapshotMeta(name=name, path=str(Path(snapshot_root) / name), tags=tags, comment=comment, created=name))
    return sorted(snapshots, key=lambda s: s.name)


def list_source_snapshots(
    source: SourceRunner,
    *,
    snapshot_root: str,
    subvolumes: list[str],
    sudo: str,
    timeshift_command: str,
    btrfs_command: str,
    include_btrfs_info: bool = True,
    btrfs_index=None,
    timeshift_output: str | None = None,
) -> list[SnapshotMeta]:
    """Discover source snapshots through SSH or local source commands.

    When a bulk Btrfs index for ``snapshot_root`` is supplied, discovery fills
    each configured subvolume from that in-memory metadata. That avoids running
    one ``btrfs subvolume show`` per Timeshift snapshot over SSH. If discovery
    verification is disabled, missing entries are represented by path-only
    metadata and checked later at send time.
    """

    if timeshift_output is None:
        result = run_source_timeshift_command(source, timeshift_cmd(sudo, timeshift_command, ["--list"]))
        timeshift_output = result.stdout
    snapshots = parse_timeshift_list(timeshift_output, snapshot_root)
    for snap in snapshots:
        for subvol in subvolumes:
            path = str(Path(snap.path) / subvol)
            indexed = btrfs_index.meta(path) if btrfs_index is not None else None
            if indexed:
                snap.subvolumes[subvol] = indexed
                continue
            if not include_btrfs_info:
                snap.subvolumes[subvol] = SubvolumeMeta(name=subvol, path=path)
                continue
            meta = BtrfsOps(CommandEndpoint.for_source(source), sudo, btrfs_command).meta(path, name=subvol, required=False)
            if meta:
                snap.subvolumes[subvol] = meta
    return snapshots


def create_remote_manual_snapshot_cmd(sudo: str, timeshift_command: str, comment: str) -> str:
    """Build the Timeshift manual/on-demand snapshot create command.

    Do not pass ``--tags O`` here. Timeshift documents O as the default
    on-demand tag, but several Timeshift versions reject an explicit O tag due
    to a CLI validation bug. Omitting ``--tags`` is both cleaner and safer: a
    plain ``timeshift --create`` snapshot becomes an on-demand snapshot by
    default.

    The comment is intentionally quoted with remote-safe double quotes instead
    of the default single-quote style. That avoids very noisy logged SSH
    commands such as ``'"'"'comment'"'"'`` while still making comments with
    spaces safe for the remote shell.
    """

    base = sudo_prefix(sudo) + [timeshift_command, "--create", "--scripted", "--comments"]
    return quote_join(base) + " " + remote_double_quote(comment)


class TimeshiftSnapshotsPausedError(RuntimeError):
    """Timeshift (26.11 and later) refuses scripted snapshots while snapshots are paused."""


TIMESHIFT_PAUSED_RE = re.compile(r"snapshots are currently paused", re.IGNORECASE)


def create_source_manual_snapshot(source: SourceRunner, *, sudo: str, timeshift_command: str, comment: str) -> None:
    """Create a source Timeshift on-demand snapshot through SSH or locally.

    ``timeshift --create`` returns only after the snapshot and its info.json
    are written (every release 24.01.1 to 26.11.2), or with a failure. Waiting
    for a busy Timeshift is handled by :func:`run_source_timeshift_command`.
    """

    try:
        run_source_timeshift_command(source, create_remote_manual_snapshot_cmd(sudo, timeshift_command, comment))
    except CommandError as exc:
        if TIMESHIFT_PAUSED_RE.search(f"{exc.stdout}\n{exc.stderr}"):
            raise TimeshiftSnapshotsPausedError(
                "Timeshift refused to create the on-demand snapshot because snapshots are paused on the source "
                "(Timeshift's pause/resume setting). No snapshot was created. Resume snapshots in Timeshift, "
                "or disable manual_snapshot for this run."
            ) from exc
        raise


def delete_remote_manual_snapshot_cmd(
    sudo: str,
    timeshift_command: str,
    snapshot_name: str,
) -> str:
    """Build one Timeshift delete command with an in-command verification list.

    Source snapshot retention must never raw-delete paths below
    ``source.snapshot_root``.  The app asks Timeshift to delete the exact
    timestamp instead, then lists Timeshift again in the same source-shell/SSH
    invocation.  This keeps the destructive operation inside Timeshift while
    avoiding a second SSH round trip solely for verification.
    """

    delete_cmd = timeshift_cmd(
        sudo,
        timeshift_command,
        ["--delete", "--snapshot", snapshot_name, "--scripted", "--yes"],
    )
    marker_cmd = quote_join(["printf", "%s\\n", DELETE_VERIFY_MARKER])
    list_cmd = timeshift_cmd(sudo, timeshift_command, ["--list"])
    return f"{delete_cmd} && {marker_cmd} && {list_cmd}"


def delete_source_manual_snapshot(
    source: SourceRunner,
    *,
    snapshot_root: str,
    sudo: str,
    timeshift_command: str,
    snapshot_name: str,
) -> None:
    """Delete one app-created source snapshot through Timeshift and verify it is gone."""

    result = source.run(
        delete_remote_manual_snapshot_cmd(sudo, timeshift_command, snapshot_name),
        mirror_stdout_on_failure=True,
    )
    _before, marker, post_delete_list = result.stdout.partition(DELETE_VERIFY_MARKER)
    if not marker:
        raise RuntimeError(
            f"Timeshift delete verification marker was missing for source snapshot {snapshot_name}"
        )
    remaining = {
        snapshot.name
        for snapshot in parse_timeshift_list(post_delete_list, snapshot_root)
    }
    if snapshot_name in remaining:
        raise RuntimeError(
            f"Timeshift reported success but source snapshot is still listed: {snapshot_name}"
        )


