#!/bin/sh
# Test the actual portable fixture wait helpers, not a separate mock.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
. "$ROOT/kernel/rocknix/tests/host_wait.sh"
scratch=$(mktemp -d "${TMPDIR:-/tmp}/bird-shell-wait.XXXXXX")
trap 'rm -rf "$scratch"' EXIT
: >"$scratch/ready"
host_wait_path "$scratch/ready" 1 "present file"
if host_wait_path "$scratch/missing" .1 "planted missing file" >"$scratch/file.log" 2>&1; then
    echo 'missing readiness did not fail' >&2
    exit 1
fi
grep -q 'timed out waiting for planted missing file' "$scratch/file.log"
sh -c 'exit 42' &
child=$!
status=0
host_wait_pid "$child" 2 "ordinary child" || status=$?
test "$status" -eq 42

# A real owned child never makes the requested transition.
sleep 60 &
child=$!
status=0
host_wait_pid "$child" 1 "planted child exit" >"$scratch/process.log" 2>&1 || status=$?
test "$status" -eq 124
grep -q 'timed out waiting for planted child exit' "$scratch/process.log"
# Its PID must go away, without waiting indefinitely on the very failure
# being tested.
for _ in $(seq 100); do
    if ! kill -0 "$child" 2>/dev/null; then break; fi
    sleep .02
done
if kill -0 "$child" 2>/dev/null; then
    echo 'deadline left its owned child alive' >&2
    kill -KILL "$child" 2>/dev/null || :
    exit 1
fi
echo 'shell fixture wait tests: PASS'
