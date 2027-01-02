#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# On the unit, detached, shadow.sh on: how long games take to start with one file of the system against another.
#   file-arms.sh OUT ROUNDS TARGET CONTROL NEW JOB...     JOB as for starts.py, LABEL=SYSTEM/FILE[=PROGRAM,...]
# CONTROL is built like NEW from the source without the change, not the installed file: both are then read from memory.
# The order is control new new control, one start of each kind for every game in each. Writes OUT.control and OUT.new.
set -eu
cd "$(dirname "$0")"
out=$1 rounds=$2 target=$(readlink -f "$3") control=$(readlink -f "$4") new=$(readlink -f "$5")
shift 5
[[ -f $control && -f $new && -f $target && $# -gt 0 ]]
if grep -q " $target " /proc/self/mountinfo; then echo "something lies over $target already" >&2; exit 1; fi
off() { ! grep -q " $target " /proc/self/mountinfo || umount "$target"; }
trap off EXIT
for ((i = 0; i < rounds; i++)); do
    for arm in control new new control; do
        [[ ! -e stop ]] || exit 1
        mount --bind "${!arm}" "$target"
        cmp "${!arm}" "$target"
        python3 -B starts.py "$out.$arm" 1 "$@"
        umount "$target"
    done
done
echo DONE >"$out.done"
