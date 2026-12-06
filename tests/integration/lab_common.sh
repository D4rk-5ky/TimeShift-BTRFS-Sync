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

lab_chroot() { chroot "$LAB_ROOT" "$@"; }

lab_app() {  # run the app on the host (SSH-source and backup-host role)
    PYTHONDONTWRITEBYTECODE=1 python3 "$LAB_APP_DIR/timeshift_btrfs_sync.py" "$@"
}

lab_guest_app() {  # run the app inside the virtual Timeshift system
    local args
    args=$(printf ' %q' "$@")
    lab_chroot sh -c "cd $GUEST_APP && PYTHONDONTWRITEBYTECODE=1 python3 timeshift_btrfs_sync.py$args"
}
