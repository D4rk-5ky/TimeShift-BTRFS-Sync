"""Filesystem type, UUID, mountpoint and device for any path, without sudo.

``btrfs filesystem show <path>`` only accepts a mountpoint (or a device). The
configured roots are normally folders or subvolumes below a mountpoint, where
it fails with "not a valid btrfs filesystem". ``df -T`` also prints ``-`` as
the type and device for a subvolume that is not itself mounted. ``findmnt
--target`` walks up to the mountpoint that holds the path and reports its
type, filesystem UUID, mountpoint and device as the ordinary login user.

Only when ``findmnt`` is missing a UUID (for example a system without a udev
database) does the script ask Btrfs, and then for the mountpoint ``findmnt``
found, where ``filesystem show`` works.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from .commands import Completed

# Positional arguments: $1 = path, then the configured Btrfs argv prefix with
# "filesystem show" (for example: sudo -n btrfs filesystem show). The script
# always exits 0 and reports its state in marker lines.
FILESYSTEM_IDENTITY_SCRIPT = r"""root=$1
shift
if ! command -v findmnt >/dev/null 2>&1; then
    printf 'TSBTRFS_FS_UNAVAILABLE\t%s\n' 'findmnt is not installed'
    exit 0
fi
if ! fs_type=$(findmnt -n -o FSTYPE --target "$root" 2>/dev/null) || [ -z "$fs_type" ]; then
    printf 'TSBTRFS_FS_UNAVAILABLE\t%s\n' 'findmnt could not resolve the path'
    exit 0
fi
fs_uuid=$(findmnt -n -o UUID --target "$root" 2>/dev/null)
fs_mount=$(findmnt -n -o TARGET --target "$root" 2>/dev/null)
fs_device=$(findmnt -n -o SOURCE --target "$root" 2>/dev/null)
printf 'TSBTRFS_FS_TYPE\t%s\n' "$fs_type"
printf 'TSBTRFS_FS_UUID\t%s\n' "$fs_uuid"
printf 'TSBTRFS_FS_MOUNT\t%s\n' "$fs_mount"
printf 'TSBTRFS_FS_DEVICE\t%s\n' "$fs_device"
if [ -z "$fs_uuid" ] && [ "$fs_type" = btrfs ] && [ -n "$fs_mount" ] && [ "$#" -gt 0 ]; then
    printf 'TSBTRFS_FS_SHOW_BEGIN\n'
    "$@" "$fs_mount" 2>&1
    printf '\nTSBTRFS_FS_SHOW_END\n'
fi
exit 0"""

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_SHOW_UUID_RE = re.compile(r"\buuid:\s*([0-9a-fA-F-]{36})\b")


@dataclass(slots=True)
class FilesystemIdentity:
    """What one identity read proved; ``None`` fields were not proven."""

    fstype: str | None = None
    uuid: str | None = None
    mount: str | None = None
    device: str | None = None
    uuid_source: str | None = None
    note: str | None = None


def filesystem_identity_command(btrfs_show_argv: list[str], root: str) -> list[str]:
    """Return one argv that reads the identity of ``root``.

    ``btrfs_show_argv`` is the configured Btrfs command with its sudo prefix
    and ``filesystem show`` (used only for the fallback described above).
    """

    return ["sh", "-c", FILESYSTEM_IDENTITY_SCRIPT, "sh", root, *btrfs_show_argv]


def parse_filesystem_identity(result: Completed | None) -> FilesystemIdentity:
    """Parse the marker lines of :data:`FILESYSTEM_IDENTITY_SCRIPT`."""

    if result is None:
        return FilesystemIdentity(note="filesystem identity was not read")
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split()) or f"exit {result.returncode}"
        return FilesystemIdentity(note=f"filesystem identity read failed: {detail}")
    identity = FilesystemIdentity()
    show_lines: list[str] = []
    in_show = False
    for line in result.stdout.splitlines():
        if in_show:
            if line == "TSBTRFS_FS_SHOW_END":
                in_show = False
            else:
                show_lines.append(line)
            continue
        if line == "TSBTRFS_FS_SHOW_BEGIN":
            in_show = True
            continue
        key, _sep, value = line.partition("\t")
        value = value.strip()
        if key == "TSBTRFS_FS_UNAVAILABLE":
            identity.note = value or "filesystem identity unavailable"
        elif key == "TSBTRFS_FS_TYPE":
            identity.fstype = value.lower() or None
        elif key == "TSBTRFS_FS_UUID":
            if _UUID_RE.fullmatch(value):
                identity.uuid = value.lower()
                identity.uuid_source = "findmnt"
        elif key == "TSBTRFS_FS_MOUNT":
            identity.mount = value or None
        elif key == "TSBTRFS_FS_DEVICE":
            # findmnt shows a mounted Btrfs subvolume as /dev/sdX[/@]; keep the device.
            identity.device = re.sub(r"\[[^\]]*\]$", "", value) or None
    if identity.uuid is None and show_lines:
        match = _SHOW_UUID_RE.search("\n".join(show_lines))
        if match:
            identity.uuid = match.group(1).lower()
            identity.uuid_source = "btrfs filesystem show (mountpoint)"
    if identity.uuid is None and identity.note is None and identity.fstype == "btrfs":
        identity.note = "filesystem UUID unavailable from findmnt and Btrfs"
    return identity


TIMESHIFT_UUID_RE = re.compile(r"^\s*UUID\s*:\s*(\S*)\s*$", re.MULTILINE)


def timeshift_filesystem_uuid(timeshift_output: str) -> str | None:
    """Return the UUID ``timeshift --list`` reports for its snapshot device, or None.

    Every Timeshift release from 24.01.1 to 26.11.2 prints ``UUID   : <uuid>``
    (the label is never translated) whenever it has a snapshot device; on an
    encrypted disk it is the unlocked Btrfs filesystem. Without a device it
    prints ``Device : Not Selected`` and no UUID line.
    """

    match = TIMESHIFT_UUID_RE.search(timeshift_output or "")
    if match is None or not _UUID_RE.fullmatch(match.group(1)):
        return None
    return match.group(1).lower()


def require_timeshift_filesystem_match(timeshift_output: str, source_uuid: str | None, snapshot_root: str) -> None:
    """Refuse reconciliation and deletion unless both UUIDs are known and equal.

    The check proves that ``source.snapshot_root`` is the folder Timeshift
    itself uses. An unknown value on either side is an error, never a skip.
    """

    timeshift_uuid = timeshift_filesystem_uuid(timeshift_output)
    if timeshift_uuid is None:
        raise RuntimeError(
            "Timeshift did not report the UUID of its snapshot device (`timeshift --list` has no valid "
            "'UUID :' line; it prints none when its snapshot device is 'Not Selected' or unavailable). "
            "The app cannot prove that source.snapshot_root is Timeshift's own snapshot folder, so "
            "reconciliation and deletion are refused. Check the Timeshift settings on the source."
        )
    if not source_uuid:
        raise RuntimeError(
            f"The filesystem UUID of source.snapshot_root ({snapshot_root}) could not be read "
            "(findmnt gave none and btrfs filesystem show on its mountpoint gave none). The app cannot "
            "prove it is the filesystem Timeshift uses, so reconciliation and deletion are refused."
        )
    if timeshift_uuid != source_uuid.lower():
        raise RuntimeError(
            "Timeshift filesystem UUID differs from the filesystem of source.snapshot_root "
            f"(Timeshift {timeshift_uuid}; {snapshot_root}: {source_uuid.lower()}); reconciliation/deletion refused"
        )
