#!/bin/sh
# arqGBA against the unit's own mGBA. Reads games, writes only under its own folder.
# usage: sh run.sh OUT GAME.gba|GAME.zip ...        (unzipped copies go to /tmp and are removed)
# MGBA=/path/to/mgba_libretro.so names the installed core; FRAMES, RUNS and VARIANTS may be set.
# PRESS=-n presses nothing, so both emulators show the same intro and demo and do the same work.
set -u
kit=$(cd "$(dirname "$0")" && pwd)
out=$1; shift
mkdir -p "$out" /tmp/arq/empty
MGBA=${MGBA:-/usr/lib/libretro/mgba_libretro.so}
[ -f "$MGBA" ] || { echo "no installed mgba_libretro.so: set MGBA="; exit 1; }
echo "installed core: $MGBA $(sha256sum "$MGBA" | cut -c1-16)" >"$out/about.txt"
cpu=/sys/devices/system/cpu/cpu0/cpufreq
old=$(cat $cpu/scaling_governor 2>/dev/null)
restore() { [ -n "$old" ] && echo "$old" >$cpu/scaling_governor; rm -rf /tmp/arq/game; }
trap restore EXIT INT TERM
echo performance >$cpu/scaling_governor 2>/dev/null
echo "clock $(cat $cpu/scaling_cur_freq 2>/dev/null) kHz" >>"$out/about.txt"
n=0
for game in "$@"; do
	n=$((n + 1)); rm -rf /tmp/arq/game; mkdir -p /tmp/arq/game
	case $game in
	*.zip) unzip -qo "$game" -d /tmp/arq/game || continue; rom=$(find /tmp/arq/game -iname '*.gba' | head -1) ;;
	*) cp "$game" /tmp/arq/game/g.gba || continue; rom=/tmp/arq/game/g.gba ;;
	esac
	cat "$rom" >/dev/null
	echo "g$n $(basename "$game")" >>"$out/about.txt"
	for run in $(seq 1 "${RUNS:-3}"); do
		for v in ${VARIANTS:-installed mgba-pgo arq-plain arq-tuned arq-tuned-thread}; do
			opt=
			case $v in
			installed) core=$MGBA ;;
			mgba-pgo) core=$kit/mgba-pgo.so ;;
			arq-plain) core=$kit/arq-plain.so ;;
			arq-tuned) core=$kit/arq-tuned.so ;;
			arq-tuned-thread) core=$kit/arq-tuned.so; opt="-q arq_gba_threaded_video=auto" ;;
			esac
			sleep 2
			printf '%s g%s run%s ' "$v" "$n" "$run" >>"$out/times.txt"
			"$kit/bench" "$core" "$rom" "${FRAMES:-5400}" $opt ${PRESS:-} -p "$out/g$n-$v.ppm" >>"$out/times.txt" 2>>"$out/errors.txt" || echo FAILED >>"$out/times.txt"
		done
	done
	echo "temperature after g$n: $(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null)" >>"$out/about.txt"
done
echo "done: $out"
