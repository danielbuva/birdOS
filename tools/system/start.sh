#!/bin/bash
# START, the part of the loader that belongs to a build and lies beside its KERNEL
# (docs/LOADER_LOCK.md#bird-boot-in-two-parts). Offline, seconds. Nothing of the
# locked part is kept, so the U-Boot it asks for is a stand-in with the one word build.sh looks for.
set -euo pipefail
export CROSS_COMPILE=/work/root/host/bin/aarch64-birdos-linux-gnu-
out=/work/boot/start
rm -rf "$out"
mkdir -p "$out/build"
echo bird.unfinished=1 >"$out/no-uboot"
# START and the packer in kernel.sh must agree on how the cores share the work.
halves=1
on() { grep -qx "$1=1" /recipe/kernel.sh; }
zstd_halves=0        # follows kernel.sh. Its Linux has the decoder
! on zstd_halves || zstd_halves=1
if [ "$halves$zstd_halves" = 11 ]; then export HALVES_ONLY=1 ZSTD_HALVES=/work/boot/kernel
elif [ "$halves" = 1 ]; then export HALVES_ONLY=1 BROTLI_TGZ=/inputs/boot/brotli.tgz; fi
# The card at 1.8 V has one switch, in kernel.sh. A START that makes the switch needs a Linux that goes on with such a card.
if on card_1v8 && on card_kept; then export CARD18=1; fi
# What a start runs next is unpacked by its second core while Linux starts.
if on middle_part; then export MIDDLE=1; fi
# A build with two kernels: START reads the split one beside KERNEL, and KERNEL itself where that one failed.
if on both_kernels; then export BESIDE=1; fi
unset FOUR_CORES
if on four_cores; then export FOUR_CORES=1; fi
BIRD_DEVICE=${BIRD_DEVICE:-} TWO_PARTS=1 sh /kernel/bird-boot/build.sh /inputs/boot/uboot.tgz "$out/no-uboot" 1024 "$out/build"
cp "$out/build/START" "$out/START"
rm -rf "$out/build" "$out/no-uboot"
sha256sum "$out/START"
