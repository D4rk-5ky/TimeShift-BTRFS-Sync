#!/usr/bin/env bash
# Build a fresh real-Timeshift lab for the integration scenarios.
#
# Opt-in only (TS_BTRFS_INTEGRATION=1) and root only. Use a disposable VM or
# CI runner. See tests/integration/README.md for what this changes on the host.
#
# Result:
#   $TS_LAB_ROOT              virtual Ubuntu on Btrfs (@, @home) over two zram
#                             disks (Timeshift ignores loop devices as system disk)
#   $TS_LAB_ROOT/mnt/ts-top   Btrfs top level; Timeshift snapshots live under
#                             timeshift-btrfs/snapshots
#   127.0.0.1:2222            sshd inside the virtual system (restricted
#                             ts-btrfs-sync-user with the project sudoers rules)
#   127.0.0.1:2223            separate sshd on the host acting as the backup host
#                             for pull restore (own config, keys and pid file)
#   $TS_LAB_DIR/mnt/backup    backup Btrfs disk (sparse loop image), also bound
#                             into the virtual system at /mnt/ts-dst
#
# Keys are generated here for the lab only and are never part of the project.
set -euo pipefail
# shellcheck source=tests/integration/lab_common.sh
. "$(dirname "$0")/lab_common.sh"

lab_require_opt_in
lab_require_root

install_host_packages() {
    if [ "${TS_LAB_SKIP_HOST_PACKAGES:-}" = 1 ]; then
        lab_note "skipping host package installation (TS_LAB_SKIP_HOST_PACKAGES=1)"
        return
    fi
    command -v apt-get >/dev/null || { lab_note "no apt-get: install the required tools yourself"; return; }
    lab_note "installing host packages"
    DEBIAN_FRONTEND=noninteractive apt-get update -q >/dev/null
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends \
        debootstrap btrfs-progs openssh-server openssh-client rsync mbuffer udev \
        util-linux procps python3 ca-certificates >/dev/null
}

build_base_image() {
    # A cached guest system (about 700 MB used) so later setups skip debootstrap.
    local base="$LAB_IMG/base.img" mnt="$LAB_MNT/base" loop
    if [ -f "$LAB_IMG/base.ready" ] && [ -f "$base" ]; then
        lab_note "reusing cached guest system $base"
        return
    fi
    lab_note "building guest system ($LAB_SUITE) with debootstrap; this needs internet once"
    rm -f "$base" "$LAB_IMG/base.ready"
    truncate -s 4G "$base"
    mkfs.btrfs -q -f -L ts-lab-base "$base"
    mkdir -p "$mnt"
    loop=$(losetup -f --show "$base")
    mount -o subvolid=5 "$loop" "$mnt"
    btrfs -q subvolume create "$mnt/@"
    btrfs -q subvolume create "$mnt/@home"
    debootstrap --variant=minbase --components=main,universe "$LAB_SUITE" "$mnt/@" "$LAB_MIRROR" >/dev/null
    # No services may start inside the build chroot.
    printf '#!/bin/sh\nexit 101\n' > "$mnt/@/usr/sbin/policy-rc.d"
    chmod 755 "$mnt/@/usr/sbin/policy-rc.d"
    mount -t proc proc "$mnt/@/proc"
    mount --bind /dev "$mnt/@/dev"
    mount --make-rslave "$mnt/@/dev"
    cp /etc/resolv.conf "$mnt/@/etc/resolv.conf" 2>/dev/null || true
    chroot "$mnt/@" sh -c 'DEBIAN_FRONTEND=noninteractive apt-get update -q >/dev/null &&
        DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends \
            timeshift btrfs-progs openssh-server openssh-client sudo python3 rsync faketime \
            mbuffer util-linux procps >/dev/null && apt-get clean'
    # The build host's keys must not be reused: each lab generates its own.
    rm -f "$mnt/@/etc/ssh/ssh_host_"*
    umount "$mnt/@/dev" "$mnt/@/proc"
    umount "$mnt"
    losetup -d "$loop"
    touch "$LAB_IMG/base.ready"
}

prepare_udev() {
    # Timeshift reads disks through lsblk, which needs udev data for zram disks.
    if ! pgrep -x systemd-udevd >/dev/null; then
        local udevd
        udevd=$(command -v systemd-udevd || echo /lib/systemd/systemd-udevd)
        [ -x "$udevd" ] || lab_die "systemd-udevd is not running and was not found"
        "$udevd" --daemon
        lab_record LAB_STARTED_UDEVD 1
    fi
    if [ ! -f "$LAB_UDEV_RULE" ]; then
        cat > "$LAB_UDEV_RULE" <<'EOF'
# Added by the TimeShift-BTRFS-Sync integration lab; removed by its teardown.
# Probe zram disks like ordinary disks so lsblk/Timeshift see UUID and FSTYPE.
SUBSYSTEM=="block", KERNEL=="zram*", ACTION!="remove", IMPORT{builtin}="blkid"
SUBSYSTEM=="block", KERNEL=="zram*", ENV{ID_FS_UUID_ENC}=="?*", SYMLINK+="disk/by-uuid/$env{ID_FS_UUID_ENC}"
SUBSYSTEM=="block", KERNEL=="zram*", ENV{ID_FS_LABEL_ENC}=="?*", SYMLINK+="disk/by-label/$env{ID_FS_LABEL_ENC}"
EOF
        lab_record LAB_INSTALLED_UDEV_RULE 1
    fi
    udevadm control --reload
}

create_system_disks() {
    modprobe zram 2>/dev/null || true
    [ -w /sys/class/zram-control/hot_add ] || lab_die "zram is not available (modprobe zram failed?)"
    local id1 id2
    id1=$(cat /sys/class/zram-control/hot_add); lab_record LAB_ZRAM1 "$id1"
    id2=$(cat /sys/class/zram-control/hot_add); lab_record LAB_ZRAM2 "$id2"
    echo "$LAB_SYSTEM_DISK_SIZE" > "/sys/block/zram$id1/disksize"
    echo "$LAB_SYSTEM_DISK_SIZE" > "/sys/block/zram$id2/disksize"
    # Two devices with RAID1 metadata from the start: Timeshift needs >= 1 GB free.
    mkfs.btrfs -q -f -L ts-lab-system -d raid0 -m raid1 "/dev/zram$id1" "/dev/zram$id2"
    udevadm trigger --action=change --subsystem-match=block
    udevadm settle -t 10 || true
    SYS_DEV=/dev/zram$id1
    SYS_UUID=$(blkid -s UUID -o value "$SYS_DEV")
    lab_record LAB_SYSTEM_DEVICE "$SYS_DEV"
    lab_record LAB_SYSTEM_UUID "$SYS_UUID"

    lab_note "copying the guest system onto the Btrfs system disk"
    local base_loop
    base_loop=$(losetup -f --show -r "$LAB_IMG/base.img")
    lab_record LAB_BASE_LOOP "$base_loop"
    mkdir -p "$LAB_MNT/base" "$LAB_MNT/sys"
    mount -o ro,subvolid=5 "$base_loop" "$LAB_MNT/base"
    mount -o subvolid=5 "$SYS_DEV" "$LAB_MNT/sys"
    btrfs -q subvolume create "$LAB_MNT/sys/@"
    btrfs -q subvolume create "$LAB_MNT/sys/@home"
    rsync -aHAX "$LAB_MNT/base/@/" "$LAB_MNT/sys/@/"
    rsync -aHAX "$LAB_MNT/base/@home/" "$LAB_MNT/sys/@home/"
    umount "$LAB_MNT/base"
}

create_backup_disk() {
    rm -f "$LAB_IMG/backup.img"
    truncate -s "$LAB_BACKUP_SIZE" "$LAB_IMG/backup.img"
    mkfs.btrfs -q -f -L ts-lab-backup "$LAB_IMG/backup.img"
    local loop
    loop=$(losetup -f --show "$LAB_IMG/backup.img")
    lab_record LAB_BACKUP_LOOP "$loop"
    mkdir -p "$LAB_MNT/backup"
    mount "$loop" "$LAB_MNT/backup"
}

mount_guest() {
    local r=$LAB_ROOT
    mkdir -p "$r"
    mount -o subvol=@ "$SYS_DEV" "$r"
    mount -o subvol=@home "$SYS_DEV" "$r/home"
    # rslave: unmounting the lab later can never propagate to the host's /dev or /sys.
    mount --rbind /dev "$r/dev"; mount --make-rslave "$r/dev"
    mount --rbind /sys "$r/sys"; mount --make-rslave "$r/sys"
    mount -t proc proc "$r/proc"
    mount -t tmpfs tmpfs "$r/run"
    mkdir -p "$r/run/udev" "$r/run/sshd"
    mount --bind /run/udev "$r/run/udev"
    mkdir -p "$r$GUEST_TOP" "$r$GUEST_BACKUP"
    mount -o subvolid=5 "$SYS_DEV" "$r$GUEST_TOP"
    mount --bind "$LAB_MNT/backup" "$r$GUEST_BACKUP"

    printf 'UUID=%s / btrfs subvol=@ 0 0\nUUID=%s /home btrfs subvol=@home 0 0\n' \
        "$SYS_UUID" "$SYS_UUID" > "$r/etc/fstab"
    printf '127.0.0.1 localhost\n127.0.1.1 %s\n' "$(hostname)" > "$r/etc/hosts"
    mkdir -p "$r/etc/timeshift" "$r/home/example_user"
    python3 - "$r/etc/timeshift/timeshift.json" "$SYS_UUID" <<'EOF'
import json, sys
path, uuid = sys.argv[1:]
config = {
    "backup_device_uuid": uuid, "parent_device_uuid": "", "do_first_run": "false",
    "btrfs_mode": "true", "include_btrfs_home_for_backup": "true",
    "include_btrfs_home_for_restore": "false", "stop_cron_emails": "true",
    "schedule_monthly": "true", "schedule_weekly": "true", "schedule_daily": "true",
    "schedule_hourly": "true", "schedule_boot": "false",
    "count_monthly": "2", "count_weekly": "2", "count_daily": "2", "count_hourly": "2",
    "count_boot": "5", "date_format": "%Y-%m-%d %H:%M:%S", "exclude": [], "exclude-apps": [],
}
with open(path, "w") as handle:
    json.dump(config, handle, indent=2)
EOF
}

configure_source_ssh() {
    local r=$LAB_ROOT
    lab_chroot sh -c "id $SYNC_USER >/dev/null 2>&1 || useradd -m -s /bin/bash $SYNC_USER"
    # '*' = no usable password but not locked, so key login works with PAM.
    lab_chroot usermod -p '*' "$SYNC_USER"
    grep -v '^#' "$LAB_APP_DIR/sudoers/source-minimal.example" > "$r/etc/sudoers.d/ts-btrfs-source"
    # Restore rights documented in README ("For an unprivileged restore ...").
    echo "$SYNC_USER ALL=(root) NOPASSWD: /usr/bin/test, /usr/bin/ls, /usr/bin/base64, /usr/bin/mkdir, /usr/bin/tee, /usr/bin/chmod, /usr/bin/mv, /usr/bin/rm, /usr/bin/rmdir" \
        > "$r/etc/sudoers.d/ts-btrfs-restore"
    # Lab-only: log every sudo command in the virtual system (one line each),
    # so run_timeshift_scenarios.sh can count what the app really runs there.
    printf 'Defaults logfile=/var/log/ts-btrfs-lab-sudo.log\nDefaults loglinelen=0\n' > "$r/etc/sudoers.d/ts-btrfs-lab-log"
    chmod 440 "$r/etc/sudoers.d/ts-btrfs-source" "$r/etc/sudoers.d/ts-btrfs-restore" "$r/etc/sudoers.d/ts-btrfs-lab-log"
    lab_chroot visudo -c >/dev/null

    ssh-keygen -q -t ed25519 -N '' -C ts-btrfs-lab-source -f "$LAB_KEYS/id_source"
    local home="$r/home/$SYNC_USER/.ssh"
    mkdir -p "$home"
    cp "$LAB_KEYS/id_source.pub" "$home/authorized_keys"
    lab_chroot sh -c "chown -R $SYNC_USER: /home/$SYNC_USER/.ssh && chmod 700 /home/$SYNC_USER/.ssh && chmod 600 /home/$SYNC_USER/.ssh/authorized_keys"
    lab_chroot ssh-keygen -A >/dev/null
    cat > "$r/etc/ssh/sshd_config.d/ts-btrfs-lab.conf" <<EOF
Port $LAB_SOURCE_PORT
ListenAddress 127.0.0.1
PasswordAuthentication no
KbdInteractiveAuthentication no
PidFile /run/ts-btrfs-lab-sshd.pid
EOF
    lab_chroot /usr/sbin/sshd -t
    lab_chroot /usr/sbin/sshd
    sleep 1
    ssh-keyscan -p "$LAB_SOURCE_PORT" 127.0.0.1 2>/dev/null > "$LAB_KEYS/known_hosts"
    [ -s "$LAB_KEYS/known_hosts" ] || lab_die "virtual-system sshd did not answer on port $LAB_SOURCE_PORT"
}

configure_backup_ssh() {
    # The host plays the backup server for pull restore. Its sshd uses only lab
    # files (config, host key, authorized keys, pid) and never reads /etc/ssh.
    local r=$LAB_ROOT sshd
    sshd=$(command -v sshd || echo /usr/sbin/sshd)
    [ -x "$sshd" ] || lab_die "sshd not found on the host"
    mkdir -p /run/sshd "$r/root/.ssh"
    chmod 700 "$r/root/.ssh"
    lab_chroot ssh-keygen -q -t ed25519 -N '' -C ts-btrfs-lab-pull -f /root/.ssh/id_pull_lab
    cp "$r/root/.ssh/id_pull_lab.pub" "$LAB_KEYS/backup_authorized_keys"
    chmod 600 "$LAB_KEYS/backup_authorized_keys"
    ssh-keygen -q -t ed25519 -N '' -C ts-btrfs-lab-backup-host -f "$LAB_KEYS/backup_host_ed25519"
    cat > "$LAB_RUN/backup_sshd_config" <<EOF
Port $LAB_BACKUP_PORT
ListenAddress 127.0.0.1
HostKey $LAB_KEYS/backup_host_ed25519
PidFile $LAB_RUN/backup-sshd.pid
AuthorizedKeysFile $LAB_KEYS/backup_authorized_keys
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
StrictModes no
EOF
    "$sshd" -t -f "$LAB_RUN/backup_sshd_config"
    "$sshd" -f "$LAB_RUN/backup_sshd_config"
    sleep 1
    lab_chroot sh -c "ssh-keyscan -p $LAB_BACKUP_PORT 127.0.0.1 2>/dev/null > /root/.ssh/known_hosts_lab"
    [ -s "$r/root/.ssh/known_hosts_lab" ] || lab_die "backup-host sshd did not answer on port $LAB_BACKUP_PORT"
}

write_host_config() {
    cat > "$LAB_CFG/ssh.toml" <<EOF
# Generated by setup_timeshift_lab.sh for the integration lab only.
name = "lab-ssh"
default_dry_run = true
log_dir = "$LAB_LOGS"

[source]
mode = "ssh"
snapshot_root = "$GUEST_SNAPSHOTS"
cache_root = "$GUEST_TOP/ts-btrfs-cache"
subvolumes = ["@", "@home"]
sudo = "sudo -n"

[ssh]
host = "127.0.0.1"
port = $LAB_SOURCE_PORT
user = "$SYNC_USER"
identity_file = "$LAB_KEYS/id_source"
extra_args = ["-o", "UserKnownHostsFile=$LAB_KEYS/known_hosts", "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes"]

[destination]
target_root = "$LAB_MNT/backup/backup-ssh"
sudo = ""

[retention]
hourly = 2
daily = 2
weekly = 1
monthly = 1
boot = 1

[manual_snapshot]
enabled = false
EOF
}

# --- main -------------------------------------------------------------------
if [ -f "$LAB_STATE" ]; then
    lab_note "removing the previous lab first"
    "$LAB_TESTS_DIR/teardown_timeshift_lab.sh" || lab_die "the previous lab could not be removed completely"
fi
# Only a new, empty or lab-marked folder is used, and only at a safe location.
lab_check_dirs_for_setup
install_host_packages
lab_require_commands debootstrap mkfs.btrfs btrfs losetup blkid udevadm rsync ssh ssh-keygen ssh-keyscan pgrep python3 chroot realpath
lab_mark_dir
mkdir -p "$LAB_IMG" "$LAB_MNT" "$LAB_KEYS" "$LAB_CFG" "$LAB_LOGS" "$LAB_OUT" "$LAB_RUN"
chmod 700 "$LAB_DIR" "$LAB_KEYS"
# Clear the previous run's generated files, including the scenario wrapper
# folder in run/; these folders only hold lab-generated content.
rm -rf --one-file-system -- "${LAB_KEYS:?}"/id_source* "${LAB_KEYS:?}"/backup_* "${LAB_KEYS:?}/known_hosts" "${LAB_RUN:?}"/* "${LAB_CFG:?}"/* "${LAB_OUT:?}"/* "${LAB_LOGS:?}"/*
: > "$LAB_STATE"
lab_record LAB_ROOT_RECORDED "$LAB_ROOT"

build_base_image
prepare_udev
create_system_disks
create_backup_disk
mount_guest
configure_source_ssh
configure_backup_ssh
mkdir -p "$LAB_ROOT$GUEST_APP" "$LAB_ROOT/etc/ts-btrfs-sync" "$LAB_ROOT/var/lib/ts-btrfs-sync"
write_host_config
lab_note "lab ready: system $SYS_DEV (UUID $SYS_UUID), guest root $LAB_ROOT, work dir $LAB_DIR"
lab_chroot timeshift --version 2>/dev/null | head -1 || true
