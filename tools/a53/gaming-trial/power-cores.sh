#!/bin/sh
# arqGBA against the installed mGBA: battery draw in one scene, both as birdOS runs them. On the unit, after
# lab.sh on, shadow.sh on and late.py cores (it makes the fixtures). Pull the cable once, when asked; about
# 20 minutes. usage: sh power-cores.sh [GAME] [OUT]   (GAME as under /storage/roms)
L=/run/bird-lab; game=${1:-GBA/VRally3.gba}; out=${2:-$L/power}; core=/usr/lib/libretro/mgba_libretro.so
name=${game##*/}; name=${name%.*}
fix=$L/fixture-GBA$name
state=$(ls /storage/bird-data/States/mgba_p2_s*/$game/$name.state.auto)
[ -f "$fix" ] && [ -f "$fix-arq" ] && [ -f "$state" ] || { echo "run late.py cores first"; exit 1; }
grep -q bird-shadow /proc/self/mountinfo || { echo "shadow.sh on first"; exit 1; }
unbind() { while mountpoint -q $core; do umount $core || break; done; }
trap unbind EXIT INT TERM
mkdir -p "$out"
echo "pull the cable"
n=0
for arm in mgba arq arq mgba; do
	n=$((n + 1)); unbind
	if [ $arm = arq ]; then mount --bind $L/fix/arq_gba_libretro.so $core && cp "$fix-arq" "$state"; else cp "$fix" "$state"; fi || exit 1
	python3 -B $L/unplugged.py "$out/$n-$arm.json" "$game" --no-menu --tops 1416000 --rounds 3
	grep -q '"ended": "complete"' "$out/$n-$arm.json" || { echo "stopped at $n-$arm: see its \"ended\""; exit 1; }
done
echo "done: $out. Compare summary in the four files (mean mW)."
