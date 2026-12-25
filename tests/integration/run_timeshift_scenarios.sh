#!/usr/bin/env bash
# Run the real-Timeshift scenarios against a fresh lab from setup_timeshift_lab.sh.
#
# Opt-in only (TS_BTRFS_INTEGRATION=1) and root only. Every snapshot is created,
# tagged, scheduled, deleted or listed by real Timeshift commands; the app under
# test is this project checkout ($TS_LAB_APP_DIR overrides it).
#
# Output: one PASS/FAIL line per check and "RESULT: N passed, M failed".
# Exit code 0 only when every check passed. Full command output goes to
# $TS_LAB_DIR/out/*.out and the app's own logs to $TS_LAB_DIR/logs.
set -uo pipefail
# shellcheck source=tests/integration/lab_common.sh
. "$(dirname "$0")/lab_common.sh"

lab_require_opt_in
lab_require_root
lab_load_state
[ -e "$LAB_RUN/scenarios.started" ] && lab_die "scenarios already ran on this lab; run setup_timeshift_lab.sh again for a clean one"
touch "$LAB_RUN/scenarios.started"
export PYTHONDONTWRITEBYTECODE=1

SNAPS="$LAB_ROOT$GUEST_SNAPSHOTS"
BACKUP="$LAB_MNT/backup"
SSH_REPO="$BACKUP/backup-ssh/snapshots"
LOCAL_REPO="$BACKUP/backup-local/snapshots"
CONFIRM='I UNDERSTAND TIMESHIFT MAY DELETE RESTORED SNAPSHOTS OR OLDER THAN RESTORED SNAPSHOTS'
pass=0 fail=0
ok() { echo "PASS: $*"; pass=$((pass + 1)); }
bad() { echo "FAIL: $*"; fail=$((fail + 1)); }
out() { echo "$LAB_OUT/$1.out"; }

# Timeshift's own listing (date names only) and tags from its info.json.
ts_dates() { lab_chroot timeshift --list 2>/dev/null | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}' | sort -u; }
ts_count() { ts_dates | wc -l; }
# Timeshift writes words (ondemand boot hourly daily weekly monthly) in info.json.
TAG_LETTERS='{"ondemand": "O", "boot": "B", "hourly": "H", "daily": "D", "weekly": "W", "monthly": "M"}'
info_tags() {
    python3 -c 'import json,sys; m=json.loads(sys.argv[2]); t=json.load(open(sys.argv[1])).get("tags",""); print("".join(sorted(m.get(w, w) for w in t.split())))' \
        "$SNAPS/$1/info.json" "$TAG_LETTERS"
}

create() {  # TAGS|O COMMENT [FAKETIME_OFFSET] -> prints the new snapshot name
    date +%s%N >> "$LAB_ROOT/home/example_user/notes.txt"
    head -c 500000 /dev/urandom > "$LAB_ROOT/var/lib/lab-$(date +%s%N).bin"
    sleep 1.1
    local tag_args="" fake=""
    [ "$1" = O ] || tag_args="--tags $1"
    [ -n "${3:-}" ] && fake="faketime -f '$3'"
    lab_chroot sh -c "$fake timeshift --create --scripted $tag_args --comments '$2' 2>&1" \
        | grep -o "Tagged snapshot '[0-9_-]*'" | grep -oE '[0-9][0-9_-]+' | head -1
}

derive_config() {  # NEW_NAME TARGET CACHE [python-replacement-pairs...]
    python3 - "$LAB_CFG/ssh.toml" "$LAB_CFG/$1.toml" "$@" <<'EOF'
import re, sys
src, dst, name, target, cache, *pairs = sys.argv[1:]
text = open(src).read()
text = re.sub(r'(?m)^name = .*$', f'name = "lab-{name}"', text)
text = re.sub(r'(?m)^target_root = .*$', f'target_root = "{target}"', text)
text = re.sub(r'(?m)^cache_root = .*$', f'cache_root = "{cache}"', text)
for old, new in zip(pairs[::2], pairs[1::2]):
    assert old in text, old
    text = text.replace(old, new, 1)
open(dst, "w").write(text)
EOF
}

state_tags_match_timeshift() {  # CONFIG -> prints mismatches, returns 1 if any
    lab_app show-state --config "$1" --json > "$LAB_OUT/state.json" 2>/dev/null || { echo "show-state failed"; return 1; }
    python3 - "$LAB_OUT/state.json" "$SNAPS" "$TAG_LETTERS" <<'EOF'
import json, os, sys
state = json.load(open(sys.argv[1]))
snaps = sys.argv[2]
words = json.loads(sys.argv[3])
def letters(value):
    if isinstance(value, str):
        value = value.split()
    return "".join(sorted(words.get(item, item) for item in value or []))
bad = checked = 0
for name, entry in sorted(state.get("snapshots", {}).items()):
    info = os.path.join(snaps, name, "info.json")
    if not os.path.exists(info):
        continue
    checked += 1
    want = letters(json.load(open(info)).get("tags", ""))
    have = letters(entry.get("tags", ""))
    if want != have:
        bad += 1
        print(f"  {name}: state tags {have or '-'} != Timeshift {want or '-'}")
print(f"  {checked} synced dates compared with Timeshift info.json tags")
sys.exit(1 if bad or not checked else 0)
EOF
}

restore_input() { printf '%s\nRESTORE SNAPSHOT\n%s\n' "$CONFIRM" "$1"; }

common_dates() {  # REPO_DIR -> dates in both the repo and Timeshift, oldest first
    comm -12 <(ls "$1" | sort) <(ts_dates)
}

# Test the current checkout inside the guest too (local mode and pull restore).
rsync -a --delete --exclude .git --exclude __pycache__ --exclude .pytest_cache \
    "$LAB_APP_DIR/" "$LAB_ROOT$GUEST_APP/"

# 1. Real Timeshift snapshots with every tag: M W D+W D B O H H H ------------
for spec in "M:monthly" "W:weekly" "D,W:daily and weekly" "D:daily" "B:boot" "O:DB migration" "H:" "H:" "H:"; do
    create "${spec%%:*}" "${spec#*:}" >/dev/null
done
tags=$(for d in $(ts_dates); do info_tags "$d"; done | sort | tr '\n' ' ')
[ "$(ts_count)" = 9 ] && echo "$tags" | grep -q 'DW' && echo "$tags" | grep -q 'M' && echo "$tags" | grep -q 'B' \
    && ok "Timeshift created 9 snapshots, tags: $tags" || bad "Timeshift snapshots: $(ts_count), tags: $tags"

# 2. SSH sync: full + incremental, byte-exact, tags parsed --------------------
lab_app sync --config "$LAB_CFG/ssh.toml" --run > "$(out sync-1)" 2>&1 \
    && ok "SSH sync: $(grep -E 'full syncs|incremental syncs' "$(out sync-1)" | tr -s ' ' | tr '\n' ' ')" \
    || bad "SSH sync: $(tail -1 "$(out sync-1)")"
r=$("$LAB_TESTS_DIR/verify_backup.sh" "$SNAPS" "$SSH_REPO" | tail -1) && ok "integrity:$r" || bad "integrity:$r"
r=$(state_tags_match_timeshift "$LAB_CFG/ssh.toml") && ok "state tags match Timeshift:${r##*$'\n'}" || bad "tags: $r"
migration=$(for d in $(ts_dates); do grep -q 'DB migration' "$SNAPS/$d/info.json" && echo "$d"; done | head -1)
lab_app show-state --config "$LAB_CFG/ssh.toml" | grep "$migration" | grep -qE "${migration}[[:space:]]+O[[:space:]]" \
    && ok "comment 'DB migration' is not read as tags (stays O)" || bad "comment parsed as tags for $migration"

# 3. Lost send-cache: a non-empty backup is never mixed or overwritten --------
first=$(ts_dates | head -1)
derive_config lostcache "$BACKUP/backup-lostcache" "$GUEST_TOP/ts-btrfs-cache-lostcache"
lab_app sync --config "$LAB_CFG/lostcache.toml" --run --snapshot "$first" > "$(out lostcache-1)" 2>&1 || bad "lost-cache seed sync"
for p in "$LAB_ROOT$GUEST_TOP/ts-btrfs-cache-lostcache"/*/*; do btrfs -q subvolume delete "$p" >/dev/null; done
for d in "$LAB_ROOT$GUEST_TOP/ts-btrfs-cache-lostcache"/*; do btrfs -q subvolume delete "$d" >/dev/null 2>&1 || rmdir "$d"; done
before=$(ls "$BACKUP/backup-lostcache/snapshots")
lab_app sync --config "$LAB_CFG/lostcache.toml" --run > "$(out lostcache-2)" 2>&1; rc=$?
after=$(ls "$BACKUP/backup-lostcache/snapshots")
[ "$rc" -ne 0 ] && [ "$before" = "$after" ] && grep -q 'refuses' "$(out lostcache-2)" \
    && ok "lost send-cache: run refused (exit $rc), backup unchanged" || bad "lost cache rc=$rc"

# 4. Next hourly snapshot: incremental send and paired prune -------------------
create H "" >/dev/null
lab_app sync --config "$LAB_CFG/ssh.toml" --run --prune --yes-delete > "$(out sync-2)" 2>&1 \
    && ok "incremental + prune: $(grep -E 'incremental syncs|^[[:space:]]+cleaned snapshots' "$(out sync-2)" | tr -s ' ' | tr '\n' ' ')" \
    || bad "incremental + prune: $(tail -1 "$(out sync-2)")"

# 5. App-created on-demand snapshots: own retention, user O snapshots kept -----
derive_config manual "$BACKUP/backup-ssh" "$GUEST_TOP/ts-btrfs-cache" \
    $'[manual_snapshot]\nenabled = false' $'[manual_snapshot]\nenabled = true\ncleanup_enabled = true\nretention_count = 2'
sed -i 's/^name = .*/name = "lab-ssh"/' "$LAB_CFG/manual.toml"
for i in 1 2 3; do
    echo "manual $i" >> "$LAB_ROOT/home/example_user/notes.txt"
    lab_app sync --config "$LAB_CFG/manual.toml" --run --prune --yes-delete > "$(out manual-$i)" 2>&1 || bad "manual run $i"
    sleep 1.2
done
n=$(lab_chroot timeshift --list 2>/dev/null | grep -c 'automatic on-demand')
u=$(lab_chroot timeshift --list 2>/dev/null | grep -c 'DB migration')
[ "$n" = 2 ] && [ "$u" = 1 ] && ok "app on-demand retention: 2 kept via Timeshift delete; user O kept" || bad "app O=$n user O=$u"

# 6. Timeshift's own scheduler (timeshift --check) over ~6 weeks --------------
#    faketime moves Timeshift's clock; Timeshift itself decides H/D/W/M tags and
#    removes what its own counts expire. The app syncs and prunes after each step.
made=""
for off in +1h +2h +1d +26h +2d +8d +9d +16d +36d +40d; do
    date +%s%N >> "$LAB_ROOT/home/example_user/notes.txt"
    head -c 1000000 /dev/urandom > "$LAB_ROOT/var/lib/schedule${off}.bin"
    lab_chroot sh -c "faketime -f '$off' timeshift --check --scripted" > "$(out check$off)" 2>&1
    made="$made $(grep -o "Tagged snapshot '[0-9_-]*': [a-z]*" "$(out check$off)" | awk '{print $NF}' | tr '\n' ' ')"
    lab_app sync --config "$LAB_CFG/ssh.toml" --run --prune --yes-delete > "$(out schedule$off)" 2>&1 \
        || bad "sync after timeshift --check $off: $(tail -1 "$(out schedule$off)")"
done
for level in hourly daily weekly monthly; do
    echo "$made" | grep -q "$level" || bad "timeshift --check never created a $level snapshot"
done
echo "$made" | grep -q monthly && echo "$made" | grep -q weekly && echo "$made" | grep -q daily \
    && ok "timeshift --check created H/D/W/M snapshots, app synced after every step"
r=$(state_tags_match_timeshift "$LAB_CFG/ssh.toml") && ok "after schedule, state tags follow Timeshift:${r##*$'\n'}" || bad "schedule tags: $r"
r=$("$LAB_TESTS_DIR/verify_backup.sh" "$SNAPS" "$SSH_REPO" | tail -1) && ok "integrity after schedule:$r" || bad "integrity after schedule:$r"

# 6b. Reads do not grow with the number of snapshots ---------------------------
#     A sync with nothing to do must read every root with a fixed number of
#     commands: no Btrfs or sudo command may name a single snapshot date, on the
#     Timeshift machine (lab sudo log) or on the backup host (logging btrfs
#     wrapper). One SSH session reads the connection, the source paths, the
#     inventory and the filesystem identity, and the Timeshift UUID check runs.
mkdir -p "$LAB_RUN/bin"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> %s\nexec /usr/bin/btrfs "$@"\n' "$LAB_OUT/destination-btrfs.log" > "$LAB_RUN/bin/btrfs-logged"
printf '#!/bin/sh\necho session >> %s\nexec /usr/bin/ssh "$@"\n' "$LAB_OUT/ssh-sessions.log" > "$LAB_RUN/bin/ssh"
chmod 755 "$LAB_RUN/bin/btrfs-logged" "$LAB_RUN/bin/ssh"
derive_config counted "$BACKUP/backup-ssh" "$GUEST_TOP/ts-btrfs-cache" \
    $'[destination]\ntarget_root' $'[destination]\nbtrfs_command = "'"$LAB_RUN/bin/btrfs-logged"$'"\ntarget_root'
sed -i 's/^name = .*/name = "lab-ssh"/' "$LAB_CFG/counted.toml"
guest_log="$LAB_ROOT/var/log/ts-btrfs-lab-sudo.log"
dates_now=$(ls "$SSH_REPO" | wc -l)
before=$(wc -l < "$guest_log" 2>/dev/null || echo 0)
: > "$LAB_OUT/destination-btrfs.log"; : > "$LAB_OUT/ssh-sessions.log"
PATH="$LAB_RUN/bin:$PATH" lab_app sync --config "$LAB_CFG/counted.toml" --run > "$(out counted-sync)" 2>&1; rc=$?
tail -n +"$((before + 1))" "$guest_log" > "$LAB_OUT/guest-sudo.log"
date_re='/[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}'
guest_total=$(grep -c 'COMMAND=' "$LAB_OUT/guest-sudo.log")
guest_dated=$(grep 'COMMAND=' "$LAB_OUT/guest-sudo.log" | grep -cE "$date_re")
dest_total=$(wc -l < "$LAB_OUT/destination-btrfs.log")
dest_dated=$(grep -cE "$date_re" "$LAB_OUT/destination-btrfs.log")
ssh_total=$(wc -l < "$LAB_OUT/ssh-sessions.log")
summary="$dates_now dates in backup: $ssh_total SSH sessions, $guest_total sudo on Timeshift machine, $dest_total btrfs on backup host"
uuid_skipped=$(grep -c 'UUID check skipped' "$(out counted-sync)")
if [ "$rc" = 0 ] && [ "$guest_dated" = 0 ] && [ "$dest_dated" = 0 ] && [ "$guest_total" -le 15 ] \
    && [ "$dest_total" -le 15 ] && [ "$ssh_total" -le 1 ] && [ "$uuid_skipped" = 0 ]; then
    ok "sync with nothing to do reads each root once, no per-date command ($summary)"
else
    bad "per-date or excess reads (rc=$rc, dated: $guest_dated guest / $dest_dated backup host; UUID check skipped: $uuid_skipped; $summary)"
fi

# 6c. list-snapshots: one SSH session for Timeshift, snapshots and cache -------
#     Three complete tables, no sudo Btrfs usage/show fallback (findmnt names the
#     filesystem of the cache subvolume, where df prints "-"), and no per-date read.
before=$(wc -l < "$guest_log" 2>/dev/null || echo 0)
: > "$LAB_OUT/destination-btrfs.log"; : > "$LAB_OUT/ssh-sessions.log"
PATH="$LAB_RUN/bin:$PATH" lab_app list-snapshots --config "$LAB_CFG/counted.toml" > "$(out counted-list)" 2>&1; rc=$?
tail -n +"$((before + 1))" "$guest_log" > "$LAB_OUT/guest-sudo-list.log"
guest_total=$(grep -c 'COMMAND=' "$LAB_OUT/guest-sudo-list.log")
guest_dated=$(grep 'COMMAND=' "$LAB_OUT/guest-sudo-list.log" | grep -cE "$date_re")
fallback=$(grep 'COMMAND=' "$LAB_OUT/guest-sudo-list.log" | grep -cE 'filesystem (usage|show)')
dest_fallback=$(grep -cE 'filesystem (usage|show)' "$LAB_OUT/destination-btrfs.log")
ssh_total=$(wc -l < "$LAB_OUT/ssh-sessions.log")
status_ok=$(grep -c '^Status   : OK' "$(out counted-list)")
summary="$ssh_total SSH sessions, $guest_total sudo on Timeshift machine, $(wc -l < "$LAB_OUT/destination-btrfs.log") btrfs on backup host"
if [ "$rc" = 0 ] && [ "$ssh_total" = 1 ] && [ "$guest_dated" = 0 ] && [ "$fallback" = 0 ] \
    && [ "$dest_fallback" = 0 ] && [ "$status_ok" = 3 ] && grep -q 'type and mountpoint from findmnt' "$(out counted-list)"; then
    ok "list-snapshots reads the Timeshift machine in one session, three tables OK ($summary)"
else
    bad "list-snapshots reads (rc=$rc, OK tables $status_ok, dated $guest_dated, usage/show $fallback guest / $dest_fallback backup host; $summary)"
fi

# 6d. A failed notification is never a silent success -----------------------
#     MQTT pointed at a closed local port: a dry-run prune itself succeeds, the run
#     ends "completed with warnings" (exit 4) and names the failed channel.
{ cat "$LAB_CFG/counted.toml"; printf '\n[mqtt]\nenabled = true\nhost = "127.0.0.1"\nport = 9\n'; } > "$LAB_CFG/notify.toml"
lab_app prune --config "$LAB_CFG/notify.toml" --dry-run > "$(out notify-warning)" 2>&1; rc=$?
if [ "$rc" = 4 ] && grep -q 'COMPLETED WITH WARNINGS' "$(out notify-warning)" \
    && grep -q 'MQTT notification failed' "$(out notify-warning)"; then
    ok "failed MQTT notification: exit 4, completed with warnings, channel named"
else
    bad "failed MQTT notification not reported (rc=$rc)"
fi

# 7. Source clock skew: a later-named snapshot must not hide a new one --------
create H "clock-ahead" "+45d" >/dev/null
lab_app sync --config "$LAB_CFG/ssh.toml" --run > "$(out skew-0)" 2>&1 || bad "sync of clock-ahead snapshot"
skewed=$(create O "after clock fix")
lab_app sync --config "$LAB_CFG/ssh.toml" --run > "$(out skew-1)" 2>&1; rc=$?
[ "$rc" -ne 0 ] && grep -q "$skewed" "$(out skew-1)" && grep -q 'NOT BACKED UP (SOURCE CLOCK SKEW)' "$(out skew-1)" \
    && ok "clock skew reported, run failed (exit $rc) naming $skewed" || bad "clock skew rc=$rc"
lab_app sync --config "$LAB_CFG/ssh.toml" --run --snapshot "$skewed" > "$(out skew-fix)" 2>&1 \
    && lab_app sync --config "$LAB_CFG/ssh.toml" --run > "$(out skew-after)" 2>&1 \
    && ok "recovered with --snapshot $skewed; next normal sync clean" || bad "clock skew recovery"

# 8. SIGTERM during a throttled transfer: exit 143, nothing left running -------
derive_config quiet "$BACKUP/backup-ssh" "$GUEST_TOP/ts-btrfs-cache" \
    '[destination]' $'[stream]\nuse_mbuffer = true\nmbuffer_rate = "5M"\nmbuffer_size = "64M"\nmbuffer_extra_args = ["-q"]\n\n[destination]'
sed -i 's/^name = .*/name = "lab-ssh"/' "$LAB_CFG/quiet.toml"
head -c 120000000 /dev/urandom > "$LAB_ROOT/var/lib/lab-big.bin"
big=$(create H "big" "+46d")
( lab_app sync --config "$LAB_CFG/quiet.toml" --run > "$(out term)" 2>&1; echo $? > "$LAB_OUT/term.rc" ) &
for _ in $(seq 1 200); do pgrep -f 'btrfs receive' >/dev/null && break; sleep 0.3; done
sleep 3
kill -TERM "$(pgrep -f "sync --config $LAB_CFG/quiet.toml" | head -1)" 2>/dev/null
wait; sleep 1
orphans=$(pgrep -fc "btrfs receive|mbuffer|ssh -p $LAB_SOURCE_PORT" || true)
[ "$(cat "$LAB_OUT/term.rc")" = 143 ] && [ "$orphans" = 0 ] \
    && ok "SIGTERM: exit 143, no orphaned transfer processes" || bad "SIGTERM rc=$(cat "$LAB_OUT/term.rc") orphans=$orphans"
lab_app sync --config "$LAB_CFG/ssh.toml" --run > "$(out term-recover)" 2>&1 && [ -d "$SSH_REPO/$big" ] \
    && ok "rerun completed interrupted date $big" || bad "recovery after SIGTERM"
rm -f "$LAB_ROOT/var/lib/lab-big.bin"

# 9. Push restore: app on the backup host, Timeshift over SSH -----------------
derive_config push "$BACKUP/backup-ssh" "$GUEST_TOP/ts-btrfs-cache" '[manual_snapshot]' $'[restore]\nmode = "ssh-target"\n\n[manual_snapshot]'
sed -i 's/^name = .*/name = "lab-ssh"/' "$LAB_CFG/push.toml"
d=$(common_dates "$SSH_REPO" | head -1)
lab_chroot timeshift --delete --snapshot "$d" --scripted --yes >/dev/null 2>&1
restore_input "$d" | lab_app restore --config "$LAB_CFG/push.toml" --snapshot "$d" --run \
    --i-understand-this-modifies-timeshift > "$(out restore-push)" 2>&1
ts_dates | grep -qx "$d" && cmp -s "$SNAPS/$d/info.json" "$SSH_REPO/$d/info.json" \
    && ok "push restore over SSH (piped confirmations): $d back in Timeshift, tags $(info_tags "$d")" \
    || bad "push restore: $(tail -1 "$(out restore-push)")"

# 10. Pull restore: app on the Timeshift machine, backup host over SSH --------
cat > "$LAB_ROOT/etc/ts-btrfs-sync/pull-restore.toml" <<EOF
name = "lab-pull-restore"
default_dry_run = true
lock_file = "/var/lib/ts-btrfs-sync/restore.lock"

[source]
mode = "local"
snapshot_root = "$GUEST_SNAPSHOTS"
cache_root = "$GUEST_TOP/ts-btrfs-cache"
subvolumes = ["@", "@home"]
sudo = ""

[restore]
mode = "ssh"

[ssh]
host = "127.0.0.1"
port = $LAB_BACKUP_PORT
user = "root"
identity_file = "/root/.ssh/id_pull_lab"
extra_args = ["-o", "UserKnownHostsFile=/root/.ssh/known_hosts_lab", "-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes"]

[destination]
target_root = "$LAB_MNT/backup/backup-ssh"
sudo = ""
EOF
d=$(common_dates "$SSH_REPO" | sed -n 2p)
lab_chroot timeshift --delete --snapshot "$d" --scripted --yes >/dev/null 2>&1
restore_input "$d" | lab_guest_app restore --config /etc/ts-btrfs-sync/pull-restore.toml --snapshot "$d" --run \
    --i-understand-this-modifies-timeshift > "$(out restore-pull)" 2>&1
ts_dates | grep -qx "$d" && cmp -s "$SNAPS/$d/info.json" "$SSH_REPO/$d/info.json" \
    && ok "pull restore from the SSH backup host: $d back in Timeshift, tags $(info_tags "$d")" \
    || bad "pull restore: $(tail -1 "$(out restore-pull)")"

# 11. Local mode inside the Timeshift machine: sync, then restore -------------
cat > "$LAB_ROOT/etc/ts-btrfs-sync/local.toml" <<EOF
name = "lab-local"
default_dry_run = true

[source]
mode = "local"
snapshot_root = "$GUEST_SNAPSHOTS"
cache_root = "$GUEST_TOP/ts-btrfs-cache-local"
subvolumes = ["@", "@home"]
sudo = ""

[destination]
target_root = "$GUEST_BACKUP/backup-local"
sudo = ""
EOF
lab_guest_app sync --config /etc/ts-btrfs-sync/local.toml --run > "$(out local-sync)" 2>&1 \
    && ok "local-mode sync: $(grep -E 'full syncs|incremental syncs' "$(out local-sync)" | tr -s ' ' | tr '\n' ' ')" \
    || bad "local sync: $(tail -1 "$(out local-sync)")"
d=$(common_dates "$LOCAL_REPO" | head -1)
lab_chroot timeshift --delete --snapshot "$d" --scripted --yes >/dev/null 2>&1
restore_input "$d" | lab_guest_app restore --config /etc/ts-btrfs-sync/local.toml --snapshot "$d" --run \
    --i-understand-this-modifies-timeshift > "$(out restore-local)" 2>&1
ts_dates | grep -qx "$d" && ok "local restore: $d back in Timeshift" || bad "local restore: $(tail -1 "$(out restore-local)")"

# 12. Final integrity of both repositories, and no key material in output -----
r=$("$LAB_TESTS_DIR/verify_backup.sh" "$SNAPS" "$SSH_REPO" | tail -1) && ok "final integrity, SSH repository:$r" || bad "final SSH integrity:$r"
r=$("$LAB_TESTS_DIR/verify_backup.sh" "$SNAPS" "$LOCAL_REPO" | tail -1) && ok "final integrity, local repository:$r" || bad "final local integrity:$r"
key_line=$(sed -n 2p "$LAB_KEYS/id_source")
if grep -rqs -e 'PRIVATE KEY' -e "$key_line" "$LAB_OUT" "$LAB_LOGS"; then
    bad "private key material found in outputs or logs"
else
    ok "no private key material in outputs or logs"
fi

echo "RESULT: $pass passed, $fail failed"
[ "$fail" = 0 ]
