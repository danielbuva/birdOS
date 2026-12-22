#!/bin/bash
# Build a BL31 that offers deep sleep (docs/DEEP_SLEEP.md). Files only: no
# loader, no raw area, nothing a normal build reads.
#
#   CROSS_COMPILE=aarch64-linux-gnu- build.sh UBOOT.tgz ATF.tgz STUB.tgz GCC-ASM.patch OUT
#
# The first three are the pinned archives. The stub is stub.tgz beside this
# script, kept here because its source is one person's repository. It was packed by:
#   git archive --format=tar --prefix=h700-suspend-stub-$COMMIT/ $COMMIT | gzip -n
# with COMMIT=712653d11230b2450061ddb8e25f31e072da7a48. The fourth is ROCKNIX's
# 000-use-gcc-for-asm.patch, which tools/system/firmware.sh also applies.
# LPDDR4 only: no LPDDR3 unit is here to test, and BL31 offers no deep sleep on RAM
# it has no stub for.
# OUT gets bl31.bin, the stub (bin and elf) and bl31-off.bin, the same BL31
# without deep sleep.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ $# = 5 && ! -e $5 ]] || { echo "usage: build.sh UBOOT ATF STUB GCC-PATCH OUT (OUT must not exist)" >&2; exit 2; }
: "${CROSS_COMPILE:?set CROSS_COMPILE}"
# A caller's make flags or variables must not reach these three builds.
unset MAKEFLAGS MFLAGS ARCH CFLAGS LDFLAGS
export SOURCE_DATE_EPOCH=1782880651 LC_ALL=C
sha256sum -c - >/dev/null <<EOF
03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654  $1
30abf4da07418ad0f840369c3e64dc6a0bc6a936d53a213ce10783f3d1a3430f  $2
3698da9aad40c26c10f6aa31f8366158914e0a351d31f1084c6b8032147f4616  $3
35f6549d078fd11a9d9303436e9b981206c22350a1687d26d907a56858eaa1e1  $4
EOF
mkdir -p "$5"
out=$(cd "$5" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work"/{uboot,atf,stub,lpddr4}
tar xzf "$1" --strip-components=1 -C "$work/uboot"
tar xzf "$2" --strip-components=1 -C "$work/atf"
tar xzf "$3" --strip-components=1 -C "$work/stub"
{ cat "$4"; echo; } | patch -s -d "$work/atf" -p1 --fuzz=0
patch -s -d "$work/uboot" -p1 --fuzz=0 <"$here/../patches/0001-rocknix-dram_sun50i_h616.patch"
patch -s -d "$work/stub" -p1 --fuzz=0 <"$here/stub-wake-tick.patch"
bl31() {
    rm -rf "$work/atf/build"
    make -s -C "$work/atf" CC="${CROSS_COMPILE}gcc" PLAT=sun50i_h616 BUILD_STRING=birdos LOG_LEVEL=20 "$@" bl31 >"$work/log" 2>&1 ||
        { tail -20 "$work/log" >&2; exit 1; }
}
bl31
cp "$work/atf/build/sun50i_h616/release/bl31.bin" "$out/bl31-off.bin"
patch -s -d "$work/atf" -p1 --fuzz=0 <"$here/tfa-system-suspend.patch"
# Switched off, the patch must leave no trace.
bl31
cmp "$out/bl31-off.bin" "$work/atf/build/sun50i_h616/release/bl31.bin"
# The stub's Makefile takes the RAM type from the first matching line,
# comments included. Leave it only the values that are set.
grep -v '^#' "$here/../base.config" >"$work/lpddr4.config"
make -s -C "$work/lpddr4" -f "$work/stub/Makefile" SRC_DIR="$work/stub" UBOOT_DIR="$work/uboot" \
    ATF_DIR="$work/atf" DEFCONFIG="$work/lpddr4.config" OUT=stub.bin >"$work/log" 2>&1 ||
    { tail -20 "$work/log" >&2; exit 1; }
key=$(awk '$2 == "STUB_DRAM_TYPE" || $2 == "CONFIG_DRAM_CLK" {print $2 "=" $3}' "$work/lpddr4/boards/board.h" | sort | paste -sd ' ' -)
[[ $key = "CONFIG_DRAM_CLK=672 STUB_DRAM_TYPE=8" ]] || { echo "wrong stub: $key" >&2; exit 1; }
bl31 SUNXI_SYSTEM_SUSPEND=1 SUNXI_SUSPEND_STUB="$work/stub/stub.bin"
built=$work/atf/build/sun50i_h616/release
# The stub overwrites SRAM A1, so BL31 may keep nothing in SRAM.
"${CROSS_COMPILE}nm" -n "$built/bl31/bl31.elf" | awk '$2 ~ /^[tTdDbBrR]$/ && $1 < "0000000040000000" {bad=1; print} END {exit bad}'
cp "$built/bl31.bin" "$out/"
cp "$work/stub/stub.bin" "$work/lpddr4/stub.elf" "$out/"
cd "$out"
wc -c bl31-off.bin bl31.bin stub.bin | sed '$d'
sha256sum bl31-off.bin bl31.bin stub.bin
