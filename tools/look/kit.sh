#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Builds a handheld timing kit for looks: tools/look/kit.sh OUT LOOK...
# OUT gets one program a look, the plain menu to compare with, a made-up card
# and run.sh. Needs clang, lld, a C library for AArch64 Linux (Ubuntu:
# libc6-dev-arm64-cross, libgcc-14-dev-arm64-cross) and Python with Pillow.
# The card's pictures are real covers at the size the Scraper keeps them, fetched
# from libretro-thumbnails, so a kit is for our own handhelds and is never
# published. BIRD_COVERS_MARK=1 gives flat stand-ins and needs no network.
# BIRD_COVERS_MADE=1 gives made-up ones of the same sizes (c-kit.sh).
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:?usage: kit.sh OUT LOOK...}
shift
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

build() { # name flags...
	name=$1
	shift
	${CC:-clang} --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -w -static -s -fuse-ld=lld -DBIRD_KIT \
		"$@" -o "$out/menu-$name" "$root/tools/look/film.c"
}
build plain -DFILM_PLAIN
for look; do
	build "$look" "-DBIRD_LOOK=\"$look/look.h\""
done

# The card a look sees, and the buttons: move around Home, go three pages down
# to a list of games, scroll it, come back. A is pressed only on the way down,
# so that no film or game is started.
BIRD_HOME_STYLE=everything BIRD_COVERS_BOX=288x272 python3 -B - "$root" "$work" <<'PY'
import pathlib, sys
root, work = map(pathlib.Path, sys.argv[1:])
sys.path.insert(0, str(root / "tools/look"))
import demo, library
demo.make_card(work / "storage")
library.dress(work / "storage")
battery = work / "sys/class/power_supply/battery"
battery.mkdir(parents=True)
(battery / "capacity").write_text("64\n")
(battery / "status").write_text("Discharging\n")
(work / "run/bird").mkdir(parents=True)
(work / "run/bird/application-contract-ready").touch()
PY
# The card's links must hold on the handheld, wherever it is unpacked.
tar -C "$work" -cf "$out/card.tar" storage sys run
press() { # times, pause in ms, button
	n=$1
	while [ "$n" -gt 0 ]; do echo "$2 $3"; n=$((n - 1)); done
}
{
	press 6 500 r; press 6 500 l; press 4 500 d; press 4 500 u
	press 1 900 a; press 1 900 a
	press 3 500 d; press 3 500 u
	press 1 900 a
	press 6 700 t # each view of the games, and back to the first
	press 20 250 d; press 10 250 u; press 12 90 d; press 4 500 r; press 4 500 l
	press 3 900 b
	press 12 300 r
	echo "1500 ."
} >"$work/buttons.txt"
cp "$work/buttons.txt" "$out/buttons.txt"

cat >"$out/run.sh" <<'RUN'
#!/bin/sh
# Run from a folder in memory (/tmp), menu showing, lid open: sh run.sh
# Each menu draws on the screen and presses its own buttons, about a minute
# each. Don't touch the buttons meanwhile. Nothing is written to the card.
set -u
here=$(cd "$(dirname "$0")" && pwd)
case $here in /tmp/*) ;; *) echo "copy this folder to /tmp and run it there"; exit 1 ;; esac
clocks() {
	echo "  governor $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)," \
		"kHz $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null)," \
		"temp $(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null)"
}
for program in "$here"/menu-*; do
	for run in 1 2; do
		rm -rf "$here/card" && mkdir "$here/card" && tar -C "$here/card" -xf "$here/card.tar"
		echo "== ${program##*/menu-}, run $run"
		clocks
		"$program" "$here/card" "$here/buttons.txt" || echo "  FAILED"
		clocks
	done
done
rm -rf "$here/card"
echo "Done. Press a button to open a page and go back, so the menu draws itself again."
RUN
sum=sha256sum
command -v sha256sum >/dev/null || sum="shasum -a 256" # a Mac
( cd "$out" && $sum menu-* card.tar buttons.txt run.sh >SHA256SUMS )
ls -l "$out"
