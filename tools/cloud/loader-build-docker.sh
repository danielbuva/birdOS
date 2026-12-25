#!/bin/sh
# Complete starts of a finished build through exact loader files, before one of them goes onto a handheld.
#
#     tools/cloud/loader-build-docker.sh BUILD STORAGE LOADER...
#
# BUILD is the signed folder of release.sh: boot, runtime, build.json. STORAGE is the
# Docker volume that the build was made in (BIRD_SOURCE_VOLUME), or its file
# console-multilib/STORAGE. LOADER is what lies on a card from sector 16 on. One line PASS or FAIL
# for each start, then one for all, and the exit status. check-loader-build.py says what a start
# has to show. STARTS=N changes the number of starts through each loader (2). START=FILE puts
# that START beside the build's KERNEL, for a loader in two parts and a build without one.
#
# Everything is read-only for the containers but a volume of their own, which goes
# away at the end. No device is touched. The image is the one of
# update-writes-docker.sh. It is built if it is not there (about 15 minutes, network,
# BUILD_ARGS adds options to docker build). The check itself has no network.
set -eu
[ $# -ge 3 ] || { sed -n '2,16s/^# \{0,1\}//p' "$0" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
full() { (cd "$(dirname "$1")" && printf '%s/%s' "$(pwd -P)" "$(basename "$1")"); }
build=$(full "$1") from=$2
[ -f "$build/build.json" ] || { echo "no signed build: $1" >&2; exit 2; }
shift 2
# The loaders become mounts, in the order given.
count=$# inside=
for n in $(seq "$count"); do
    [ -f "$1" ] || { echo "no loader file: $1" >&2; exit 2; }
    set -- "$@" -v "$(full "$1"):/loader-$n:ro"
    inside="$inside /loader-$n"
    shift
done
[ -z "${START:-}" ] || {
    [ -f "$START" ] || { echo "no file: $START" >&2; exit 2; }
    set -- "$@" -v "$(full "$START"):/START:ro"
}
if [ -f "$from" ]; then
    set -- "$@" -v "$(full "$from"):/seed:ro"
    storage=/seed
elif docker volume inspect "$from" >/dev/null 2>&1; then
    set -- "$@" -v "$from:/source:ro"
    storage=/source/console-multilib/STORAGE
else
    echo "no file and no Docker volume: $from" >&2
    exit 2
fi
image=bird-update-writes
docker image inspect $image >/dev/null 2>&1 ||
    docker build ${BUILD_ARGS:-} -t $image -f "$repo/tools/cloud/update-writes.Dockerfile" "$repo"
exec docker run --rm --network none --name "bird-loader-build-$$" "$@" -v "$repo:/repo:ro" -v "$build:/build:ro" \
    -v /work -w /repo $image python3 -B tools/cloud/check-loader-build.py --keep /work/run --starts "${STARTS:-2}" ${START:+--start /START} \
    /inputs/qemu-h700 /inputs/Image /guest/usr/bin/busybox /build "$storage" $inside
