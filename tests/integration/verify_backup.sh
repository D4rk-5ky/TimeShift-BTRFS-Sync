#!/usr/bin/env bash
# Compare every backed-up date with its Timeshift original.
# Usage: verify_backup.sh SOURCE_SNAPSHOTS_DIR BACKUP_SNAPSHOTS_DIR
#
# Checks per payload: identical content, permissions, owners, devices, ACLs and
# xattrs (rsync checksum dry-run), read-only flag and a Received UUID. info.json
# must be byte-identical. The only ignored difference is the mtime of the
# payload root directory itself, which btrfs receive does not carry for "@".
set -uo pipefail
src=$1 backup=$2 bad=0 count=0
for dir in "$backup"/*/; do
    date=$(basename "$dir")
    [ -d "$src/$date" ] || { echo "  $date: Timeshift original gone (not compared)"; continue; }
    for payload in @ @home; do
        count=$((count + 1))
        diff=$(rsync -aHAXn --checksum --delete --itemize-changes \
            "$src/$date/$payload/" "$backup/$date/$payload/" 2>&1 | grep -v '^\.d\.\.t\.\.\.\.\.\. \./$')
        [ -z "$diff" ] || { echo "  DIFF $date/$payload: $(echo "$diff" | head -3)"; bad=1; }
        show=$(btrfs subvolume show "$backup/$date/$payload" 2>&1)
        echo "$show" | grep -q 'Flags:.*readonly' || { echo "  NOT READ-ONLY $date/$payload"; bad=1; }
        echo "$show" | grep -Eq 'Received UUID:[[:space:]]+[0-9a-f]{8}-' || { echo "  NO RECEIVED UUID $date/$payload"; bad=1; }
    done
    cmp -s "$src/$date/info.json" "$backup/$date/info.json" || { echo "  INFO.JSON DIFF $date"; bad=1; }
done
if [ "$bad" = 0 ] && [ "$count" -gt 0 ]; then
    echo "  verified $count payloads: identical, read-only, Received UUID set; info.json identical"
else
    echo "  VERIFY FAILED ($count payloads compared)"
    exit 1
fi
