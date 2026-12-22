#!/bin/bash
# Build a BL31 whose idle cores can lose power (docs/IDLE_POWER.md), on top of
# the deep sleep one. Files only: no loader, no raw area, nothing a normal
# build reads.
#
#   CROSS_COMPILE=aarch64-linux-gnu- build.sh ATF.tgz GCC-ASM.patch SLEEP OUT
#
# ATF.tgz and GCC-ASM.patch are the pinned files sleep/build.sh takes, SLEEP is
# the directory it made, with the same compiler. OUT gets bl31-both (deep sleep
# and idle cores, for a loader) and bl31-idle (idle cores only), each as bin and
# elf. For a loader, pass OUT/bl31-both.bin as SLEEP_BL31 to jump/build.sh.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ $# = 4 && ! -e $4 ]] || { echo "usage: build.sh ATF GCC-PATCH SLEEP OUT (OUT must not exist)" >&2; exit 2; }
: "${CROSS_COMPILE:?set CROSS_COMPILE}"
unset MAKEFLAGS MFLAGS ARCH CFLAGS LDFLAGS
export SOURCE_DATE_EPOCH=1782880651 LC_ALL=C
sha256sum -c - >/dev/null <<EOF
30abf4da07418ad0f840369c3e64dc6a0bc6a936d53a213ce10783f3d1a3430f  $1
35f6549d078fd11a9d9303436e9b981206c22350a1687d26d907a56858eaa1e1  $2
EOF
sleep=$(cd "$3" && pwd)
mkdir -p "$4"
out=$(cd "$4" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/atf"
tar xzf "$1" --strip-components=1 -C "$work/atf"
{ cat "$2"; echo; } | patch -s -d "$work/atf" -p1 --fuzz=0
patch -s -d "$work/atf" -p1 --fuzz=0 <"$here/../sleep/tfa-system-suspend.patch"
patch -s -d "$work/atf" -p1 --fuzz=0 <"$here/tfa-cpu-idle.patch"
built=$work/atf/build/sun50i_h616/release
bl31() {
    rm -rf "$work/atf/build"
    make -s -C "$work/atf" CC="${CROSS_COMPILE}gcc" PLAT=sun50i_h616 BUILD_STRING=birdos LOG_LEVEL=20 "$@" bl31 >"$work/log" 2>&1 ||
        { tail -20 "$work/log" >&2; exit 1; }
}
deep=(SUNXI_SYSTEM_SUSPEND=1 SUNXI_SUSPEND_STUB="$sleep/stub.bin")
# Switched off, the patch must leave no trace in either BL31.
bl31
cmp "$sleep/bl31-off.bin" "$built/bl31.bin"
bl31 "${deep[@]}"
cmp "$sleep/bl31.bin" "$built/bl31.bin"
keep() {
    # A core that loses power may keep nothing in SRAM, which the stub overwrites.
    "${CROSS_COMPILE}nm" -n "$built/bl31/bl31.elf" | awk '$2 ~ /^[tTdDbBrR]$/ && $1 < "0000000040000000" {bad=1; print} END {exit bad}'
    # BL31 and its memory have to end below 0x40040000.
    "${CROSS_COMPILE}nm" "$built/bl31/bl31.elf" | awk '$3 == "__BL31_END__" {found=$1 <= "0000000040040000"; print $3, $1} END {exit !found}'
    cp "$built/bl31.bin" "$out/$1.bin"
    cp "$built/bl31/bl31.elf" "$out/$1.elf"
}
bl31 SUNXI_CPU_SUSPEND=1
keep bl31-idle
bl31 SUNXI_CPU_SUSPEND=1 "${deep[@]}"
keep bl31-both
cd "$out"
wc -c "$sleep/bl31-off.bin" "$sleep/bl31.bin" bl31-idle.bin bl31-both.bin | sed '$d; s|/.*/||'
sha256sum bl31-idle.bin bl31-both.bin
