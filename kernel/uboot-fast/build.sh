#!/bin/sh
# Build the birdOS fast-handoff U-Boot candidate.
#
# Output: $OUT/bird-uboot-fast.bin, the raw image written at byte 8192 of the
# card. Its first 40960 bytes are the accepted SPL copied byte-for-byte from
# BASE_IMAGE, so DRAM init and the BROM-facing code do not change. Only the
# U-Boot FIT (U-Boot proper, the accepted BL31 and the control DTB) is new.
#
# Linux hosts need an aarch64 cross compiler (CROSS_COMPILE, default
# aarch64-linux-gnu-), git, make, bison, flex, swig, python3 and libssl-dev.
# On macOS, run it inside Docker:
#   docker run --rm -v "$PWD:/w" -w /w ubuntu:24.04 sh -c \
#     'apt-get update -q && apt-get install -yq git make gcc gcc-aarch64-linux-gnu \
#      bison flex swig python3-dev python3-setuptools libssl-dev libgnutls28-dev \
#      uuid-dev device-tree-compiler bc && kernel/uboot-fast/build.sh'
#
# Environment:
#   BASE_IMAGE  accepted combined SPL+FIT image (default: the fixed-xor pair)
#   OUT         output directory (default kernel/work/bird-uboot-fast-<variant>)
#   VARIANT     fast (silent console) or verbose (serial console kept)
#   UBOOT_SRC   existing pristine v2026.01 checkout to copy instead of cloning
#   DRAM_GEOMETRY  optional "cols,rows,ranks,full" from read-dram-geometry.py.
#               Rebuilds SPL with the fixed DRAM geometry (optional/0101 patch)
#               instead of reusing the accepted SPL bytes. Higher risk: a wrong
#               geometry means the card must be restored from the Mac.

set -eu

HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/../.." && pwd)
VARIANT=${VARIANT:-fast}
BASE_IMAGE=${BASE_IMAGE:-$ROOT/kernel/work/bird-fixed-xor-pair/fixed-xor-pair.bin}
OUT=${OUT:-$ROOT/kernel/work/bird-uboot-fast-$VARIANT}
CROSS_COMPILE=${CROSS_COMPILE:-aarch64-linux-gnu-}
UBOOT_TAG=v2026.01
# include/configs/sunxi-common.h at v2026.01, as pinned by the accepted builds.
SUNXI_COMMON_SHA256=301d6c8db012d13918fee5cbf4251fdffd67c55b25d483a423b502c4a2240701
ROCKNIX_PATCH_SHA256=596674be315fbb74f670cf04639f10ea2b5629fd9eb72d944084a04cd0e5fab5
SPL_BYTES=40960
# Compressed-kernel input bound. The kernel loads at 0x40080000 and is
# decompressed to 0x44000000, so any frame up to 63.5 MiB fits without touching
# the output. LZ4 stops at the frame's end mark, so the bound never has to
# match the file: kernels no longer need a paired U-Boot.
KERNEL_COMP_SIZE=0x3f80000

fail() { printf 'build.sh: %s\n' "$*" >&2; exit 1; }
sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | awk '{print $1}'; }

case $VARIANT in fast|verbose) ;; *) fail "VARIANT must be fast or verbose" ;; esac
KCFLAGS_DRAM=
if [ -n "${DRAM_GEOMETRY:-}" ]; then
	echo "$DRAM_GEOMETRY" | grep -Eq '^(8|9|10|11),(1[3-8]),(1|2),(0|1)$' || \
		fail "DRAM_GEOMETRY must look like 10,16,1,1"
	IFS=, read -r D_COLS D_ROWS D_RANKS D_FULL <<GEOMETRY
$DRAM_GEOMETRY
GEOMETRY
	KCFLAGS_DRAM="-DBIRD_DRAM_FIXED -DBIRD_DRAM_COLS=$D_COLS -DBIRD_DRAM_ROWS=$D_ROWS -DBIRD_DRAM_RANKS=$D_RANKS -DBIRD_DRAM_FULL_WIDTH=$D_FULL"
	case $OUT in *-dram) ;; *) OUT=$OUT-dram ;; esac
	[ ! -e "$OUT" ] || fail "output exists: $OUT"
fi
[ -f "$BASE_IMAGE" ] || fail "missing BASE_IMAGE: $BASE_IMAGE"
[ ! -e "$OUT" ] || fail "output exists: $OUT"
[ "$(sha256 "$HERE/patches/0001-rocknix-dram_sun50i_h616.patch")" = "$ROCKNIX_PATCH_SHA256" ] || \
	fail "ROCKNIX DRAM patch changed"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/bird-uboot-fast.XXXXXX")
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
SRC=$WORK/u-boot
if [ -n "${UBOOT_SRC:-}" ]; then
	cp -R "$UBOOT_SRC" "$SRC"
	rm -rf "$SRC/.git"
else
	git clone -q --depth 1 -b "$UBOOT_TAG" https://github.com/u-boot/u-boot.git "$SRC"
fi
cd "$SRC"
[ "$(sha256 include/configs/sunxi-common.h)" = "$SUNXI_COMMON_SHA256" ] || \
	fail "U-Boot source is not pristine $UBOOT_TAG"
for patch in "$HERE"/patches/*.patch; do
	patch -p1 --fuzz=0 -s < "$patch" || fail "patch failed: $patch"
done
if [ -n "$KCFLAGS_DRAM" ]; then
	patch -p1 --fuzz=0 -s < "$HERE/optional/0101-bird-fixed-dram-geometry.patch" || fail "DRAM patch failed"
fi
sed -i.orig 's/^#define KERNEL_COMP_SIZE  __stringify(0xb000000)$/#define KERNEL_COMP_SIZE  __stringify('"$KERNEL_COMP_SIZE"')/' \
	include/configs/sunxi-common.h
grep -q "__stringify($KERNEL_COMP_SIZE)" include/configs/sunxi-common.h || fail "size bound edit failed"
{
	printf 'fdt_high=ffffffffffffffff\ninitrd_high=ffffffffffffffff\n'
	[ "$VARIANT" = fast ] && printf 'silent=1\n'
} > board/sunxi/bird-rg34xx-sp-handoff.env

export ARCH=arm CROSS_COMPILE SOURCE_DATE_EPOCH=1782880730 LC_ALL=C TZ=UTC
cp "$HERE/base.config" .config
cat "$HERE/bird.config" >> .config
make -s olddefconfig
for line in CONFIG_USE_ARCH_MEMMOVE=y CONFIG_SILENT_CONSOLE=y CONFIG_SILENT_U_BOOT_ONLY=y \
	CONFIG_LZ4=y CONFIG_CMD_BOOTI=y CONFIG_OF_BOARD_SETUP=y \
	'CONFIG_ENV_SOURCE_FILE="bird-rg34xx-sp-handoff"' \
	'CONFIG_BOOTCOMMAND="sysboot mmc 0:1 fat ${scriptaddr} /extlinux/extlinux.conf"'; do
	grep -Fqx "$line" .config || fail "resolved config lacks $line"
done

# BL31 comes from the accepted image, so TF-A stays byte-identical.
make -s -j"$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)" tools >/dev/null
dd if="$BASE_IMAGE" of="$WORK/base.itb" bs=$SPL_BYTES skip=1 status=none
ATF_INDEX=$(tools/dumpimage -l "$WORK/base.itb" | awk '/^ Image [0-9]+ \(atf\)/ {gsub(/[^0-9]/, "", $2); print $2}')
[ -n "$ATF_INDEX" ] || fail "no atf image in BASE_IMAGE"
tools/dumpimage -T flat_dt -p "$ATF_INDEX" -o "$WORK/bl31.bin" "$WORK/base.itb" >/dev/null

make -s -j"$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)" BL31="$WORK/bl31.bin" \
	KCFLAGS="$KCFLAGS_DRAM" >/dev/null

mkdir -p "$WORK/out"
if [ -n "$KCFLAGS_DRAM" ]; then
	# New SPL: it must still fit the slot the accepted layout gives it.
	[ "$(wc -c < spl/sunxi-spl.bin | tr -d ' ')" -le $SPL_BYTES ] || fail "SPL exceeds $SPL_BYTES bytes"
	cp spl/sunxi-spl.bin "$WORK/out/bird-uboot-fast.bin"
	truncate -s $SPL_BYTES "$WORK/out/bird-uboot-fast.bin" 2>/dev/null || \
		dd if=/dev/zero bs=1 count=0 seek=$SPL_BYTES of="$WORK/out/bird-uboot-fast.bin" 2>/dev/null
else
	head -c $SPL_BYTES "$BASE_IMAGE" > "$WORK/out/bird-uboot-fast.bin"
fi
tail -c +$((SPL_BYTES + 1)) u-boot-sunxi-with-spl.bin >> "$WORK/out/bird-uboot-fast.bin"
dd if="$WORK/out/bird-uboot-fast.bin" of="$WORK/new.itb" bs=$SPL_BYTES skip=1 status=none
NEW_ATF=$(tools/dumpimage -l "$WORK/new.itb" | awk '/^ Image [0-9]+ \(atf\)/ {gsub(/[^0-9]/, "", $2); print $2}')
tools/dumpimage -T flat_dt -p "$NEW_ATF" -o "$WORK/bl31.new" "$WORK/new.itb" >/dev/null
cmp -s "$WORK/bl31.bin" "$WORK/bl31.new" || fail "BL31 changed"
[ "$(head -c $SPL_BYTES "$WORK/out/bird-uboot-fast.bin" | od -An -c -j4 -N8 | tr -d ' ')" = eGON.BT0 ] || \
	fail "missing eGON SPL header"
SIZE=$(wc -c < "$WORK/out/bird-uboot-fast.bin" | tr -d ' ')
# The card's first partition starts at 16 MiB; stay far below it.
[ "$SIZE" -lt 1048576 ] || fail "image unexpectedly large: $SIZE"

cp .config "$WORK/out/u-boot.config"
cp u-boot "$WORK/out/u-boot.elf"
{
	printf 'variant\t%s\n' "$VARIANT"
	printf 'uboot\t%s\n' "$UBOOT_TAG"
	printf 'compiler\t%s\n' "$(${CROSS_COMPILE}gcc --version | head -1)"
	printf 'base-image-sha256\t%s\n' "$(sha256 "$BASE_IMAGE")"
	printf 'spl-sha256\t%s\n' "$(head -c $SPL_BYTES "$WORK/out/bird-uboot-fast.bin" > "$WORK/spl.bin"; sha256 "$WORK/spl.bin")"
	printf 'spl-source\t%s\n' "$([ -n "$KCFLAGS_DRAM" ] && echo "rebuilt fixed DRAM $DRAM_GEOMETRY" || echo accepted-bytes)"
	printf 'bl31-sha256\t%s\n' "$(sha256 "$WORK/bl31.bin")"
	printf 'kernel-comp-size\t%s\n' "$KERNEL_COMP_SIZE"
	printf 'image-bytes\t%s\n' "$SIZE"
	printf 'image-sha256\t%s\n' "$(sha256 "$WORK/out/bird-uboot-fast.bin")"
	printf 'card-offset\t8192\n'
} > "$WORK/out/manifest.tsv"
mkdir -p "$(dirname "$OUT")"
mv "$WORK/out" "$OUT"
printf 'Built %s\n' "$OUT/bird-uboot-fast.bin"
cat "$OUT/manifest.tsv"
