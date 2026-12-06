#!/usr/bin/env bash
# Prove the ordinary unit tests (tests/*.py) need no Btrfs, Timeshift, SSH or sudo.
#
# No root, no lab and no network needed: this is safe to run anywhere,
# including ChatGPT/Codex-style containers. It puts stub commands first on PATH
# that record any call and fail, runs the unit suite, and fails if a unit test
# reached one of those system tools or if the suite failed.
#
# Optional tools (mbuffer, GNU Mailutils) are not stubbed: their tests are
# designed to run when installed and skip when absent.
#
# Usage: tests/integration/check_unit_tests_portable.sh [extra pytest args]
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
project=$(cd "$here/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin"
: > "$work/calls.log"
for tool in sudo btrfs mkfs.btrfs timeshift ssh scp sftp sshpass mosquitto_pub mosquitto_sub faketime; do
    cat > "$work/bin/$tool" <<EOF
#!/bin/sh
echo "$tool \$* [\${PYTEST_CURRENT_TEST:-unknown test}]" >> "$work/calls.log"
exit 97
EOF
    chmod 755 "$work/bin/$tool"
done

cd "$project" || exit 1
PATH="$work/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m pytest -q -p no:cacheprovider --ignore=tests/integration "$@" tests
rc=$?
if [ -s "$work/calls.log" ]; then
    echo "NOT PORTABLE: unit tests called real system tools:"
    sed 's/^/  /' "$work/calls.log"
    exit 1
fi
[ "$rc" = 0 ] || { echo "unit suite failed (exit $rc)"; exit "$rc"; }
echo "PORTABLE: unit suite passed without calling sudo, btrfs, timeshift, ssh, mosquitto or faketime"
