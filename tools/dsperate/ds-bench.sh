#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# DS emulator cost on a handheld: DSperate builds and DraStic on one game.
# No screen, no sound, nothing written outside a temporary directory. Run it
# with no game open.
#
#   ds-bench.sh GAME.nds DSPERATE_BINARY...      (ROUNDS=3 FRAMES=1800)
# Files copied from a Mac arrive without the right to run: chmod +x dsperate-* first.
#
# A binary named dsperate-stages (build.sh) is not compared. It runs once, at
# the end, and prints where each frame's time went (DS_PROFILE).
#
# Both start the game from power-on with no buttons, run FRAMES frames
# uncounted and then count FRAMES, drawing every frame. Compare DSperate's
# "frame ms" mean with DraStic's "Full run time", at hires_3d=0: DSperate draws
# 3D at the DS's own size, and hires_3d=1, the shipped setting, is DraStic at
# four times the pixels. DraStic's time holds a copy to the made-up screen,
# about 0.65 ms in Mario Kart. Its "Screen Update" is NOT that copy: DraStic
# runs seven phases of FRAMES frames on end, each with a part switched off, and
# the differences it prints compare different stretches of the game. "work ms" adds scaling
# to a made-up screen. The start-up of the two differs by some frames.
#
# The units' SDL has no screenless driver. A libSDL2-2.0.so.0 beside this
# script (build.sh makes it) is used for these runs only.
set -u
game=$1; shift
rounds=${ROUNDS:-3} frames=${FRAMES:-1800} run=${RUN:-}
drastic=${DRASTIC:-/usr/config/drastic}
here=$(cd "$(dirname "$0")" && pwd)
[ -r "$game" ] || { echo "cannot read $game" >&2; exit 1; }
tmp=$(mktemp -d /tmp/ds-bench.XXXXXX) || exit 1
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' INT TERM HUP
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy HOME="$tmp" DS_FRAME_STATS=1
[ ! -e "$here/libSDL2-2.0.so.0" ] || export LD_LIBRARY_PATH="$here"

temp() { cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0; }
clock() { cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null || echo 0; }

# dsperate BINARY COUNTED_FRAMES, drastic COUNTED_FRAMES [HIRES]: output in $tmp/log.
dsperate() {
    rm -rf "$tmp/s"; mkdir "$tmp/s"
    timeout -k 10 300 $run "$1" "$game" --no-audio --no-vsync --limiter off \
        --frames $(($2 * 2)) --stats-from "$2" --saves "$tmp/s" --states "$tmp/s" >"$tmp/log" 2>&1
}
drastic() {
    # DraStic opens its settings and saves relative to where it runs.
    # Draw every frame. The shipped settings may skip and draw 3D at four times the pixels.
    rm -rf "$tmp/d"; cp -r "$drastic" "$tmp/d"
    sed -i -e 's/^frameskip_type = .*/frameskip_type = 0/' \
        -e "s/^hires_3d = .*/hires_3d = ${2:-0}/" "$tmp/d/config/drastic.cfg" || return 1
    (cd "$tmp/d" && timeout -k 10 300 $run ./drastic --benchmark "$1" "$game") >"$tmp/log" 2>&1
}

# The stage-timing build has no SDL frontend and takes other options.
stages=
for bin; do
    shift
    case ${bin##*/} in dsperate-stages) stages=$bin ;; *) set -- "$@" "$bin" ;; esac
done
profile() {
    rm -rf "$tmp/s"; mkdir "$tmp/s"
    DS_PROFILE=1 timeout -k 10 600 $run "$stages" --direct "$game" --frames $(($1 * 2)) --stats-from "$1" >"$tmp/log" 2>&1
}

# Everything must start before anything is measured.
bad=0
[ -z "$stages" ] || profile 30 || { echo "dsperate-stages failed:"; tail -5 "$tmp/log"; bad=1; }
for bin; do
    dsperate "$bin" 30 || { echo "${bin##*/} failed ($?):"; tail -5 "$tmp/log"; bad=1; }
done
have=no
if [ -x "$drastic/drastic" ]; then
    # Not fewer frames: at 30 DraStic misses a position file, stands still and ignores TERM.
    if drastic 1800 && grep -q 'Full run time' "$tmp/log"; then have=yes
    else echo "drastic failed:"; tail -5 "$tmp/log"; bad=1; fi
else
    echo "no DraStic in $drastic"; bad=1
fi
[ "$bad" = 0 ] || exit 1
[ "${CHECK:-}" != 1 ] || { echo "all start"; exit 0; }

echo "game=${game##*/} counted=$frames governor=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unknown)"
i=1
while [ "$i" -le "$rounds" ]; do
    for bin; do
        t=$(temp)
        dsperate "$bin" "$frames" || { echo "round=$i ${bin##*/} failed"; tail -5 "$tmp/log"; continue; }
        echo "round=$i build=${bin##*/} khz=$(clock) temp=$t..$(temp)"
        grep -E '^(frame ms|work ms|work budget)' "$tmp/log" | sed 's/^/    /'
    done
    for hires in 0 1; do
        t=$(temp)
        if drastic "$frames" "$hires"; then
            echo "round=$i build=drastic hires_3d=$hires khz=$(clock) temp=$t..$(temp)"
            grep 'run time:' "$tmp/log" | sed 's/^ */    /'
        else
            echo "round=$i drastic hires_3d=$hires failed"; tail -5 "$tmp/log"
        fi
    done
    i=$((i + 1))
done
if [ -n "$stages" ]; then
    echo "stages (times add probes' own cost: compare rows, not builds)"
    if profile "$frames"; then grep -E '^(\[profile\]|\[frames\]|frame ms|frame budget)' "$tmp/log" | sed 's/^/    /'
    else echo "stages failed"; tail -5 "$tmp/log"; fi
fi
