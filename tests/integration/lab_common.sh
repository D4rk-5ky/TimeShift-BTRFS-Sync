# shellcheck shell=bash disable=SC2034
# Shared settings and helpers for the opt-in real-Timeshift integration lab.
#
# Sourced by setup_timeshift_lab.sh, run_timeshift_scenarios.sh and
# teardown_timeshift_lab.sh. Nothing here runs on import except variable
# defaults; every privileged action lives in the calling script.
#
# All paths can be overridden with environment variables so the lab can run on
# any disposable Linux VM or CI runner, not only on one specific machine.

LAB_TESTS_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
LAB_APP_DIR=${TS_LAB_APP_DIR:-$(cd "$LAB_TESTS_DIR/../.." && pwd)}

# Working directory for images, generated keys, configs, logs and run state.
LAB_DIR=${TS_LAB_DIR:-/var/tmp/ts-btrfs-lab}
# Mount point of the virtual Ubuntu-on-Btrfs system used as a chroot.
LAB_ROOT=${TS_LAB_ROOT:-/srv/ts-btrfs-lab-root}
# Localhost-only SSH ports: the virtual Timeshift system and the backup host.
LAB_SOURCE_PORT=${TS_LAB_SOURCE_PORT:-2222}
LAB_BACKUP_PORT=${TS_LAB_BACKUP_PORT:-2223}
# Guest system built with debootstrap (needs internet during setup only).
LAB_SUITE=${TS_LAB_SUITE:-noble}
LAB_MIRROR=${TS_LAB_MIRROR:-http://archive.ubuntu.com/ubuntu}
# Each of the two zram system disks (RAM-backed) and the backup image (sparse).
LAB_SYSTEM_DISK_SIZE=${TS_LAB_SYSTEM_DISK_SIZE:-4G}
LAB_BACKUP_SIZE=${TS_LAB_BACKUP_SIZE:-10G}

LAB_IMG="$LAB_DIR/img"
LAB_MNT="$LAB_DIR/mnt"
LAB_KEYS="$LAB_DIR/keys"
LAB_CFG="$LAB_DIR/cfg"
LAB_LOGS="$LAB_DIR/logs"
LAB_OUT="$LAB_DIR/out"
LAB_RUN="$LAB_DIR/run"
LAB_STATE="$LAB_DIR/lab-state.env"
LAB_UDEV_RULE=/etc/udev/rules.d/61-ts-btrfs-lab-zram.rules

# Paths as seen inside the virtual system.
GUEST_TOP=/mnt/ts-top
GUEST_BACKUP=/mnt/ts-dst
GUEST_SNAPSHOTS="$GUEST_TOP/timeshift-btrfs/snapshots"
GUEST_APP=/opt/ts-btrfs-sync
SYNC_USER=ts-btrfs-sync-user

lab_die() { echo "ERROR: $*" >&2; exit 1; }
lab_note() { echo "== $*"; }

lab_require_opt_in() {
    if [ "${TS_BTRFS_INTEGRATION:-}" != "1" ]; then
        cat >&2 <<'EOF'
Refusing to run: this integration lab needs root, installs packages, creates
zram/loop block devices, mounts filesystems, adds a udev rule and starts two
localhost-only sshd processes. Run it only on a disposable VM or CI runner.

Opt in explicitly with:  TS_BTRFS_INTEGRATION=1
EOF
        exit 2
    fi
}

lab_require_root() {
    [ "$(id -u)" = 0 ] || lab_die "run as root (sudo -E keeps the TS_* settings)"
    [ "$(uname -s)" = Linux ] || lab_die "Linux is required"
}

lab_require_commands() {
    local missing=() cmd
    for cmd in "$@"; do command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd"); done
    [ ${#missing[@]} = 0 ] || lab_die "missing commands: ${missing[*]} (install them or let setup install host packages)"
}

lab_load_state() {
    [ -f "$LAB_STATE" ] || lab_die "no lab found at $LAB_DIR; run setup_timeshift_lab.sh first"
    # shellcheck disable=SC1090
    . "$LAB_STATE"
}

lab_record() {  # KEY VALUE: append one shell-safe assignment to the state file
    printf '%s=%q\n' "$1" "$2" >> "$LAB_STATE"
}

# --- path safety -------------------------------------------------------------
# Setup writes this marker into TS_LAB_DIR. Purge deletes only marked folders,
# and setup reuses only empty, new or marked folders, so a mistyped TS_LAB_DIR
# can never be emptied, re-permissioned or deleted.
LAB_MARKER_NAME=.ts-btrfs-lab-dir
LAB_MARKER_TEXT="TimeShift-BTRFS-Sync integration lab directory"

lab_unsafe_reason() {  # PATH: print why PATH is unsafe and return 0; return 1 if safe
    local raw=$1 resolved depth
    case "$raw" in
        /*) ;;
        *) echo "'$raw' is not an absolute path"; return 0 ;;
    esac
    # Resolve symlinks, '.', '..' and repeated or trailing slashes first, so
    # spellings such as /tmp/, //tmp, /tmp/. or /home/example_user/.. are judged by
    # where they really point.
    resolved=$(realpath -m -- "$raw" 2>/dev/null) || { echo "'$raw' cannot be resolved"; return 0; }
    depth=$(printf '%s' "$resolved" | tr -cd '/' | wc -c)
    if [ "$resolved" = / ] || [ "$depth" -lt 2 ]; then
        echo "'$raw' resolves to the top-level path '$resolved'"
        return 0
    fi
    case "$resolved" in
        /proc/*|/sys/*|/dev/*|/run/*|/etc/*|/boot/*|/usr/*|/bin/*|/sbin/*|/lib/*|/lib32/*|/lib64/*|/libx32/*|/snap/*)
            echo "'$raw' resolves to '$resolved', inside a system directory"; return 0 ;;
        /var/tmp|/var/lib|/var/log|/var/cache|/var/backups|/var/mail|/var/spool|/var/opt|/var/local|/var/www|/var/snap)
            echo "'$raw' resolves to the shared directory '$resolved'"; return 0 ;;
        /home/*|/media/*|/mnt/*)
            if [ "$depth" -eq 2 ]; then
                echo "'$raw' resolves to '$resolved', a home folder or mounted disk"; return 0
            fi ;;
    esac
    return 1
}

lab_mounted_at_or_below() {  # PATH: true if something is mounted at or below PATH
    local resolved
    resolved=$(realpath -m -- "$1")
    awk -v p="$resolved" '$2 == p || index($2, p "/") == 1 { found = 1 } END { exit !found }' /proc/mounts
}

lab_check_dirs_for_setup() {
    local reason
    reason=$(lab_unsafe_reason "$LAB_DIR") && lab_die "TS_LAB_DIR refused: $reason"
    reason=$(lab_unsafe_reason "$LAB_ROOT") && lab_die "TS_LAB_ROOT refused: $reason"
    local dir root
    dir=$(realpath -m -- "$LAB_DIR"); root=$(realpath -m -- "$LAB_ROOT")
    case "$dir/" in "$root"/*) lab_die "TS_LAB_DIR ($dir) must not be inside TS_LAB_ROOT ($root)" ;; esac
    if [ -d "$dir" ] && [ -n "$(ls -A "$dir")" ] && [ ! -f "$dir/$LAB_MARKER_NAME" ]; then
        lab_die "TS_LAB_DIR $dir is not empty and was not created by this lab; choose a new or empty folder"
    fi
    if [ -e "$root" ]; then
        [ -d "$root" ] || lab_die "TS_LAB_ROOT $root exists and is not a directory"
        lab_mounted_at_or_below "$root" && lab_die "TS_LAB_ROOT $root already has something mounted; run teardown first"
        [ -z "$(ls -A "$root")" ] || lab_die "TS_LAB_ROOT $root is not empty; choose a new or empty folder"
    fi
}

lab_mark_dir() {
    mkdir -p "$LAB_DIR"
    printf '%s\n' "$LAB_MARKER_TEXT" > "$LAB_DIR/$LAB_MARKER_NAME"
}

lab_purge_dir() {
    local reason dir
    if reason=$(lab_unsafe_reason "$LAB_DIR"); then
        echo "refusing to purge: $reason" >&2; return 1
    fi
    dir=$(realpath -m -- "$LAB_DIR")
    [ -d "$dir" ] || { echo "nothing to purge at $dir"; return 0; }
    if [ ! -f "$dir/$LAB_MARKER_NAME" ]; then
        echo "refusing to purge $dir: it has no $LAB_MARKER_NAME marker, so it was not created by this lab" >&2
        return 1
    fi
    if [ -f "$dir/lab-state.env" ]; then
        echo "refusing to purge $dir: lab resources are still recorded; run teardown until it succeeds" >&2
        return 1
    fi
    if lab_mounted_at_or_below "$dir"; then
        echo "refusing to purge $dir: something is still mounted below it" >&2; return 1
    fi
    rm -rf --one-file-system -- "$dir"
    [ ! -e "$dir" ] || { echo "purge of $dir did not complete" >&2; return 1; }
    echo "purged $dir"
}

# --- teardown ---------------------------------------------------------------
lab_release_resources() {
    # Release every resource recorded in lab-state.env, then verify each one is
    # really gone. The record is deleted only after everything is verified, so
    # a failed teardown can simply be run again.
    # shellcheck disable=SC1090
    . "$LAB_STATE"
    local root=${LAB_ROOT_RECORDED:-$LAB_ROOT} left=() pid_file pid reason mount_dir loop backing id
    for pid_file in "$root/run/ts-btrfs-lab-sshd.pid" "$LAB_RUN/backup-sshd.pid"; do
        [ -f "$pid_file" ] || continue
        pid=$(cat "$pid_file" 2>/dev/null)
        # Only signal a live sshd: a stale pid file may name an unrelated process.
        if [ -n "$pid" ] && [ "$(cat "/proc/$pid/comm" 2>/dev/null)" = sshd ]; then
            kill "$pid" 2>/dev/null
            for _ in $(seq 1 20); do [ -e "/proc/$pid" ] || break; sleep 0.25; done
            [ "$(cat "/proc/$pid/comm" 2>/dev/null)" = sshd ] && left+=("sshd process $pid from $pid_file")
        fi
    done

    if reason=$(lab_unsafe_reason "$root"); then
        left+=("guest root not touched: $reason")
    elif mountpoint -q "$root" 2>/dev/null || lab_mounted_at_or_below "$root"; then
        # The /dev and /sys binds are rslave, so this never reaches the host's mounts.
        umount -R "$root" 2>/dev/null || true
        if mountpoint -q "$root" 2>/dev/null || lab_mounted_at_or_below "$root"; then
            left+=("mounts at or below $root")
        fi
    fi
    for mount_dir in "$LAB_MNT/sys" "$LAB_MNT/backup" "$LAB_MNT/base"; do
        if mountpoint -q "$mount_dir" 2>/dev/null; then
            umount "$mount_dir" 2>/dev/null || true
            mountpoint -q "$mount_dir" 2>/dev/null && left+=("mount $mount_dir")
        fi
    done

    for loop in ${LAB_BACKUP_LOOP:-} ${LAB_BASE_LOOP:-}; do
        backing=$(losetup -n -O BACK-FILE "$loop" 2>/dev/null)
        case "$backing" in
            "$LAB_IMG"/*) losetup -d "$loop" 2>/dev/null || true ;;
            *) continue ;;  # already gone, or now used by something else
        esac
        backing=$(losetup -n -O BACK-FILE "$loop" 2>/dev/null)
        case "$backing" in "$LAB_IMG"/*) left+=("loop device $loop ($backing)") ;; esac
    done

    for id in ${LAB_ZRAM1:-} ${LAB_ZRAM2:-}; do
        [ -e "/sys/block/zram$id" ] || continue
        # Only reset our own disk: after a reboot the number may belong to zram swap.
        [ "$(blkid -s LABEL -o value "/dev/zram$id" 2>/dev/null)" = ts-lab-system ] || continue
        echo 1 > "/sys/block/zram$id/reset" 2>/dev/null || true
        echo "$id" > /sys/class/zram-control/hot_remove 2>/dev/null || true
        [ -e "/sys/block/zram$id" ] && left+=("zram device /dev/zram$id")
    done

    if [ "${LAB_INSTALLED_UDEV_RULE:-}" = 1 ] && [ -f "$LAB_UDEV_RULE" ]; then
        rm -f "$LAB_UDEV_RULE"
        udevadm control --reload 2>/dev/null || true
        [ -f "$LAB_UDEV_RULE" ] && left+=("udev rule $LAB_UDEV_RULE")
    fi
    if [ "${LAB_STARTED_UDEVD:-}" = 1 ] && [ ${#left[@]} = 0 ]; then
        pkill -x systemd-udevd 2>/dev/null || true
    fi

    if [ ${#left[@]} -gt 0 ]; then
        echo "TEARDOWN INCOMPLETE. Kept $LAB_STATE so teardown can be run again. Still present:" >&2
        printf '  %s\n' "${left[@]}" >&2
        return 1
    fi
    rm -f "$LAB_STATE"
    echo "lab stopped; every recorded mount, process, device and file verified gone"
}

lab_chroot() { chroot "$LAB_ROOT" "$@"; }

lab_app() {  # run the app on the host (SSH-source and backup-host role)
    PYTHONDONTWRITEBYTECODE=1 python3 "$LAB_APP_DIR/timeshift_btrfs_sync.py" "$@"
}

lab_guest_app() {  # run the app inside the virtual Timeshift system
    local args
    args=$(printf ' %q' "$@")
    lab_chroot sh -c "cd $GUEST_APP && PYTHONDONTWRITEBYTECODE=1 python3 timeshift_btrfs_sync.py$args"
}
