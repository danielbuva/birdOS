#!/bin/sh
# Keeps finished but hidden features of build 20 on, on dani's own handhelds only.
# Not part of any build. Run on the handheld as root, for example over USB SSH:
#   sh extras.sh on menu switch song film   (name only what has passed its check)
#   sh extras.sh off
#   sh extras.sh status
# menu   = birdOS menu on the Menu button in games (GM1-GM13). Always on from build 21, this word does nothing there
# switch = Menu held + Select tapped goes to the game before (GS1-GS7)
# song   = Keep this song (KS4, KS5; needs menu)
# film   = "Last time" film after a week away (LT3, LT4, LT6)
#
# It uses a file build 20 already runs after each start, if it exists:
# /storage/.config/bird-screen-off-charge/activate.sh (bird-init.h).
# It waits for apps to be ready first, so a game opened in that first moment may
# start without them.
# Where the screen-off charging of bird-usb.sh lies there already (C), that file
# is kept as charging.sh, runs first at each start, and "off" puts it back.
#
# When to run it:
# - Only after the handheld's install checks: the first start is the signed build.
# - Before timed starts: "off", not the no-extras file, which still starts the
#   shell. Run "on" again afterwards.
# - It lies on /storage and stays through updates. Before the build after 20 goes
#   on, run "off", or check that the names here still mean the same there.
set -u
R=${EXTRAS_ROOT:-}   # for testing on a computer
HOOK=$R/storage/.config/bird-screen-off-charge/activate.sh
CHARGING=${HOOK%/*}/charging.sh
STATE=$R/storage/bird-data/Bird/state
MARK='# bird-extras'

ours() { grep -q "^$MARK" "$HOOK" 2>/dev/null; }
charging() { grep -q "^    printf 'bird screen-off charging: " "$1" 2>/dev/null; }
put_back() { if [ -e "$CHARGING" ]; then mv "$CHARGING" "$HOOK"; else rm -f "$HOOK"; fi; }
die() { echo "extras: $*" >&2; exit 1; }

case "${1:-}" in
on)
    shift
    [ $# -gt 0 ] || die "name what to turn on: menu switch song film"
    [ -d "$STATE" ] || die "no $STATE"
    [ ! -e "$HOOK" ] || ours || charging "$HOOK" || die "$HOOK is someone else's. Not touched."
    files= words=
    for f; do
        case $f in
        menu) files="$files /run/bird/game-menu" ;;
        switch) files="$files /run/bird/game-switch" ;;
        song) words="$words keep-song" ;;
        film) words="$words last-time" ;;
        *) die "unknown: $f" ;;
        esac
    done
    rm -f "$STATE/keep-song" "$STATE/last-time"
    for w in $words; do echo on > "$STATE/$w"; done
    if [ -n "$files" ]; then
        mkdir -p "${HOOK%/*}" "$R/run/bird"
        # A copy first, then the new file over the old: at no moment is there none.
        if charging "$HOOK"; then
            cp -p "$HOOK" "$CHARGING.new" && mv "$CHARGING.new" "$CHARGING" || die "no copy of $HOOK"
        fi
        {
            echo "$MARK: $*"
            echo '# busybox runs this already. Another shell or sleep would be read from the card'
            echo '# in the middle of the start.'
            echo 'done=0 bb=/usr/bin/busybox; [ -x $bb ] || bb='
            echo "[ ! -e '$CHARGING' ] || \$bb sh '$CHARGING' \"\$@\" || done=\$?"
            echo '[ "${1:-}" = activate ] || exit $done'
            echo "[ -e '$R/storage/bird-data/Bird/dev/no-extras' ] && exit \$done"
            echo '# Wait until apps are ready (at most a minute). Never fail a start.'
            echo "n=0; while [ ! -e '$R/run/bird/application-contract-ready' ]; do"
            echo '    n=$((n + 1)); [ "$n" -le 60 ] || exit $done; $bb sleep 1'
            echo 'done'
            for p in $files; do echo ": 2>/dev/null > '$R$p'"; done
            echo 'exit $done'
        } > "$HOOK.new" && mv "$HOOK.new" "$HOOK"
        for p in /run/bird/game-menu /run/bird/game-switch; do
            case " $files " in *" $p "*) : > "$R$p" ;; *) rm -f "$R$p" ;; esac
        done
    else
        ours && put_back
        rm -f "$R/run/bird/game-menu" "$R/run/bird/game-switch"
    fi
    sync
    echo "extras on: $*"
    ;;
off)
    ours && put_back
    rm -f "$STATE/keep-song" "$STATE/last-time" "$R/run/bird/game-menu" "$R/run/bird/game-switch"
    sync
    echo "extras off"
    ;;
status)
    if ours; then head -n1 "$HOOK"; elif [ -e "$HOOK" ]; then echo "hook: someone else's"; else echo "hook: none"; fi
    [ ! -e "$CHARGING" ] || echo "screen-off charging: kept, runs first"
    for p in "$R/run/bird/game-menu" "$R/run/bird/game-switch" "$STATE/keep-song" "$STATE/last-time"; do
        [ -e "$p" ] && echo "on: ${p##*/}"
    done
    exit 0
    ;;
*) die "usage: extras.sh on NAMES... | off | status" ;;
esac
