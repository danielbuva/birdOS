#!/usr/bin/env bash
# run-content.sh names the BIOS file a core can't start without, and holds no
# game that would run: any accepted name is enough.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
script=$root/kernel/rocknix/stock-root/run-content.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
source <(sed -n '/^bios_any() {/,/^prepare_fmsx_bios() {/p' "$script" | sed '$d')
export BIRD_BIOS_DIR=$tmp

check() { # core platform content files... -> expected message ('' is run)
	local want=$1 got=
	BIRD_CORE=$2 BIRD_PLATFORM=$3 CONTENT=$4
	shift 4
	rm -rf "$tmp"/*
	local file
	for file; do mkdir -p "$(dirname "$tmp/$file")"; : >"$tmp/$file"; done
	if missing_bios; then got=$BIOS_NEEDED; fi
	[ "$got" = "$want" ] || { echo "FAIL $BIRD_CORE [$*]: '$got' not '$want'"; exit 1; }
}

check tos.img hatari atarist a.st
check '' hatari atarist a.st tos.img
check 'keropi/iplrom.dat and keropi/cgrom.dat' px68k x68000 a.xdf keropi/iplrom.dat
check '' px68k x68000 a.xdf keropi/iplrom30.dat keropi/cgrom.tmp
check o2rom.bin o2em odyssey2 a.bin
check '' o2em odyssey2 a.bin c52.bin
check 'sl31253.bin and sl31254.bin' freechaf channelf a.chf sl31253.bin
check '' freechaf channelf a.chf sl90025.bin sl31254.bin
check 'exec.bin and grom.bin' freeintv intellivision a.int grom.bin
check lynxboot.img handy atarilynx a.lnx
check colecovision.rom gearcoleco colecovision a.col
check '' beetle_pce_fast pcengine a.pce
check syscard3.pce beetle_pce_fast pcenginecd a.CUE
check '' beetle_pce_fast pcenginecd a.chd syscard2.pce
check '' genesis_plus_gx megadrive a.md
check bios_CD_U.bin genesis_plus_gx segacd a.chd
check '' picodrive segacd a.chd bios_CD_E.bin
check '' gambatte gb a.gb
echo "missing BIOS: named for each core that needs one"
