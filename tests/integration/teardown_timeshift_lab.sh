#!/usr/bin/env bash
# Stop and remove everything setup_timeshift_lab.sh started or created.
# Usage: teardown_timeshift_lab.sh [--purge]
#   default  stop the lab sshd processes, unmount, detach loop devices, remove
#            the zram disks and the lab udev rule; keep $TS_LAB_DIR (cached
#            guest system, logs and scenario output) for inspection or reuse
#   --purge  also delete $TS_LAB_DIR, including the cached guest system
#
# Only resources recorded in $TS_LAB_DIR/lab-state.env are touched.
set -uo pipefail
# shellcheck source=tests/integration/lab_common.sh
. "$(dirname "$0")/lab_common.sh"

lab_require_opt_in
lab_require_root
purge=0
[ "${1:-}" = --purge ] && purge=1

if [ -f "$LAB_STATE" ]; then
    # shellcheck disable=SC1090
    . "$LAB_STATE"
    root=${LAB_ROOT_RECORDED:-$LAB_ROOT}

    # sshd processes, by their own pid files only.
    if [ -f "$root/run/ts-btrfs-lab-sshd.pid" ]; then
        kill "$(cat "$root/run/ts-btrfs-lab-sshd.pid")" 2>/dev/null || true
    fi
    if [ -f "$LAB_RUN/backup-sshd.pid" ]; then
        kill "$(cat "$LAB_RUN/backup-sshd.pid")" 2>/dev/null || true
        rm -f "$LAB_RUN/backup-sshd.pid"
    fi
    sleep 1

    # Guest mounts (rslave binds, so host /dev and /sys are not affected).
    if mountpoint -q "$root" 2>/dev/null; then
        umount -R "$root" 2>/dev/null || umount -R -l "$root" 2>/dev/null || true
    fi
    for m in "$LAB_MNT/sys" "$LAB_MNT/backup" "$LAB_MNT/base"; do
        mountpoint -q "$m" 2>/dev/null && { umount "$m" 2>/dev/null || umount -l "$m"; }
    done

    for loop in ${LAB_BACKUP_LOOP:-} ${LAB_BASE_LOOP:-}; do
        losetup "$loop" >/dev/null 2>&1 && losetup -d "$loop" 2>/dev/null
    done
    for id in ${LAB_ZRAM1:-} ${LAB_ZRAM2:-}; do
        if [ -e "/sys/block/zram$id" ]; then
            echo 1 > "/sys/block/zram$id/reset" 2>/dev/null || true
            echo "$id" > /sys/class/zram-control/hot_remove 2>/dev/null || true
        fi
    done
    if [ "${LAB_INSTALLED_UDEV_RULE:-}" = 1 ] && [ -f "$LAB_UDEV_RULE" ]; then
        rm -f "$LAB_UDEV_RULE"
        udevadm control --reload 2>/dev/null || true
    fi
    if [ "${LAB_STARTED_UDEVD:-}" = 1 ]; then
        pkill -x systemd-udevd 2>/dev/null || true
    fi
    rm -f "$LAB_STATE"
    echo "lab stopped and devices removed"
else
    echo "no active lab recorded at $LAB_DIR"
fi

if [ "$purge" = 1 ] && [ -d "$LAB_DIR" ]; then
    case "$LAB_DIR" in
        /|/var|/var/tmp|/tmp|/srv|/home|"") echo "refusing to purge unsafe path '$LAB_DIR'" >&2; exit 1 ;;
    esac
    if grep -qs " $LAB_DIR/" /proc/mounts; then
        echo "refusing to purge: something is still mounted below $LAB_DIR" >&2
        exit 1
    fi
    rm -rf --one-file-system "$LAB_DIR"
    echo "purged $LAB_DIR"
fi
