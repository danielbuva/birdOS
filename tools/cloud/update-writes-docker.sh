#!/bin/sh
# Lose power after every card write of an update between two real signed builds.
#
#     tools/cloud/update-writes-docker.sh PUBLIC_KEYS NEW_BUNDLE [OLD_BUNDLE]
#
# A bundle is a signed folder: boot, runtime, build.json, build.sig. OLD_BUNDLE is
# the build that NEW_BUNDLE updates; without it a small one stands in. ONLY=NAME,...
# reports only those runs. LOADER=FILE starts the cards through that loader file, which
# a build from 26 on needs (its KERNEL is two halves). Everything happens in containers on emulated cards. No
# device and no file outside them is touched. The first use builds an image (about
# 15 minutes, network); later ones reuse it and run without a network.
#
# BUILD_ARGS adds options to docker build, for a host behind a proxy.
#
# Needs about 25 GB of Docker's disk while it runs and 7.5 GB of its memory. Remove
# the image afterwards: docker image rm bird-update-writes
set -eu
[ $# = 2 ] || [ $# = 3 ] || { sed -n '2,17s/^# \{0,1\}//p' "$0" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd -P)
full() { (cd "$(dirname "$1")" && printf '%s/%s' "$(pwd -P)" "$(basename "$1")"); }
keys=$(full "$1") new=$(full "$2") old=
[ -f "$keys" ] && [ -f "$new/build.json" ] || { echo "no key file or no signed bundle" >&2; exit 2; }
if grep -q PRIVATE "$keys"; then echo "that is a private key" >&2; exit 2; fi
if [ $# = 3 ]; then old=$(full "$3"); [ -f "$old/build.json" ] || { echo "no signed bundle: $3" >&2; exit 2; }; fi
image=bird-update-writes
docker build ${BUILD_ARGS:-} -t $image -f "$repo/tools/cloud/update-writes.Dockerfile" "$repo"
set -- -v "$repo:/repo:ro" -v "$keys:/keys:ro" -v "$new:/new:ro" -v /work -e BIRD_WRITES_DIR=/work
[ -z "$old" ] || set -- "$@" -v "$old:/old:ro"
along=${new%/*}/along    # Languages and looks beside the signed folder, as release.sh leaves them.
[ ! -d "$along" ] || set -- "$@" -v "$along:/along:ro"
if [ -n "${LOADER:-}" ]; then
    [ -f "$LOADER" ] || { echo "no loader file: $LOADER" >&2; exit 2; }
    set -- "$@" -v "$(full "$LOADER"):/loader:ro"
fi
exec docker run --rm --network none --name "$image-$$" "$@" -w /repo $image \
    python3 -B tools/cloud/check-update-writes.py --keep /work/run ${ONLY:+--only "$ONLY"} \
    --new /new --keys /keys ${old:+--old /old} --start /inputs/qemu-h700 /inputs/uboot ${LOADER:+--loader /loader} -- \
    /inputs/Image /guest /guest/usr/bin/busybox
