#!/bin/bash
# compose.sh locks its volume: stages that only read the base share it, any other has it alone,
# and one stage at a time writes what all of them write at the top.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
command -v flock >/dev/null || { echo 'SKIP: flock is not here'; exit 77; }
work=$(mktemp -d); trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$work"' EXIT
mkdir "$work/volume"
{ echo 'set -euo pipefail'; sed -n '/^# volume lock$/,/^# end of volume lock$/p' "$root/tools/system/compose.sh"
  # A stage: says that it prepares, waits to be told, lets the next one prepare, works, ends.
  echo ': >"../$2.preparing"; while [[ ! -e ../$2.prepared ]]; do sleep 0.05; done; exec 8>&-'
  echo ': >"../$2.working"; while [[ ! -e ../$2.done ]]; do sleep 0.05; done'; } >"$work/stage"
grep -q '^flock 8$' "$work/stage"
stage() { (cd "$work/volume" && exec bash ../stage "$1" "$2" >"../$2.said" 2>&1) & }
fail() { echo "FAIL: $*"; exit 1; }
until_there() { local n=0; while [[ ! -e $work/$1 ]]; do sleep 0.05; n=$((n + 1)); [[ $n -lt 200 ]] || fail "no $1"; done; }

stage cores a; until_there a.preparing
stage kernel b; sleep 0.5
[[ ! -e $work/b.preparing ]] || fail 'two stages prepared at once'
touch "$work/a.prepared"; until_there a.working; until_there b.preparing
touch "$work/b.prepared"; until_there b.working
stage providers c; if wait $!; then fail 'providers beside readers'; fi
grep -q 'already in use' "$work/c.said" || fail 'why it ended'
touch "$work/a.done" "$work/b.done"; wait
stage providers d; until_there d.preparing
stage apps e; if wait $!; then fail 'a reader beside providers'; fi
touch "$work/d.prepared" "$work/d.done"; wait
echo 'volume lock: PASS'
