#!/usr/bin/env bash
# Stop and remove everything setup_timeshift_lab.sh started or created.
# Usage: teardown_timeshift_lab.sh [--purge]
#   default  stop the lab sshd processes, unmount, detach loop devices, remove
#            the zram disks and the lab udev rule, then verify each is gone.
#            Keeps $TS_LAB_DIR (cached guest system, logs and scenario output)
#            for inspection or reuse.
#   --purge  also delete $TS_LAB_DIR, including the cached guest system. Only a
#            folder carrying the lab's own marker is ever deleted.
#
# Only resources recorded in $TS_LAB_DIR/lab-state.env are touched. If anything
# is still present afterwards, the record is kept, the leftovers are listed and
# the exit code is 1, so the teardown can be repeated after fixing the cause.
set -uo pipefail
# shellcheck source=tests/integration/lab_common.sh
. "$(dirname "$0")/lab_common.sh"

lab_require_opt_in
lab_require_root
purge=0
[ "${1:-}" = --purge ] && purge=1

if reason=$(lab_unsafe_reason "$LAB_DIR"); then
    lab_die "TS_LAB_DIR refused: $reason"
fi

if [ -f "$LAB_STATE" ]; then
    lab_release_resources || exit 1
else
    echo "no active lab recorded at $LAB_DIR"
fi

if [ "$purge" = 1 ]; then
    lab_purge_dir || exit 1
fi
