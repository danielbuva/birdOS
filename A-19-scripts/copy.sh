#!/bin/sh
# Before the trials, A only, on the owner's typed yes: card check, saves off, the trial build beside 18 and 17.
# Nothing is overwritten and the selector stays on 18.
set -eu
cd $HOME/birdOS
export BIRD_USB_SLOT=1; unset BIRD_USB_HOME
O=$PWD/kernel/work/device-lab/results/A-19; F=$PWD/kernel/work/release-main/b19-final/files
R=v0.1.0-alpha.1-i4c5c0d5
usb() { ./bird-usb.sh ssh "$@"; }
look() { usb 'python3 -B - /dev/mmcblk0p2; ls -a /storage/bird-data/Bird /storage/bird-data/Bird/incoming; ls /flash/bird-releases; grep -o "bird_release=[^ ]*" /flash/extlinux/extlinux.conf; df -k /flash /storage/bird-data' <~/.codex/worktrees/f19/birdOS/kernel/rocknix/provision/card_map.py; }
look >$O/card-before.txt; cat $O/card-before.txt
usb 'cd /storage/bird-data && find Saves -type f -exec sha256sum {} + | LC_ALL=C sort -k2' >$O/saves-before.txt
usb 'cd /storage/bird-data && tar -cf - Saves' >$O/saves-before.tar
mkdir $O/saves-copy && tar -xf $O/saves-before.tar -C $O/saves-copy
(cd $O/saves-copy && find Saves -type f -exec shasum -a 256 {} + | LC_ALL=C sort -k2) | diff - $O/saves-before.txt
echo "saves copied: $(wc -l <$O/saves-before.txt) files"
[ "${1:-}" = --check-only ] && exit 0
usb "! [ -e /flash/bird-releases/$R ] && ! [ -e /storage/bird-data/Bird/runtime/$R ]"
usb "mkdir -p /storage/bird-data/Bird/runtime/$R && cat >/storage/bird-data/Bird/runtime/$R/ROCKNIX-SYSTEM && sync" <$F/runtime/ROCKNIX-SYSTEM
COPYFILE_DISABLE=1 tar --no-xattrs --format ustar -cf - -C $F/boot . | usb "mount -o remount,rw /flash && mkdir /flash/bird-releases/$R && tar -xf - -o -C /flash/bird-releases/$R; rc=\$?; sync; mount -o remount,ro /flash; exit \$rc"
usb 'echo 3 >/proc/sys/vm/drop_caches'
(cd $F/boot && find . -type f | LC_ALL=C sort | xargs shasum -a 256) >$O/boot.sha
usb "cd /flash/bird-releases/$R && sha256sum -c -" <$O/boot.sha
[ "$(usb "sha256sum /storage/bird-data/Bird/runtime/$R/ROCKNIX-SYSTEM" | cut -d' ' -f1)" = "$(shasum -a 256 $F/runtime/ROCKNIX-SYSTEM | cut -d' ' -f1)" ]
look >$O/card-after-copy.txt; cat $O/card-after-copy.txt
