#!/bin/sh
# The canonical catalog path must reach the exact ROCKNIX provider tuple.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
RUNNER=$ROOT/kernel/rocknix/stock-root/run-content.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-rom-provider-map.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

python3 - "$RUNNER" "$TMP/rocknix-tuple.sh" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text()
start = source.index("rocknix_tuple() {")
end = source.index("\n}\n\nrun_network_helper() {", start) + 2
Path(sys.argv[2]).write_text(source[start:end] + "\n")
PY
sh -n "$TMP/rocknix-tuple.sh"

cat >"$TMP/cases.tsv" <<'EOF'
32X	sega32x retroarch picodrive
A2600	atari2600 retroarch stella
A5200	atari5200 retroarch a5200
A7800	atari7800 retroarch prosystem
AMIGA	amiga retroarch puae2021
ATOMISWAVE	atomiswave retroarch flycast2021
C64	c64 retroarch vice_x64
COLECO	colecovision retroarch gearcoleco
CPC	amstradcpc retroarch cap32
CPS1	cps1 retroarch fbneo
CPS2	cps2 retroarch fbneo
CPS3	cps3 retroarch fbneo
DOS	pc retroarch dosbox_pure
DREAMCAST	dreamcast retroarch flycast2021
FBNEO	fbneo retroarch fbneo
FC	famicom retroarch nestopia
GB	gb retroarch gambatte
GBA	gba retroarch mgba
GBC	gbc retroarch gambatte
GG	gamegear retroarch gearsystem
GW	gameandwatch retroarch gw
HBMAME	arcade retroarch fbneo
INTV	intellivision retroarch freeintv
LYNX	atarilynx retroarch handy
MAME	mame retroarch mame2003_plus
MD	megadrive retroarch genesis_plus_gx
MS	mastersystem retroarch gearsystem
MSX	msx retroarch fmsx
N64	n64 retroarch mupen64plus_next
NAOMI	naomi retroarch flycast2021
NDS	nds drastic drastic-sa
NEOCD	neocd retroarch neocd
NEOGEO	neogeo retroarch fbneo
NGP	ngpc retroarch beetle_ngp
OPENBOR	openbor OpenBOR OpenBOR
PCE	pcengine retroarch beetle_pce_fast
PCECD	pcenginecd retroarch beetle_pce_fast
PICO	pico-8 retroarch fake08
POKEMINI	pokemini retroarch pokemini
PS	psx retroarch pcsx_rearmed
PSP	psp ppsspp ppsspp-sa
Ports	ports portmaster portmaster
SATURN	saturn retroarch yabasanshiro
SEGACD	segacd retroarch genesis_plus_gx
SG1000	sg-1000 retroarch gearsystem
SGB	sgb retroarch mgba
SNES	snes retroarch snes9x
SUPERVISION	supervision retroarch potator
TIC80	tic-80 retroarch tic80
VB	virtualboy retroarch beetle_vb
VECTREX	vectrex retroarch vecx
WS	wonderswancolor retroarch beetle_wswan
ZXS	zxspectrum retroarch fuse
ARDUBOY	arduboy retroarch arduous
ATARI800	atari800 retroarch atari800
ATARIST	atarist retroarch hatari
CAVESTORY	cavestory retroarch nxengine
SCUMMVM	scummvm retroarch scummvm
EASYRPG	easyrpg retroarch easyrpg
CHANNELF	channelf retroarch freechaf
DAPHNE	daphne retroarch hypseushw
APPLE2	apple2 retroarch applewin
ONSCRIPTER	onscripter retroarch onscripter
WOLF	wolf retroarch ecwolf
OUTRUN	outrun retroarch cannonball
PC88	pc88 retroarch quasi88
PC98	pc98 retroarch np2kai
X1	x1 retroarch x1
VIC20	vic20 retroarch vice_xvic
PLUS4	plus4 retroarch vice_xplus4
C128	c128 retroarch vice_x128
PET	pet retroarch vice_xpet
3DO	3do retroarch opera
J2ME	j2me retroarch nano_j2me
CHIP8	chip8 retroarch jaxe
DOOM	doom retroarch prboom
MEGADUCK	megaduck retroarch sameduck
ODYSSEY2	odyssey2 retroarch o2em
QUAKE	quake retroarch tyrquake
SEGAPICO	segapico retroarch genesis_plus_gx
SUPERGRAFX	supergrafx retroarch beetle_supergrafx
UZEBOX	uzebox retroarch uzem
VIRCON32	vircon32 retroarch vircon32
WASM4	wasm4 retroarch wasm4
X68000	x68000 retroarch px68k
ZX81	zx81 retroarch 81
EOF

. "$TMP/rocknix-tuple.sh"
while IFS="	" read -r DIRECTORY EXPECTED; do
	HOST_PATH=/storage/roms/$DIRECTORY/test.rom
	ACTUAL=$(rocknix_tuple)
	[ "$ACTUAL" = "$EXPECTED" ] || {
		printf 'wrong tuple for %s: %s\n' "$HOST_PATH" "$ACTUAL" >&2
		exit 1
	}
done <"$TMP/cases.tsv"

for HOST_PATH in \
	/mnt/mmc/ROMS/A2600/test.rom \
	/storage/ROMS/A2600/test.rom \
	/storage/roms/UNKNOWN/test.rom \
	/storage/media/WATCH/test.mkv; do
	if rocknix_tuple >/dev/null 2>&1; then
		printf 'noncanonical provider path accepted: %s\n' "$HOST_PATH" >&2
		exit 1
	fi
done

printf '%s\n' 'stock-root canonical ROM provider mapping tests passed'
