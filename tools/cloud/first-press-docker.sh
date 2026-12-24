#!/bin/sh
# Complete starts of a finished build with a press right after the menu (check B42).
#
#     tools/cloud/first-press-docker.sh BUILD STORAGE
#
# BUILD is the signed folder of release.sh: boot, runtime, build.json. STORAGE is the
# Docker volume that the build was made in (BIRD_SOURCE_VOLUME), or its file
# console-multilib/STORAGE. One line PASS or FAIL for each case, then one for all, and
# the exit status. check-first-press.py says what the cases are. ONLY=NAME,... runs some.
#
# Everything is read-only for the containers but a volume of their own, which goes
# away at the end. No device is touched. The image is the one of
# update-writes-docker.sh. It is built if it is not there (about 15 minutes, network,
# BUILD_ARGS adds options to docker build). The check itself has no network.
set -eu
[ $# = 2 ] || { sed -n '2,14s/^# \{0,1\}//p' "$0" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
full() { (cd "$(dirname "$1")" && printf '%s/%s' "$(pwd -P)" "$(basename "$1")"); }
build=$(full "$1")
[ -f "$build/build.json" ] || { echo "no signed build: $1" >&2; exit 2; }
if [ -f "$2" ]; then
    set -- -v "$(full "$2"):/seed:ro"
    storage=/seed
elif docker volume inspect "$2" >/dev/null 2>&1; then
    set -- -v "$2:/source:ro"
    storage=/source/console-multilib/STORAGE
else
    echo "no file and no Docker volume: $2" >&2
    exit 2
fi
image=bird-update-writes
docker image inspect $image >/dev/null 2>&1 ||
    docker build ${BUILD_ARGS:-} -t $image -f "$repo/tools/cloud/update-writes.Dockerfile" "$repo"
exec docker run --rm --network none --name "bird-first-press-$$" "$@" -v "$repo:/repo:ro" -v "$build:/build:ro" \
    -v /work -w /repo $image python3 -B tools/cloud/check-first-press.py --keep /work/run ${ONLY:+--only "$ONLY"} \
    /inputs/qemu-h700 /inputs/Image /guest/usr/bin/busybox /build "$storage"
