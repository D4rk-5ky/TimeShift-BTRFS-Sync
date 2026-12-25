"""TOML configuration loading and validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from .paths import normalize_source_path as _normalize_source_path, is_same_or_under as _source_path_is_same_or_under
from .paths import is_local_same_or_under as _local_path_is_same_or_under
from typing import Any
import tomllib

from .ssh import SSHConfig, validate_control_path_safety
from .mqtt import MQTTConfig
from .monitor import MonitorConfig
from .mail import MailConfig, validate_mailx_address
from .transfer_size import parse_size_bytes

# One registry drives packaged template selection and CLI help. Keep the three
# original profile names as supported aliases alongside the explicit workflows.
CONFIG_PROFILES = {
    "sync": ("config.example.toml", "SSH Timeshift source -> local backup; local restore default"),
    "restore-pull": ("config.restore-pull.example.toml", "SSH backup -> local Timeshift restore"),
    "remote-roundtrip": ("config.remote-roundtrip.example.toml", "SSH Timeshift -> local backup -> SSH Timeshift restore"),
    "local-backup": ("example-config-local-backup.toml", "local Timeshift -> local backup"),
    "remote-pull": ("example-config-remote-pull.toml", "SSH Timeshift -> local backup"),
    "local-restore": ("example-config-local-restore.toml", "local backup -> local Timeshift restore"),
    "remote-push-restore": ("example-config-remote-push-restore.toml", "local backup -> SSH Timeshift restore"),
    "remote-pull-restore": ("example-config-remote-pull-restore.toml", "SSH backup -> local Timeshift restore"),
}

TOP_LEVEL_KEYS = {
    "name", "default_dry_run", "prune_after_sync", "log_dir", "state_file", "lock_file",
    "source", "destination", "stream", "retention", "manual_snapshot", "mqtt", "mqtt_monitor", "mail", "ssh", "restore",
}
SOURCE_KEYS = {
    "snapshot_root", "mode", "subvolumes", "sudo", "btrfs_command", "timeshift_command",
    "cache_root", "create_readonly_cache", "cleanup_superseded_cache", "delete_redundant_snapshots",
    "verify_subvolumes_at_discovery", "verify_incremental_parent_once_per_run",
    "source_change_retry_count", "send_compressed_data", "send_proto",
}
DESTINATION_KEYS = {"target_root", "sudo", "btrfs_command", "create_target_root", "cleanup_incomplete_receive", "delete_redundant_snapshots"}
STREAM_KEYS = {"use_mbuffer", "mbuffer_command", "mbuffer_size", "mbuffer_rate", "mbuffer_extra_args", "btrfs_verbose", "transfer_size_check", "transfer_size_mode", "transfer_size_safety_margin"}
RETENTION_KEYS = {"hourly", "daily", "weekly", "monthly", "boot", "ondemand", "cleanup_ondemand", "keep_latest", "keep_latest_common_parent", "protected_snapshots", "timeshift_age_rule", "keep_commented", "follow_autosnap_apt", "autosnap_apt_marker", "follow_removed_ondemand"}
MANUAL_SNAPSHOT_KEYS = {"enabled", "cleanup_enabled", "comment", "marker", "retention_count"}
RESTORE_KEYS = {"mode"}
SSH_KEYS = {"host", "user", "port", "identity_file", "identity_passphrase", "identity_passphrase_file", "password", "password_file", "compression", "cipher", "control_master", "control_persist", "control_path", "extra_args"}
MQTT_KEYS = {"enabled", "host", "port", "topic", "username", "password", "password_file", "client_id", "qos", "retain", "timeout", "notify_on_success", "notify_on_failure"}
MONITOR_KEYS = {"enabled", "topic_prefix", "heartbeat_interval", "expire_after", "discovery", "discovery_prefix", "events", "measure_transfers", "progress_interval", "manufacturer"}
DEFAULT_MAIL_MAX_ATTACHMENT_BYTES = 5_000_000
# Start of every comment timeshift-autosnap-apt writes (its snapshotDescription).
DEFAULT_AUTOSNAP_APT_MARKER = "{timeshift-autosnap-apt}"
MAIL_KEYS = {"enabled", "use_mailx_util", "to_addr", "smtp_host", "smtp_port", "smtp_ssl", "starttls", "tls_ca_file", "username", "password", "password_file", "from_addr", "to_addrs", "subject_prefix", "timeout", "notify_on_success", "notify_on_failure", "include_json", "attach_logs", "max_attachment_bytes"}


def _reject_unknown_keys(table: dict[str, Any], label: str, allowed: set[str]) -> None:
    """Reject configuration entries that are not part of the current schema."""

    unknown = sorted(set(table) - allowed)
    if unknown:
        raise ConfigError(f"Unknown {label} option(s): {', '.join(unknown)}")

@dataclass(slots=True)
class ManualSnapshotConfig:
    """Optional source-side Timeshift on-demand snapshot creation and cleanup."""

    # When true, `sync` asks source Timeshift to create a tag O snapshot before
    # it reads the source snapshot list. Dry-run only prints what would happen.
    enabled: bool = False

    # Independent prune switch for on-demand snapshots created by this app.
    # Matching is based on the configured marker in the saved Timeshift comment.
    # Even when true, real deletion still requires prune to run and --yes-delete.
    cleanup_enabled: bool = True

    # Source identity checking is not configurable. If the destination already
    # contains snapshots, manual snapshot creation requires a UUID-confirmed
    # source/destination anchor. If the destination is empty when the operation
    # starts, a first full seed is allowed.

    # Comment passed to `timeshift --create --comments`. The comment should
    # contain marker so later retention can recognize snapshots created by this
    # app, even though they are normal Timeshift on-demand snapshots.
    comment: str = "ts-btrfs-sync automatic on-demand snapshot"

    # Marker used when applying the app-created on-demand retention rule to
    # destination state entries. Matching is case-insensitive.
    marker: str = "ts-btrfs-sync"

    # Paired retention for app-created on-demand snapshots on the source Timeshift
    # repository and backup destination. This is separate from retention.ondemand,
    # which applies only to normal/user-created Timeshift O snapshots on the backup
    # when retention.cleanup_ondemand = true. Source deletion is re-proven from the
    # current Timeshift O tag + marker and a complete live backup before Timeshift
    # is asked to delete it. Set to 0 to retire all matching app-created snapshots
    # except globally protected/newest snapshots. Disable cleanup_enabled to keep all.
    retention_count: int = 10

@dataclass(slots=True)
class SourceConfig:
    """Timeshift source/restore-target paths that always share one endpoint."""

    # Timeshift-owned snapshot directory. During restore this path and cache_root
    # are always interpreted on the same Timeshift endpoint selected by restore.mode.
    # It may be an ordinary directory on a Btrfs filesystem. The app never creates
    # or destroys this root and raw Btrfs/cache cleanup is forbidden below it. The
    # only normal-prune exception is an app-created tag O snapshot that is freshly
    # revalidated by Timeshift and safely retired through `timeshift --delete`.
    snapshot_root: str
    mode: str = "ssh"
    subvolumes: list[str] = field(default_factory=lambda: ["@", "@home"])
    sudo: str = "sudo -n"
    btrfs_command: str = "btrfs"
    timeshift_command: str = "timeshift"
    cache_root: str | None = None
    create_readonly_cache: bool = True

    # When true, retention deletes an app-owned cache date only after the
    # corresponding destination date is confirmed deleted. This applies to a
    # standalone prune and to prune run after sync, in local and SSH modes.
    # Normal transfer keeps cache snapshots for later incremental parents.
    cleanup_superseded_cache: bool = True

    # After successful sync, remove native readonly stale cache dates no newer
    # than the latest verified state pair. Ordinary cache access is not required
    # after native ownership proof. Existing cache cleanup is the master switch.
    delete_redundant_snapshots: bool = True

    # Speed option. False means discovery does not run btrfs subvolume show for
    # every snapshot. The app assumes configured subvolume names exist and only
    # runs Btrfs checks for snapshots that are actually going to be sent.
    verify_subvolumes_at_discovery: bool = False

    # Performance/safety balance for the current run only. Parent paths from
    # previous runs are always checked against destination received_uuid. When
    # true, a source send_path that was just successfully sent/received by this
    # process can be reused as the next parent without re-reading metadata.
    verify_incremental_parent_once_per_run: bool = True

    # Number of automatic inventory rebuild/retry cycles allowed for one
    # snapshot/subvolume when a required source or parent path is exactly
    # confirmed missing or changes identity during btrfs send. Definitive local
    # receive/storage failures (for example ENOSPC) do not consume this budget.
    # Zero disables automatic source-change continuation.
    source_change_retry_count: int = 5

    send_compressed_data: bool = False
    send_proto: int | None = None

@dataclass(slots=True)
class DestinationConfig:
    """Backup repository and normal local receive settings."""

    target_root: Path
    sudo: str = "sudo -n"
    btrfs_command: str = "btrfs"
    create_target_root: bool = True

    # If a previous transfer was interrupted, btrfs receive can leave a partial
    # destination subvolume that is not recorded in state.json. When this is
    # true, the app deletes that incomplete destination subvolume and retries.
    cleanup_incomplete_receive: bool = True

    # Post-sync cleanup of untracked destination-only dates no newer than the latest proven pair.
    delete_redundant_snapshots: bool = True

@dataclass(slots=True)
class StreamConfig:
    """Optional pipeline display/buffering settings.

    mbuffer is the best progress display because it shows throughput, total
    transferred data, elapsed time, and buffer fill. Btrfs itself has verbose
    flags, but those print operation/details, not a clean percentage progress
    bar.
    """

    use_mbuffer: bool = False
    mbuffer_command: str = "mbuffer"
    mbuffer_size: str = "256M"
    mbuffer_rate: str | None = None
    mbuffer_extra_args: list[str] = field(default_factory=list)

    # Optional per-subvolume capacity preflight. Exact mode generates the same
    # Btrfs send stream once on the source endpoint and counts it locally there;
    # only the byte count returns over SSH. Estimate mode uses a parent-specific
    # metadata-only btrfs send and totals changed extent lengths without file payload.
    transfer_size_check: bool = False
    transfer_size_mode: str = "estimate"
    transfer_size_safety_margin: str = "1G"

    # When true, add -v to both btrfs send and btrfs receive and let their
    # stderr/stdout text pass through to the terminal during the transfer.
    # This is not byte progress; it is Btrfs operation verbosity.
    btrfs_verbose: bool = False

    def command(self) -> list[str] | None:
        """Return mbuffer command argv or None when disabled."""

        if not self.use_mbuffer:
            return None
        cmd = [self.mbuffer_command]
        if self.mbuffer_size:
            cmd += ["-m", self.mbuffer_size]
        if self.mbuffer_rate:
            cmd += ["-R", self.mbuffer_rate]
        cmd += self.mbuffer_extra_args
        return cmd

@dataclass(slots=True)
class RetentionConfig:
    """Backup retention counts by Timeshift tag."""

    hourly: int = 6
    daily: int = 7
    weekly: int = 4
    monthly: int = 6
    boot: int = 5
    ondemand: int = 10
    # Independent prune switch for normal/user-created Timeshift tag O snapshots.
    # False is the safest default: user manual snapshots are kept unless this is
    # explicitly enabled. App-created O snapshots are controlled separately by
    # manual_snapshot.cleanup_enabled.
    cleanup_ondemand: bool = False

    keep_latest: bool = True
    keep_latest_common_parent: bool = True
    protected_snapshots: list[str] = field(default_factory=list)
    # Timeshift's own rule for H/D/W/M: a tag is dropped only while more than
    # N snapshots carry it AND the snapshot is older than N hours/days/weeks/
    # months. False: keep only the newest N (count only). Boot is always count only.
    timeshift_age_rule: bool = True
    # Timeshift never drops an H/D/W/M tag from a snapshot that has a comment.
    # App-created on-demand snapshots (comment with manual_snapshot.marker) are
    # governed by manual_snapshot.retention_count instead and are not protected.
    keep_commented: bool = True
    # timeshift-autosnap-apt deletes its own old snapshots from Timeshift
    # (maxSnapshots). With this on, a date whose comment contains
    # autosnap_apt_marker and that Timeshift no longer lists is removed from
    # the backup and the send cache too, whatever its tags.
    follow_autosnap_apt: bool = True
    autosnap_apt_marker: str = DEFAULT_AUTOSNAP_APT_MARKER
    # A normal/user-created on-demand (O) snapshot that you deleted in Timeshift:
    # with this on, a date recorded in state.json that Timeshift no longer lists
    # is removed from the send cache and the backup, wherever its copies are,
    # including a backup-only last copy.
    follow_removed_ondemand: bool = True

    def counts_by_tag(self) -> dict[str, int]:
        """Return retention counts keyed by Timeshift tag letters."""

        return {"H": self.hourly, "D": self.daily, "W": self.weekly, "M": self.monthly, "B": self.boot, "O": self.ondemand}

@dataclass(slots=True)
class RestoreConfig:
    """Restore-only transport direction."""

    # local: local backup -> local Timeshift
    # ssh: SSH backup -> local Timeshift
    # ssh-target: local backup -> SSH Timeshift
    # Normal sync/prune transport continues to use source.mode independently.
    mode: str = "local"

    @property
    def backup_uses_ssh(self) -> bool:
        """Return True when restore reads the backup repository over SSH."""

        return self.mode == "ssh"

    @property
    def timeshift_uses_ssh(self) -> bool:
        """Return True when snapshot_root and cache_root are on the SSH Timeshift host."""

        return self.mode == "ssh-target"


@dataclass(slots=True)
class AppConfig:
    """Complete validated app configuration."""

    name: str
    ssh: SSHConfig | None
    source: SourceConfig
    destination: DestinationConfig
    stream: StreamConfig
    retention: RetentionConfig
    mqtt: MQTTConfig
    mail: MailConfig
    manual_snapshot: ManualSnapshotConfig
    restore: RestoreConfig
    state_file: Path
    lock_file: Path
    log_dir: Path | None
    default_dry_run: bool = True
    prune_after_sync: bool = False
    mqtt_monitor: MonitorConfig = field(default_factory=MonitorConfig)

class ConfigError(ValueError):
    """Raised when the TOML config is invalid."""

def _table(raw: dict[str, Any], name: str) -> dict[str, Any]:
    value = raw.get(name, {})
    if not isinstance(value, dict):
        raise ConfigError(f"[{name}] must be a TOML table")
    return value

def _optional_str(table: dict[str, Any], key: str) -> str | None:
    return table.get(key) if isinstance(table.get(key), str) and table.get(key) else None

def _positive_int(value: Any, field_name: str, default: int | None = None) -> int | None:
    if value is None:
        return default
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    raise ConfigError(f"{field_name} must be a positive integer")

def _stripped(table: dict[str, Any], key: str, default: str = "") -> str:
    return str(table.get(key, default)).strip()

def _bool(table: dict[str, Any], section: str, key: str, default: bool) -> bool:
    return _as_bool(table.get(key), f"{section}.{key}", default)

def _int(table: dict[str, Any], section: str, key: str, default: int | None) -> int | None:
    return _as_int(table.get(key), f"{section}.{key}", default)

def _as_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{field_name} must be a non-empty string")
    return value

def _as_path(value: Any, field_name: str) -> Path:
    return Path(_as_str(value, field_name)).expanduser()

def _as_bool(value: Any, field_name: str, default: bool) -> bool:
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ConfigError(f"{field_name} must be true or false")
    return value

def _as_int(value: Any, field_name: str, default: int | None) -> int | None:
    if value is None:
        return default
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ConfigError(f"{field_name} must be a non-negative integer")
    return value

def _string_list(value: Any, field_name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ConfigError(f"{field_name} must be a list of non-empty strings")
    return value


def load_config(path: str | Path) -> AppConfig:
    """Read and validate the current TOML configuration."""

    path = Path(path).expanduser()
    with path.open("rb") as fh:
        raw = tomllib.load(fh)
    if not isinstance(raw, dict):
        raise ConfigError("Config must be a TOML table")

    name = str(raw.get("name") or Path(path).stem).strip() or Path(path).stem

    _reject_unknown_keys(raw, "top level", TOP_LEVEL_KEYS)
    source_raw = _table(raw, "source")
    _reject_unknown_keys(source_raw, "[source]", SOURCE_KEYS)
    source_mode = _stripped(source_raw, "mode", "ssh").lower()
    if source_mode not in {"ssh", "local"}:
        raise ConfigError("source.mode must be either 'ssh' or 'local'")

    restore_raw = _table(raw, "restore")
    _reject_unknown_keys(restore_raw, "[restore]", RESTORE_KEYS)
    restore_mode = _stripped(restore_raw, "mode", "local").lower()
    if restore_mode not in {"local", "ssh", "ssh-target"}:
        raise ConfigError("restore.mode must be 'local', 'ssh', or 'ssh-target'")
    restore = RestoreConfig(mode=restore_mode)

    ssh_raw = _table(raw, "ssh")
    _reject_unknown_keys(ssh_raw, "[ssh]", SSH_KEYS)
    if source_mode == "ssh" or restore.mode in {"ssh", "ssh-target"}:
        port = _positive_int(ssh_raw.get("port"), "ssh.port")
        identity_file = _optional_str(ssh_raw, "identity_file")
        identity_passphrase = _optional_str(ssh_raw, "identity_passphrase")
        identity_passphrase_file = _optional_str(ssh_raw, "identity_passphrase_file")
        if identity_passphrase and identity_passphrase_file:
            raise ConfigError(
                "Use either ssh.identity_passphrase or ssh.identity_passphrase_file, not both"
            )
        if identity_passphrase_file and not Path(identity_passphrase_file).expanduser().is_file():
            raise ConfigError(
                "ssh.identity_passphrase_file does not exist or is not a file: "
                f"{identity_passphrase_file}"
            )
        if (identity_passphrase or identity_passphrase_file) and not identity_file:
            raise ConfigError(
                "ssh.identity_passphrase/identity_passphrase_file requires ssh.identity_file"
            )

        password = _optional_str(ssh_raw, "password")
        password_file = _optional_str(ssh_raw, "password_file")
        if password and password_file:
            raise ConfigError("Use either ssh.password or ssh.password_file, not both")
        if password_file and not Path(password_file).expanduser().is_file():
            raise ConfigError(f"ssh.password_file does not exist or is not a file: {password_file}")
        extra_args = _string_list(ssh_raw.get("extra_args"), "ssh.extra_args")
        if (
            password
            or password_file
            or identity_passphrase
            or identity_passphrase_file
        ) and any("BatchMode=yes" in arg for arg in extra_args):
            raise ConfigError(
                "ssh password/passphrase options cannot be used with BatchMode=yes; "
                "remove that SSH option"
            )
        control_master = _bool(ssh_raw, "ssh", "control_master", False)
        control_persist = _optional_str(ssh_raw, "control_persist")
        control_path = _optional_str(ssh_raw, "control_path")
        if control_master:
            try:
                validate_control_path_safety(control_path)
            except ValueError as exc:
                raise ConfigError(str(exc)) from exc

        ssh = SSHConfig(
            host=_as_str(ssh_raw.get("host"), "ssh.host"),
            user=_optional_str(ssh_raw, "user"),
            port=port,
            identity_file=identity_file,
            identity_passphrase=identity_passphrase,
            identity_passphrase_file=identity_passphrase_file,
            password=password,
            password_file=password_file,
            compression=_bool(ssh_raw, "ssh", "compression", False),
            cipher=_optional_str(ssh_raw, "cipher"),
            control_master=control_master,
            control_persist=control_persist,
            control_path=control_path,
            extra_args=extra_args,
        )
    else:
        ssh = None

    snapshot_root = _normalize_source_path(_as_str(source_raw.get("snapshot_root"), "source.snapshot_root"))
    cache_root_raw = source_raw.get("cache_root")
    cache_root = _normalize_source_path(str(cache_root_raw)) if cache_root_raw else None
    def _source_paths_nest(path: str, root: str) -> bool:
        # SSH source paths can only be compared as text here; the deletion
        # engine resolves them on the source host before deleting. Local paths
        # are also compared physically, so a symlink cannot hide an overlap.
        if _source_path_is_same_or_under(path, root):
            return True
        return source_mode == "local" and _local_path_is_same_or_under(path, root)

    if cache_root and _source_paths_nest(cache_root, snapshot_root):
        raise ConfigError(
            "source.cache_root must be outside source.snapshot_root. "
            "source.snapshot_root is Timeshift-owned and may be an ordinary directory, but "
            "source.cache_root is app-owned send-cache storage. Use a separate path such as "
            "<timeshift-root>/.ts-btrfs-sync/send-cache, not the snapshots directory itself."
        )

    source = SourceConfig(
        snapshot_root=snapshot_root,
        mode=source_mode,
        subvolumes=_string_list(source_raw.get("subvolumes", ["@", "@home"]), "source.subvolumes") or ["@", "@home"],
        sudo=str(source_raw.get("sudo", "sudo -n")),
        btrfs_command=str(source_raw.get("btrfs_command", "btrfs")),
        timeshift_command=str(source_raw.get("timeshift_command", "timeshift")),
        cache_root=cache_root,
        create_readonly_cache=_bool(source_raw, "source", "create_readonly_cache", True),
        cleanup_superseded_cache=_bool(source_raw, "source", "cleanup_superseded_cache", True),
        delete_redundant_snapshots=_bool(source_raw, "source", "delete_redundant_snapshots", True),
        verify_subvolumes_at_discovery=_bool(source_raw, "source", "verify_subvolumes_at_discovery", False),
        verify_incremental_parent_once_per_run=_bool(source_raw, "source", "verify_incremental_parent_once_per_run", True),
        source_change_retry_count=int(_int(source_raw, "source", "source_change_retry_count", 5)),
        send_compressed_data=_bool(source_raw, "source", "send_compressed_data", False),
        send_proto=_int(source_raw, "source", "send_proto", None),
    )

    if not snapshot_root.startswith("/"):
        raise ConfigError("source.snapshot_root must be an absolute path")
    if cache_root and not cache_root.startswith("/"):
        raise ConfigError(
            "source.cache_root must be an absolute path; a relative path would bypass the "
            "snapshot_root containment check and depend on the working directory"
        )
    if cache_root and _source_paths_nest(snapshot_root, cache_root):
        raise ConfigError(
            "source.snapshot_root must not be inside source.cache_root. Deleting or cleaning the "
            "app-owned cache tree would otherwise include Timeshift-owned snapshots."
        )

    destination_raw = _table(raw, "destination")
    _reject_unknown_keys(destination_raw, "[destination]", DESTINATION_KEYS)
    target_root = _as_path(destination_raw.get("target_root"), "destination.target_root")
    if not target_root.is_absolute():
        raise ConfigError("destination.target_root must be an absolute path")
    if source_mode == "local":
        # In local mode both repositories live on this machine, so path overlap is real.
        target_text = _normalize_source_path(str(target_root))
        for label, other in (("source.snapshot_root", snapshot_root), ("source.cache_root", cache_root)):
            if other and (_source_paths_nest(target_text, other) or _source_paths_nest(other, target_text)):
                raise ConfigError(
                    f"destination.target_root must not overlap {label} when source.mode = 'local' "
                    f"({target_text} vs {other}); backup cleanup could otherwise reach source data"
                )
    destination = DestinationConfig(
        target_root=target_root,
        sudo=str(destination_raw.get("sudo", "sudo -n")),
        btrfs_command=str(destination_raw.get("btrfs_command", "btrfs")),
        create_target_root=_bool(destination_raw, "destination", "create_target_root", True),
        cleanup_incomplete_receive=_bool(destination_raw, "destination", "cleanup_incomplete_receive", True),
        delete_redundant_snapshots=_bool(destination_raw, "destination", "delete_redundant_snapshots", True),
    )

    stream_raw = _table(raw, "stream")
    _reject_unknown_keys(stream_raw, "[stream]", STREAM_KEYS)
    transfer_size_mode = _stripped(stream_raw, "transfer_size_mode", "estimate").lower()
    if transfer_size_mode not in {"exact", "estimate"}:
        raise ConfigError("stream.transfer_size_mode must be 'exact' or 'estimate'")
    transfer_size_safety_margin = _stripped(stream_raw, "transfer_size_safety_margin", "1G")
    try:
        parse_size_bytes(transfer_size_safety_margin)
    except ValueError as exc:
        raise ConfigError(f"stream.transfer_size_safety_margin is invalid: {exc}") from exc
    stream = StreamConfig(
        use_mbuffer=_bool(stream_raw, "stream", "use_mbuffer", False),
        mbuffer_command=str(stream_raw.get("mbuffer_command", "mbuffer")),
        mbuffer_size=str(stream_raw.get("mbuffer_size", "256M")),
        mbuffer_rate=(str(stream_raw.get("mbuffer_rate")) if stream_raw.get("mbuffer_rate") else None),
        mbuffer_extra_args=_string_list(stream_raw.get("mbuffer_extra_args"), "stream.mbuffer_extra_args"),
        transfer_size_check=_bool(stream_raw, "stream", "transfer_size_check", False),
        transfer_size_mode=transfer_size_mode,
        transfer_size_safety_margin=transfer_size_safety_margin,
        btrfs_verbose=_bool(stream_raw, "stream", "btrfs_verbose", False),
    )

    retention_raw = _table(raw, "retention")
    _reject_unknown_keys(retention_raw, "[retention]", RETENTION_KEYS)
    retention = RetentionConfig(
        hourly=int(_int(retention_raw, "retention", "hourly", 6)),
        daily=int(_int(retention_raw, "retention", "daily", 7)),
        weekly=int(_int(retention_raw, "retention", "weekly", 4)),
        monthly=int(_int(retention_raw, "retention", "monthly", 6)),
        boot=int(_int(retention_raw, "retention", "boot", 5)),
        ondemand=int(_int(retention_raw, "retention", "ondemand", 10)),
        cleanup_ondemand=_bool(retention_raw, "retention", "cleanup_ondemand", False),
        keep_latest=_bool(retention_raw, "retention", "keep_latest", True),
        keep_latest_common_parent=_bool(retention_raw, "retention", "keep_latest_common_parent", True),
        protected_snapshots=_string_list(retention_raw.get("protected_snapshots"), "retention.protected_snapshots"),
        timeshift_age_rule=_bool(retention_raw, "retention", "timeshift_age_rule", True),
        keep_commented=_bool(retention_raw, "retention", "keep_commented", True),
        follow_autosnap_apt=_bool(retention_raw, "retention", "follow_autosnap_apt", True),
        autosnap_apt_marker=_stripped(retention_raw, "autosnap_apt_marker", DEFAULT_AUTOSNAP_APT_MARKER),
        follow_removed_ondemand=_bool(retention_raw, "retention", "follow_removed_ondemand", True),
    )
    if not retention.autosnap_apt_marker:
        raise ConfigError("retention.autosnap_apt_marker must be non-empty")

    manual_raw = _table(raw, "manual_snapshot")
    _reject_unknown_keys(manual_raw, "[manual_snapshot]", MANUAL_SNAPSHOT_KEYS)
    manual_comment = _stripped(manual_raw, "comment", "ts-btrfs-sync automatic on-demand snapshot")
    manual_marker = _stripped(manual_raw, "marker", "ts-btrfs-sync")
    manual_enabled = _bool(manual_raw, "manual_snapshot", "enabled", False)
    if manual_enabled and not manual_comment:
        raise ConfigError("manual_snapshot.comment must be non-empty when manual_snapshot.enabled = true")
    if manual_enabled and not manual_marker:
        raise ConfigError("manual_snapshot.marker must be non-empty when manual_snapshot.enabled = true")
    manual_snapshot = ManualSnapshotConfig(
        enabled=manual_enabled,
        comment=manual_comment or "ts-btrfs-sync automatic on-demand snapshot",
        marker=manual_marker or "ts-btrfs-sync",
        cleanup_enabled=_bool(manual_raw, "manual_snapshot", "cleanup_enabled", True),
        retention_count=int(_int(manual_raw, "manual_snapshot", "retention_count", 10)),
    )

    mqtt_raw = _table(raw, "mqtt")
    _reject_unknown_keys(mqtt_raw, "[mqtt]", MQTT_KEYS)
    mqtt_port = _positive_int(mqtt_raw.get("port"), "mqtt.port", 1883)
    mqtt_qos = mqtt_raw.get("qos", 0)
    if type(mqtt_qos) is not int or mqtt_qos not in {0, 1, 2}:
        raise ConfigError("mqtt.qos must be 0, 1, or 2")
    mqtt_timeout = _positive_int(mqtt_raw.get("timeout"), "mqtt.timeout", 10)
    mqtt_password = _optional_str(mqtt_raw, "password")
    mqtt_password_file = _optional_str(mqtt_raw, "password_file")
    if mqtt_password and mqtt_password_file:
        raise ConfigError("Use either mqtt.password or mqtt.password_file, not both")
    if mqtt_password_file and not Path(mqtt_password_file).expanduser().is_file():
        raise ConfigError(f"mqtt.password_file does not exist or is not a file: {mqtt_password_file}")
    mqtt_enabled = _bool(mqtt_raw, "mqtt", "enabled", False)
    mqtt_host = _stripped(mqtt_raw, "host")
    mqtt_topic = _stripped(mqtt_raw, "topic", "timeshift-btrfs-sync/status")
    if mqtt_enabled and not mqtt_host:
        raise ConfigError("mqtt.host is required when mqtt.enabled = true")
    if mqtt_enabled and not mqtt_topic:
        raise ConfigError("mqtt.topic is required when mqtt.enabled = true")
    mqtt = MQTTConfig(
        enabled=mqtt_enabled,
        host=mqtt_host,
        port=mqtt_port,
        topic=mqtt_topic,
        username=_optional_str(mqtt_raw, "username"),
        password=mqtt_password,
        password_file=str(Path(mqtt_password_file).expanduser()) if mqtt_password_file else None,
        client_id=_optional_str(mqtt_raw, "client_id"),
        qos=mqtt_qos,
        retain=_bool(mqtt_raw, "mqtt", "retain", False),
        timeout=mqtt_timeout,
        notify_on_success=_bool(mqtt_raw, "mqtt", "notify_on_success", True),
        notify_on_failure=_bool(mqtt_raw, "mqtt", "notify_on_failure", True),
    )

    monitor_raw = _table(raw, "mqtt_monitor")
    _reject_unknown_keys(monitor_raw, "[mqtt_monitor]", MONITOR_KEYS)
    monitor_values = {}
    for key, default in (("heartbeat_interval", 60), ("expire_after", 180), ("progress_interval", 1)):
        value = monitor_raw.get(key, default)
        if type(value) is not int or value <= 0:
            raise ConfigError(f"mqtt_monitor.{key} must be a positive integer")
        monitor_values[key] = value
    if monitor_values["expire_after"] <= monitor_values["heartbeat_interval"]:
        raise ConfigError("mqtt_monitor.expire_after must exceed heartbeat_interval")
    for key, default in (("topic_prefix", "timeshift-btrfs-sync"), ("discovery_prefix", "homeassistant")):
        value = monitor_raw.get(key, default)
        if not isinstance(value, str) or not value.strip().strip("/") or any(ch in value for ch in ("+", "#", "\0")):
            raise ConfigError(f"mqtt_monitor.{key} must be a nonempty MQTT prefix without wildcards or NUL")
        monitor_values[key] = value.strip().rstrip("/")
    manufacturer = monitor_raw.get("manufacturer", "TimeShift-BTRFS-Sync")
    if not isinstance(manufacturer, str) or not manufacturer.strip() or any(ord(ch) < 32 or ord(ch) == 127 for ch in manufacturer):
        raise ConfigError("mqtt_monitor.manufacturer must be a nonempty string without control characters")
    mqtt_monitor = MonitorConfig(
        **monitor_values,
        manufacturer=manufacturer.strip(),
        enabled=_bool(monitor_raw, "mqtt_monitor", "enabled", False),
        discovery=_bool(monitor_raw, "mqtt_monitor", "discovery", True),
        events=_bool(monitor_raw, "mqtt_monitor", "events", True),
        measure_transfers=_bool(monitor_raw, "mqtt_monitor", "measure_transfers", True),
    )
    if mqtt_monitor.enabled and not mqtt_host:
        raise ConfigError("mqtt.host is required when mqtt_monitor.enabled = true")

    mail_raw = _table(raw, "mail")
    _reject_unknown_keys(mail_raw, "[mail]", MAIL_KEYS)
    mail_use_mailx = _bool(mail_raw, "mail", "use_mailx_util", False)
    mail_to_addr = mail_raw.get("to_addr", "")
    if not isinstance(mail_to_addr, str):
        raise ConfigError("mail.to_addr must be a string")
    mail_to_addr = mail_to_addr.strip()
    mail_port = _positive_int(mail_raw.get("smtp_port"), "mail.smtp_port", 587)
    mail_timeout = _positive_int(mail_raw.get("timeout"), "mail.timeout", 10)
    mail_max_attachment_bytes = mail_raw.get("max_attachment_bytes", DEFAULT_MAIL_MAX_ATTACHMENT_BYTES)
    if type(mail_max_attachment_bytes) is not int or mail_max_attachment_bytes < 0:
        raise ConfigError("mail.max_attachment_bytes must be a non-negative integer")
    mail_password = _optional_str(mail_raw, "password")
    mail_password_file = _optional_str(mail_raw, "password_file")
    if not mail_use_mailx and mail_password and mail_password_file:
        raise ConfigError("Use either mail.password or mail.password_file, not both")
    if not mail_use_mailx and mail_password_file and not Path(mail_password_file).expanduser().is_file():
        raise ConfigError(f"mail.password_file does not exist or is not a file: {mail_password_file}")
    mail_enabled = _bool(mail_raw, "mail", "enabled", False)
    mail_smtp_host = _stripped(mail_raw, "smtp_host")
    mail_from_addr = _stripped(mail_raw, "from_addr")
    mail_to_addrs = _string_list(mail_raw.get("to_addrs"), "mail.to_addrs")
    mail_tls_ca_file = _optional_str(mail_raw, "tls_ca_file")
    if mail_tls_ca_file:
        mail_tls_ca_file = str(Path(mail_tls_ca_file).expanduser())
        if not mail_use_mailx and not Path(mail_tls_ca_file).is_file():
            raise ConfigError(f"mail.tls_ca_file does not exist or is not a file: {mail_tls_ca_file}")
    mail_smtp_ssl = _bool(mail_raw, "mail", "smtp_ssl", False)
    mail_starttls = _bool(mail_raw, "mail", "starttls", True)
    if not mail_use_mailx and mail_smtp_ssl and mail_starttls:
        raise ConfigError("mail.smtp_ssl and mail.starttls cannot both be true")
    if mail_enabled and not mail_use_mailx and not mail_smtp_host:
        raise ConfigError("mail.smtp_host is required when mail.enabled = true")
    if mail_enabled and not mail_use_mailx and not mail_from_addr:
        raise ConfigError("mail.from_addr is required when mail.enabled = true")
    if mail_enabled and not (mail_to_addr or mail_to_addrs):
        raise ConfigError("mail.to_addrs must contain at least one address or mail.to_addr must be set when mail.enabled = true")
    if mail_enabled and mail_use_mailx:
        try:
            for address in [mail_to_addr] if mail_to_addr else mail_to_addrs:
                validate_mailx_address(address, "mail recipient")
            if mail_from_addr:
                validate_mailx_address(mail_from_addr, "mail.from_addr")
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
    mail = MailConfig(
        enabled=mail_enabled,
        use_mailx_util=mail_use_mailx,
        to_addr=mail_to_addr,
        smtp_host=mail_smtp_host,
        smtp_port=mail_port,
        smtp_ssl=mail_smtp_ssl,
        starttls=mail_starttls,
        tls_ca_file=mail_tls_ca_file or None,
        username=_optional_str(mail_raw, "username"),
        password=mail_password,
        password_file=str(Path(mail_password_file).expanduser()) if mail_password_file else None,
        from_addr=mail_from_addr,
        to_addrs=mail_to_addrs,
        subject_prefix=_stripped(mail_raw, "subject_prefix", "[timeshift-btrfs-sync]"),
        timeout=mail_timeout,
        notify_on_success=_bool(mail_raw, "mail", "notify_on_success", True),
        notify_on_failure=_bool(mail_raw, "mail", "notify_on_failure", True),
        include_json=_bool(mail_raw, "mail", "include_json", True),
        attach_logs=_bool(mail_raw, "mail", "attach_logs", True),
        max_attachment_bytes=mail_max_attachment_bytes,
    )

    state_file = _as_path(raw.get("state_file", str(target_root / ".ts-btrfs-sync" / "state.json")), "state_file")
    lock_file = _as_path(raw.get("lock_file", str(target_root / ".ts-btrfs-sync" / "lock")), "lock_file")

    # File logging is optional. If top-level log_dir is missing or blank, the app
    # only prints to the terminal. If log_dir is set, log.py creates timestamped
    # .log/.err/.btrfs/.mbuffer/.succes files in that directory.
    raw_log_dir = raw.get("log_dir")
    log_dir = Path(str(raw_log_dir)).expanduser() if isinstance(raw_log_dir, str) and raw_log_dir.strip() else None

    return AppConfig(
        name=name,
        ssh=ssh,
        source=source,
        destination=destination,
        stream=stream,
        retention=retention,
        mqtt=mqtt,
        mqtt_monitor=mqtt_monitor,
        mail=mail,
        manual_snapshot=manual_snapshot,
        restore=restore,
        state_file=state_file,
        lock_file=lock_file,
        log_dir=log_dir,
        default_dry_run=_as_bool(raw.get("default_dry_run"), "default_dry_run", True),
        prune_after_sync=_as_bool(raw.get("prune_after_sync"), "prune_after_sync", False),
    )
