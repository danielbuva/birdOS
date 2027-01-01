#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run in the Linux H700 test environment. The supplied card is a regular
# file containing a test filesystem. No physical drive or writable root.
set -euo pipefail
if [[ $# -lt 6 ]]; then
    echo 'usage: run.sh IMAGE DTB SQUASHFS BUSYBOX MENU PROBE [GB-cold GB-again ...]' >&2
    exit 2
fi
here=$(cd "$(dirname "$0")" && pwd)
: "${QEMU_H700:=qemu-h700}" "${QEMU_INCLUDE:=/usr/include/qemu}"
for file in "$1" "$2" "$3" "$4" "$5" "$6"; do
    [[ -f $file && -s $file ]] || { echo "Need a regular file: $file" >&2; exit 2; }
done
[[ $3 != *,* ]] || exit 2
image=$1 card=$3
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
echo "c53a2af163e80e3f4bc6c60dbdfc84003db329d757e37cd8a16a77e1d82606ff  $QEMU_INCLUDE/qemu-plugin.h" |
    sha256sum -c --quiet -
cc -std=gnu11 -I"$QEMU_INCLUDE" -fPIC -shared -O2 -Wall -Wextra -Werror \
    -o "$dir/count.so" "$here/count.c"
mkdir -p "$dir/root"/{bin,dev,proc,sys}
install -m755 "$4" "$dir/root/bin/busybox"
install -m755 "$5" "$dir/root/bird-launcher"
install -m755 "$6" "$dir/root/probe"
install -m755 "$here/init" "$dir/root/init"
cp "$2" "$dir/board.dtb"
shift 6
if [[ $# == 0 ]]; then set -- {GB,SNES,PS,N64}-{cold,again}; fi
for x in "$@"; do
    [[ $x =~ ^(GB|SNES|PS|N64)-(cold|again)$ ]] || exit 2
done
printf '%s\n' "$@" >"$dir/root/tests"
(cd "$dir/root" && find . -print0 | cpio --null -o --quiet --format=newc --owner=0:0) >"$dir/test.cpio"
# Only the disposable device tree gets the repeatable guest seed.
dtb=$dir/board.dtb
chmod u+w "$dtb"
fdtput -t x -p "$dtb" /chosen rng-seed 1020304 5060708 90a0b0c d0e0f10 \
    11121314 15161718 191a1b1c 1d1e1f20 21222324 25262728 292a2b2c 2d2e2f30 31323334 35363738 393a3b3c 3d3e3f40
if ! fdtget "$dtb" /aliases mmc0 >/dev/null 2>&1; then
    n=0
    for at in 4020000 4022000 4021000; do
        fdtput -t s -p "$dtb" /aliases mmc$n /soc/mmc@$at
        n=$((n+1))
    done
fi
export H700_PANEL=/dev/null
timeout 900 "$QEMU_H700" -M h700 -m 2G -display none -monitor none -serial stdio \
    -plugin "$dir/count.so" -icount shift=0,sleep=off -no-reboot \
    -kernel "$image" -initrd "$dir/test.cpio" -dtb "$dtb" \
    -append 'console=ttyS0,115200 quiet picture_lab=1 loglevel=4 fbcon=map:1 vt.global_cursor_default=0 panic=-1 8250.nr_uarts=2' \
    -drive "if=sd,index=0,format=raw,file=$card,snapshot=on" </dev/null |
    tr -d '\r' | tee "$dir/result"
grep -qx DONE "$dir/result"
! grep -qe '^FAIL' -e 'Kernel panic' "$dir/result" || exit 1
[[ $(grep -c '^INSTRUCTIONS ' "$dir/result") = "$#" ]]
[[ $(grep -c '^picture ' "$dir/result") = "$#" ]]
