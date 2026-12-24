#!/bin/bash
# Start a kernel from build.sh on the emulated board, drive its drivers with
# init.c, power off and list what the checkers said.
#
#     tools/cloud/debug-kernel/run.sh QEMU TREE LOG [KERNEL_ARGUMENT...]
#
# QEMU is 8.2.2 with tools/cloud/h700-qemu.patch and h700-keys.patch. TREE is
# build.sh's OUT. With `bird_plant=1` (and `bird_plant=1 lock` for lock order)
# a tree built with `plant` runs into its bugs. Fails on any report.
# Needs an AArch64 GCC, cpio, sfdisk, mkfs.vfat, mkfs.exfat, mkfs.ext4,
# mksquashfs and mcopy.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
[ $# -ge 3 ] || { sed -n 2,13p "$0" >&2; exit 2; }
qemu=$1 tree=$2 log=$(realpath -m "$3")
shift 3
work=$(mktemp -d)
guest=
trap '[ -z "$guest" ] || kill $guest 2>/dev/null || true; rm -rf "$work"' EXIT
${CC:-aarch64-linux-gnu-gcc} -static -O2 -o "$work/init" "$here/init.c"
(cd "$work" && echo init | cpio -o -H newc --quiet | gzip >initrd)
# A card with FAT, exFAT and ext4, and an image to mount from the first.
mkdir "$work/image"
for i in $(seq 1 200); do head -c $((i * 700)) "$work/init" >"$work/image/f$i"; done
mksquashfs "$work/image" "$work/sys.img" -comp zstd -noappend -quiet -no-progress
truncate -s 128M "$work/fat" "$work/exfat"
truncate -s 255M "$work/ext4"
mkfs.vfat -F 32 "$work/fat" >/dev/null
mkfs.exfat "$work/exfat" >/dev/null
mkfs.ext4 -q "$work/ext4"
mcopy -i "$work/fat" "$work/sys.img" ::sys.img
truncate -s 512M "$work/card"
printf 'label: dos\nstart=2048, size=262144, type=c\nstart=264192, size=262144, type=7\nstart=526336, type=83\n' |
    sfdisk -q "$work/card"
dd if="$work/fat" of="$work/card" bs=1M seek=1 conv=notrunc,sparse status=none
dd if="$work/exfat" of="$work/card" bs=1M seek=129 conv=notrunc,sparse status=none
dd if="$work/ext4" of="$work/card" bs=1M seek=257 conv=notrunc,sparse status=none
rm -f "$log"
H700_KEYS=1 "$qemu" -M h700 -m 2G -display none -monitor none -no-reboot -serial "file:$log" \
    -kernel "$tree/arch/arm64/boot/Image" -dtb "$tree/board.dtb" -initrd "$work/initrd" \
    -append "fbcon=map:1 vt.global_cursor_default=0 panic=1 pty.legacy_count=0 8250.nr_uarts=2 ignore_loglevel log_buf_len=4M $*" \
    -drive "if=sd,index=0,format=raw,file=$work/card" </dev/null &
guest=$!
for _ in $(seq 1 450); do
    kill -0 $guest 2>/dev/null || break
    ! grep -aqs 'reboot: Power down\|Kernel panic' "$log" || break
    sleep 2
done
sleep 2
kill $guest 2>/dev/null || true
wait $guest 2>/dev/null || true
guest=
grep -a '^STEP\|^BAD SAVE' "$log" || true
reports=$(grep -a -o 'BUG:.*\|WARNING:.*' "$log" | sed 's/0x[0-9a-f]*//g' | sort | uniq -c || true)
grep -aq '^STEP done' "$log" || { echo "the guest did not finish, see $log" >&2; exit 1; }
! grep -aq '^BAD SAVE\| bad=[1-9]\| wrong=[1-9]' "$log" || { echo "wrong data was read back" >&2; exit 1; }
# The exFAT volume as a computer would check it.
dd if="$work/card" of="$work/exfat" bs=1M skip=129 count=128 status=none
fsck.exfat -n "$work/exfat" >"$log.fsck" 2>&1 || { cat "$log.fsck"; exit 1; }
[ -z "$reports" ] || { printf '%s\n' "$reports"; exit 1; }
echo PASS
