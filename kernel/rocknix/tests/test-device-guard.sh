#!/bin/sh
# Parts built for another handheld never get into an RG34XX-SP release (devices/README.md).
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
status=0
said=$(BIRD_DEVICE=rg35xxsp bash "$root/tools/system/release.sh" "$tmp/out" 45 44 "$tmp" 2>&1) || status=$?
[ "$status" = 2 ] && [ ! -e "$tmp/out" ] || false
case $said in *'unset BIRD_DEVICE'*) ;; *) echo "$said"; exit 1 ;; esac
# build.sh's own step, run against a folder instead of the volume.
step=$(sed -n "s/^ *bash -ec '\(.*\)' mark \"\$BIRD_DEVICE\".*/\1/p" "$root/tools/system/build.sh")
[ -n "$step" ]
step=$(printf '%s' "$step" | sed "s#/work#$tmp/work#g")
mkdir -p "$tmp/work/built"
bash -ec "$step" mark rg35xxsp
[ "$(cat "$tmp/work/built/device")" = rg35xxsp ]
rm "$tmp/work/built/device"
echo abc >"$tmp/work/built/base"
status=0
bash -ec "$step" mark rg35xxsp || status=$?
[ "$status" = 3 ] && [ ! -e "$tmp/work/built/device" ] || false
