#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# DS emulator cost on a handheld: DSperate builds against each other, and
# DraStic's own benchmark on the same game. No screen, no sound, nothing
# written outside a temporary directory. Run it with no game open.
#
#   ds-bench.sh GAME.nds DSPERATE_BINARY...      (ROUNDS=3 FRAMES=3600)
#
# From power-on with no buttons, so every build runs the same frames.
set -eu
game=$1; shift
rounds=${ROUNDS:-3} frames=${FRAMES:-3600} run=${RUN:-}
drastic=${DRASTIC:-/usr/config/drastic}
tmp=$(mktemp -d /tmp/ds-bench.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' INT TERM HUP
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy HOME="$tmp" DS_FRAME_STATS=1

temp() { cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0; }
clock() { cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null || echo 0; }

echo "game=${game##*/} frames=$frames governor=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unknown)"
i=1
while [ "$i" -le "$rounds" ]; do
    for bin; do
        mkdir -p "$tmp/s"
        t=$(temp)
        $run "$bin" "$game" --no-audio --no-vsync --limiter off --frames "$frames" \
            --saves "$tmp/s" --states "$tmp/s" >"$tmp/log" 2>&1 || { tail -5 "$tmp/log"; exit 1; }
        # "frame ms" is the emulation, "work ms" adds the present.
        echo "round=$i build=${bin##*/} khz=$(clock) temp=$t..$(temp) $(grep '^frame ms' "$tmp/log")"
        grep '^frame budget' "$tmp/log" | sed 's/^/    /'
        rm -rf "$tmp/s"
    done
    if [ -x "$drastic/drastic" ]; then
        # DraStic opens its settings and saves relative to where it runs.
        rm -rf "$tmp/d"; cp -r "$drastic" "$tmp/d"
        echo "round=$i build=drastic khz=$(clock) temp=$(temp)"
        (cd "$tmp/d" && timeout 120 $run ./drastic --benchmark 600 "$game" 2>&1 | tail -12 | sed 's/^/    /') || true
    fi
    i=$((i + 1))
done
