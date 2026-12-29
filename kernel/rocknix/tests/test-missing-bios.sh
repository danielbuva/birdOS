#!/usr/bin/env bash
# run-content.sh names the BIOS file a core can't start without, and holds no
# game that would run: any accepted name is enough.
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
script=$root/kernel/rocknix/stock-root/run-content.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# Bash 3 can finish sourcing a pipe before sed has written the functions.
sed -n '/^bios_any() {/,/^prepare_fmsx_bios() {/p' "$script" | sed '$d' >"$tmp/.functions"
source "$tmp/.functions"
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
check 'quasi88/n88.rom' quasi88 pc88 a.d88
check 'np2kai/bios.rom and np2kai/font.bmp' np2kai pc98 a.hdi np2kai/bios.rom
check 'panafz10.bin' opera 3do a.chd
check '' opera 3do a.chd panafz1.bin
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

disc() { # expected list
	local got=
	if missing_disc_file "$tmp/$2"; then got=$DISC_NEEDED; fi
	[ "$got" = "$1" ] || { echo "FAIL $2: '$got' not '$1'"; exit 1; }
}
rm -rf "$tmp"/*
printf 'FILE "Game (Track 1).bin" BINARY\r\n  TRACK 01 MODE2/2352\r\nFILE "two.bin" BINARY\r\n' >"$tmp/a.cue"
disc 'Game (Track 1).bin' a.cue
: >"$tmp/Game (Track 1).bin"
disc '' a.cue                       # a later track may be missing
printf '\xef\xbb\xbfFILE other.bin BINARY\n' >"$tmp/b.cue"
disc other.bin b.cue
: >"$tmp/b.img"
disc '' b.cue                       # a file under the list's own name counts
printf '3\n1 0 4 2352 "track one.bin" 0\n2 600 0 2352 track2.raw 0\n' >"$tmp/c.gdi"
disc 'track one.bin' c.gdi
: >"$tmp/track one.bin"
disc '' c.gdi
printf '# discs\nsub\\d1.chd\nd2.chd\n' >"$tmp/d.m3u"
disc d1.chd d.m3u
mkdir "$tmp/sub"; : >"$tmp/sub/d1.chd"
disc '' d.m3u
printf 'FILE "gone.bin" BINARY\n' >"$tmp/e.cue"; echo e.cue >"$tmp/f.m3u"
disc gone.bin f.m3u
: >"$tmp/g.cue"
disc '' g.cue                       # nothing named: the core decides
disc '' a.chd
echo "missing disc file: named, and only when nothing could start"

# A core that runs without its files never fails back to the script by itself,
# so the direct runner (bird-run.h) has to leave the game to the script.
runner=$root/tools/system/bird-run.h
want=$(sed -n '/^\t\tapplewin)$/,/;;/p' "$script" | grep -o 'apple2/[A-Za-z0-9_]*\.rom' | sort -u)
got=$(grep -o 'APPLE2_ROMS "[A-Za-z0-9_]*\.rom"' "$runner" | sed 's/.* "/apple2\//;s/"$//' | sort -u)
[ -n "$want" ] && [ "$got" = "$want" ] || { echo "FAIL Apple II files: script [$want] runner [$got]"; exit 1; }
echo "Apple II without its files: the direct start leaves it to the script, which names them"
