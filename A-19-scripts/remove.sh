#!/bin/sh
# Takes the trial build off A again, with offline.erase (names leave the card before blocks are freed).
set -eu
cd $HOME/birdOS
export BIRD_USB_SLOT=1; unset BIRD_USB_HOME
O=$PWD/kernel/work/device-lab/results/A-19; R=v0.1.0-alpha.1-i4c5c0d5
usb() { ./bird-usb.sh ssh "$@"; }
usb "! grep -q $R /flash/extlinux/extlinux.conf /proc/cmdline"
usb "rm -rf /run/trial-update; cp -r /flash/bird-releases/$R/update /run/trial-update"
usb "mount -o remount,rw /flash && PYTHONDONTWRITEBYTECODE=1 python3 -B - $R; rc=\$?; sync; mount -o remount,ro /flash; exit \$rc" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "/run/trial-update")
from offline import erase
for top in (Path("/flash/bird-releases")/sys.argv[1], Path("/storage/bird-data/Bird/runtime")/sys.argv[1]):
    if top.is_dir():
        under = sorted(top.rglob("*"), key=lambda p: len(p.parts), reverse=True)
        erase([p for p in under if not p.is_dir()] + [p for p in under if p.is_dir()] + [top])
        print("removed", top)
PY
usb 'rm -rf /run/trial-update; python3 -B - /dev/mmcblk0p2; ls /flash/bird-releases; cd /storage/bird-data && find Saves -type f -exec sha256sum {} + | LC_ALL=C sort -k2 >/run/saves-now; df -k /flash /storage/bird-data' <~/.codex/worktrees/f19/birdOS/kernel/rocknix/provision/card_map.py >$O/card-after-remove.txt
usb 'cat /run/saves-now' | diff $O/saves-before.txt - && echo "saves unchanged"
cat $O/card-after-remove.txt
