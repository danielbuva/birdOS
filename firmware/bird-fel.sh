#!/bin/sh
# Talk to a unit in Allwinner FEL mode over USB. Writes nothing to any card.
#
#   bird-fel.sh check          the unit is in FEL: SoC and SID
#   bird-fel.sh strap          read the RAM straps as the SPL and boot0 do, before any RAM setup
#   bird-fel.sh spl LOADER     strap, then LOADER's first stage from RAM, then the RAM size it set up
#   bird-fel.sh boot LOADER    the whole LOADER from RAM; it starts the system on the card in TF1
#
# LOADER is a loader file as written at byte 8192 of a card
# (kernel/work/loader/loader.bin). See docs/FEL.md for getting a unit into FEL,
# what each step proves and what it cannot.
#
# Needs sunxi-fel from sunxi-tools on the host. This script installs nothing:
# set SUNXI_FEL to its path if it is not on PATH.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
FEL=${SUNXI_FEL:-sunxi-fel}
SUPPORTED=fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe
H616=00001823

# H616 pin controller, port H (index 7, 0x24 bytes per port). The SPL reads
# PH6 alone; Anbernic's boot0 also reads PH7, PH8 and PH10 (docs/LPDDR3.md).
# PH6 and PH7 are fields 6 and 7 of CFG0, PH8 and PH10 fields 0 and 2 of CFG1
# (4 bits each, 0 = input). PULL0 has 2 bits per pin (1 = up), DAT one.
PH_CFG0=0x0300b0fc
PH_CFG1=0x0300b100
PH_DAT=0x0300b10c
PH_PULL0=0x0300b118

fail() { printf 'bird-fel: %s\n' "$*" >&2; exit 1; }
say() { printf 'bird-fel: %s\n' "$*"; }
hex() { printf '0x%08x' "$1"; }

need_fel() {
	command -v "$FEL" >/dev/null 2>&1 ||
		fail "$FEL not found. Install sunxi-tools on this host, or set SUNXI_FEL"
}

readl() { "$FEL" readl "$1"; }
writel() { "$FEL" writel "$1" "$2"; }

check_soc() {
	ver=$("$FEL" ver 2>&1) || fail "no unit in FEL mode on USB ($ver)"
	soc=$(printf '%s\n' "$ver" | sed -n 's/.*soc=\([0-9a-fA-F]*\).*/\1/p')
	[ "$soc" = "$H616" ] || fail "found SoC '$soc', expected $H616 (H616 family, H700): $ver"
	say "unit in FEL: $ver"
}

check_loader() {
	[ -f "$1" ] || fail "no loader file $1"
	python3 -B "$ROOT/kernel/uboot-fast/check/fel-image.py" "$1" ||
		fail "$1 would not load over FEL the way SPL loads it from the card"
	sum=$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1")
	if [ "$sum" = "$SUPPORTED" ]; then
		say "loader is the supported fe50103b"
	else
		say "loader is NOT the supported loader: $sum"
	fi
}

strap_bits() {
	dat=$(readl $PH_DAT)
	echo $(( ((dat >> 6) & 1) | ((dat >> 7) & 1) << 1 | ((dat >> 8) & 1) << 2 | ((dat >> 10) & 1) << 3 ))
}

read_strap() {
	cfg0=$(readl $PH_CFG0)
	cfg1=$(readl $PH_CFG1)
	pull=$(readl $PH_PULL0)
	# Inputs with their pull-ups, as the SPL and Anbernic's boot0 read them.
	writel $PH_PULL0 "$(hex $(( (pull & ~0x33f000) | 0x115000 )))"
	writel $PH_CFG0 "$(hex $(( cfg0 & ~0xff000000 )))"
	writel $PH_CFG1 "$(hex $(( cfg1 & ~0xf0f )))"
	first=$(strap_bits)
	sleep 1
	second=$(strap_bits)
	writel $PH_CFG1 "$(hex "$cfg1")"
	writel $PH_CFG0 "$(hex "$cfg0")"
	writel $PH_PULL0 "$(hex "$pull")"
	[ "$first" = "$second" ] ||
		fail "the straps changed between reads (set $first, then $second). Stop here"
	if [ $(( first & 1 )) -eq 1 ]; then spl=LPDDR4; say "PH6 high: LPDDR4 (vdd-dram 1.1 V)"
	else spl=LPDDR3; say "PH6 low: LPDDR3 (vdd-dram 1.2 V)"; fi
	case $first in 14) boot0=LPDDR3 ;; 15|0) boot0=LPDDR4 ;; *) boot0=DDR3 ;; esac
	say "boot0 set $first (PH6 PH7 PH8 PH10 = $(( first & 1 )) $(( first >> 1 & 1 )) $(( first >> 2 & 1 )) $(( first >> 3 & 1 ))): $boot0"
	[ "$spl" = "$boot0" ] ||
		fail "STOP: the SPL and Anbernic's boot0 would pick different RAM types"
}

# Size the RAM the first stage set up: write a marker at the start, then one
# at each power of two, and see where the start gets overwritten. Only the
# 3 GiB below 4 GiB are reachable over FEL.
ram_size() {
	base=0x40000000
	writel $base 0x5a5a0000
	for mib in 256 512 1024 2048; do
		addr=$(hex $(( base + (mib << 20) )))
		marker=$(hex $(( 0x5a5a0000 | mib )))
		writel "$addr" "$marker"
		if [ "$(readl $base)" != 0x5a5a0000 ] || [ "$(readl "$addr")" != "$marker" ]; then
			say "RAM: $mib MiB"
			return
		fi
	done
	say "RAM: more than 2048 MiB"
}

cmd=${1:-}
case $cmd in
	check)
		need_fel
		check_soc
		say "SID $("$FEL" sid)"
		;;
	strap)
		need_fel
		check_soc
		read_strap
		;;
	spl)
		[ $# -eq 2 ] || fail "usage: bird-fel.sh spl LOADER"
		need_fel
		check_loader "$2"
		check_soc
		read_strap
		say "running the first stage from RAM"
		"$FEL" spl "$2" ||
			fail "the first stage did not hand back: RAM setup stopped or the SPL restarted. The card was not touched"
		ram_size
		say "done. Hold the power button to turn the unit off"
		;;
	boot)
		[ $# -eq 2 ] || fail "usage: bird-fel.sh boot LOADER"
		need_fel
		check_loader "$2"
		check_soc
		say "running the whole loader from RAM; it reads the card in TF1 as on a normal start"
		"$FEL" uboot "$2"
		say "handed over. Nothing was written to the card's loader area"
		;;
	*)
		sed -n '2,13s/^# \{0,1\}//p' "$0" >&2
		exit 2
		;;
esac
