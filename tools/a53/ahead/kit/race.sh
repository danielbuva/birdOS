#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Lab only (docs/AHEAD_OF_LIGHT.md). On a handheld: plays a game against the
# panel's own clock and works out what a picture drawn just ahead of the light
# would have shown. It draws nothing, installs nothing and writes only to
# /run, so a restart leaves no trace. The menu stays on screen.
#
#   sh race.sh look                    the kit's own test cartridges, a minute a console, then twice
#                                      half a minute with a pretend screen that checks every refresh
#   sh race.sh game CORE FILE [MIN [core-race options]]
#                                      a real game, MIN minutes (10)
#   sh race.sh ways CORE FILE          the same game five minutes in each of four ways of going on screen
#   sh race.sh busy CORE FILE          the same game for three minutes beside four busy loops: every
#                                      processor at full load, so only where the unit's owner agrees
#   sh race.sh report                  what every run so far said
#
# CORE: gambatte, genesis_plus_gx, mgba, nestopia or snes9x. A frame goes on
# screen with a flip, and before the last moment only with 8 ms in hand, unless
# core-race options say otherwise (--commit copy, --decide last|soon|MS,
# --reach MS). For the time of a run the processor's governor is `performance`,
# as in a game, and is then put back. A run stays on processors 1 to 3 (CPUS=e),
# as a game does. It does not start at 68 degrees or more and stops at 70,
# where the processor would slow.
set -u
here=$(cd "$(dirname "$0")" && pwd)
out=${AHEAD_OUT:-/run/ahead-kit}
policy=/sys/devices/system/cpu/cpufreq/policy0
panel=${PANEL:-drm}
cpus=${CPUS:-e}
was=
race=

# The warmest sensor, in thousandths of a degree.
heat() { cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | sort -n | tail -1 | grep . || echo 0; }
slow() {
    [ -n "$race" ] && kill "$race" 2>/dev/null
    [ -n "$was" ] && echo "$was" >$policy/scaling_governor
    race=
    was=
}
fast() {
    trap slow EXIT
    trap 'slow; exit 1' INT TERM HUP
    [ -w $policy/scaling_governor ] || return 0
    was=$(cat $policy/scaling_governor)
    echo performance >$policy/scaling_governor
}
# Snes9x and Nestopia draw when asked: eight lines at a time costs them least.
strip_of() { case $1 in nestopia | snes9x) echo 8 ;; *) echo 0 ;; esac; }
# The one core option a birdOS card sets.
options_of() { case $1 in gambatte) echo gambatte_gbc_color_correction=disabled ;; *) echo none=0 ;; esac; }

# play NAME CORE GAME SECONDS [core-race options]
play() {
    name=$1 core=$2 game=$3 seconds=$4
    shift 4
    [ -f "$here/cores/${core}_libretro.so" ] || { echo "race.sh: the kit has no core $core" >&2; return 2; }
    [ -f "$game" ] || { echo "race.sh: no game $game" >&2; return 2; }
    # A copy over a share or a card can lose the mark that a file is a program.
    [ -x "$here/core-race" ] || chmod 755 "$here/core-race" 2>/dev/null ||
        { echo "race.sh: core-race cannot be started from $here" >&2; return 2; }
    warm=$(heat)
    [ "$warm" -lt 68000 ] || { echo "race.sh: $((warm / 1000)) degrees is too warm for a fair run, wait" >&2; return 2; }
    mkdir -p "$out/core"
    AHEAD_CORE_DIR=$out/core "$here/core-race" "$here/cores/${core}_libretro.so" "$game" --panel "$panel" \
        --seconds "$seconds" --cpus "$cpus" --strip "$(strip_of "$core")" --options "$(options_of "$core")" "$@" \
        >"$out/$name.json" 2>"$out/$name.txt" &
    race=$!
    hot=
    while kill -0 "$race" 2>/dev/null; do
        sleep 2
        warm=$(heat)
        if [ "$warm" -ge 70000 ] && [ -z "$hot" ]; then
            hot=$warm
            kill "$race" 2>/dev/null
        fi
    done
    wait "$race"
    code=$?
    race=
    [ -z "$hot" ] || echo "race.sh: stopped at $((hot / 1000)) degrees" >>"$out/$name.txt"
    echo "$name, $(($(heat) / 1000)) degrees, $(cat $policy/scaling_cur_freq 2>/dev/null || echo "?") kHz, exit $code"
    sed 's/^/    /' "$out/$name.txt"
    return $code
}

case ${1:-} in
look)
    fast
    for pair in gambatte:gb genesis_plus_gx:md nestopia:nes snes9x:sfc mgba:gba; do
        core=${pair%%:*}
        play "look-$core" "$core" "$here/games/Frame.${pair##*:}" 60 || echo "    THE RUN BROKE"
        for commit in flip copy; do
            play "look-$core-screen-$commit" "$core" "$here/games/Frame.${pair##*:}" 30 --screen --commit $commit ||
                echo "    A REFRESH SHOWED TWO PICTURES AND NOTHING COUNTED IT, or the run broke"
        done
    done
    ;;
ways)
    [ $# -eq 3 ] || { echo "sh race.sh ways CORE FILE" >&2; exit 2; }
    core=$2 game=$3
    ways=ways-$core-$(printf '%s' "$(basename "$game")" | tr -c 'A-Za-z0-9._-' _)
    fast
    play "$ways-flip-last" "$core" "$game" 300 --commit flip --decide last
    play "$ways-flip-8" "$core" "$game" 300 --commit flip --decide 8
    play "$ways-flip-soon" "$core" "$game" 300 --commit flip --decide soon
    play "$ways-copy-8" "$core" "$game" 300 --commit copy --decide 8
    ;;
game | busy)
    [ $# -ge 3 ] || { echo "sh race.sh $1 CORE FILE [MINUTES [core-race options]]" >&2; exit 2; }
    kind=$1 core=$2 game=$3 minutes=${4:-10}
    shift 3
    [ $# -eq 0 ] || shift
    name=$kind-$core-$(printf '%s' "$(basename "$game") $*" | tr -c 'A-Za-z0-9._-' _)
    fast
    if [ "$kind" = busy ]; then
        play "$name" "$core" "$game" 180 --busy 4
    else
        play "$name" "$core" "$game" $((minutes * 60)) "$@"
    fi
    ;;
report)
    for text in "$out"/*.txt; do
        [ -f "$text" ] || continue
        basename "$text" .txt
        sed 's/^/    /' "$text"
    done
    ;;
*)
    sed -n '3,23p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
