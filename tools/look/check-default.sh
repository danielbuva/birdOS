#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Do the default menu programs, built without any look, come out byte for byte
# as they did at REF? Run it after touching a shared file for a look.
# usage: tools/look/check-default.sh [REF]   REF is HEAD without one: it checks
# what is not committed. Needs clang and lld; CC can be set.
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
ref=${1:-HEAD}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-look.XXXXXX")
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
mkdir "$tmp/then"
git -C "$root" archive "$ref" launcher apps | tar x -C "$tmp/then"
# Both from the same place, so that no path differs.
build() {
	for part in final early; do
		set -- -DPERSIST_UI_STATE '-DROM_ROOT="/storage/roms"' '-DLIVE_STORAGE_ROOT="/storage"' \
			'-DFAVORITES_PATH="/storage/bird-data/Bird/state/favorites.txt"' \
			'-DFAVORITES_TEMP="/storage/bird-data/Bird/state/favorites.tmp"' \
			'-DRECENT_PATH="/storage/bird-data/Bird/state/recent.txt"' \
			'-DRECENT_TEMP="/storage/bird-data/Bird/state/recent.tmp"'
		[ "$part" = final ] || set -- "$@" '-DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"' \
			'-DSTORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready"' \
			'-DSTORAGE_READY_SIGNAL="/run/bird/bird-storage-ready"' -DDEVICE_WAIT_MS=20000UL
		(cd "$tmp/at" && "${CC:-clang}" --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -ffreestanding \
			-ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables \
			-fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -static \
			-fuse-ld=lld -s -Wl,--gc-sections -Wl,--build-id=none "$@" -o "$tmp/$out-$part" launcher/bird-launcher.c)
	done
}
out=then
mv "$tmp/then" "$tmp/at"
build
rm -rf "$tmp/at"
mkdir "$tmp/at"
cp -R "$root/launcher" "$root/apps" "$tmp/at/"
out=now
build
status=0
for part in final early; do
	if cmp -s "$tmp/then-$part" "$tmp/now-$part"; then echo "$part: same as at $ref"
	else echo "$part: DIFFERS from $ref"; status=1; fi
done
exit $status
