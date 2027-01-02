#!/bin/sh
# A finished build used like a person uses it, on the emulated handheld.
#
#     tools/cloud/walk-guest-docker.sh BUILD STORAGE COMMIT OUT
#
# BUILD is the signed folder of release.sh, STORAGE the file console-multilib/STORAGE of
# its volume, COMMIT what the build was made from, OUT a new folder for what was seen.
# ONLY=menu,tools,games runs some. check-walk.py says what they are. Everything else is
# read-only for the container, which has no network. It runs three emulators at once.
set -eu
[ $# = 4 ] && [ -f "$1/build.json" ] && [ -f "$2" ] || { sed -n '2,10s/^# \{0,1\}//p' "$0" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
full() { (cd "$(dirname "$1")" && printf '%s/%s' "$(pwd -P)" "$(basename "$1")"); }
mkdir "$4"
out=$(full "$4")
python3 -B "$repo/tools/walk/walk.py" tree "$out/tree.json" "$3"
exec docker run --rm --network none --name "bird-walk-$$" -v "$(full "$2"):/seed:ro" -v "$repo:/repo:ro" \
    -v "$(full "$1"):/build:ro" -v "$out:/out" -v /work -w /repo bird-update-writes sh -c '
    python3 -B tools/cloud/check-walk.py --keep /work/run --tree /out/tree.json ${0:+--only "$0"} \
        /inputs/qemu-h700 /inputs/Image /guest/usr/bin/busybox /build /seed
    code=$?
    cp /work/run/*.jsonl /work/run/*fault* /out/ 2>/dev/null
    for c in /work/run/*/*.console; do gzip -c "$c" >"/out/$(basename "$c").gz"; done
    exit $code' "${ONLY:-}"
