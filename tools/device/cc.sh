#!/bin/sh
# The compiler for an app of another handheld (devices/README.md):
#   BIRD_DEVICE=rg35xxsp CC=$PWD/tools/device/cc.sh bash apps/calculator/build.sh OUT
# BIRD_CC is the compiler underneath.
root=$(cd "$(dirname "$0")/../.." && pwd)
exec "${BIRD_CC:-aarch64-linux-gnu-gcc}" \
    -DBIRD_CONTRACT_HEADER="\"$root/devices/${BIRD_DEVICE:?}/bird-device-contract.h\"" "$@"
