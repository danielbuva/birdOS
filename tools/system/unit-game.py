#!/usr/bin/env python3
"""Start a game on a development unit the way the menu does, leave it the way
the exit control does, and time both.

unit-game.py CORE FILE [-n RUNS] [--play SECONDS]

CORE is a libretro core's short name such as gambatte, FILE a path on the
unit. Select the unit as for bird-usb.sh (BIRD_USB_SLOT, BIRD_USB_HOME).
The unit must be at the menu. RetroArch gets TERM, never KILL. The game's own
saves are written as in ordinary play, so use a test game.
"""
from pathlib import Path
import argparse
import shlex
import subprocess
import sys

USB = Path(__file__).resolve().parents[2]/"bird-usb.sh"
UNIT = r'''
P=/run/bird; L=/storage/bird-data/Bird/log/stock-root-content-latest.log
up() { cut -d' ' -f1 /proc/uptime; }
unsaved() { for x in $P/unsaved-*; do [ -e "$x" ] && return 0; done; return 1; }
[ -e "$FILE" ] || { echo "no such file: $FILE"; exit 1; }
[ -e $P/application-contract-ready ] || { echo 'not ready for games yet'; exit 1; }
[ -z "$(pidof retroarch)" ] || { echo 'a game is already running'; exit 1; }
k=0
while [ $k -lt $RUNS ]; do
    k=$((k + 1))
    printf '1\n%s_libretro.so\nTest\n%s\n' "$CORE" "$FILE" >$P/req.tmp && mv $P/req.tmp $P/bird-launch-request
    printf '10\n' >$P/act.tmp && mv $P/act.tmp $P/bird-launch-action
    E=$(cat $P/initramfs-launcher.pid 2>/dev/null)
    t0=$(up)
    # The menu that starts before the system hands over on TERM. The later one is restarted.
    if [ -n "$E" ] && kill -0 "$E" 2>/dev/null; then kill -TERM "$E"; else systemctl restart essway; fi
    i=0; until grep -q RUNNING /proc/asound/card*/pcm0p/sub0/status 2>/dev/null && RA=$(pidof retroarch); do
        i=$((i + 1)); [ $i -lt 1500 ] || { echo 'no sound from the game'; tail -8 $L; exit 1; }; sleep .02
    done
    t1=$(up); sleep $PLAY
    [ -d /proc/$RA ] || { echo 'the game ended by itself'; tail -8 $L; exit 1; }
    t2=$(up); kill -TERM $RA; menu=; gone=; i=0
    while :; do
        [ -n "$menu" ] || ! pgrep -f bird/bird-launcher >/dev/null || menu=$(up)
        [ -n "$gone" ] || [ -d /proc/$RA ] || gone=$(up)
        [ -z "$menu" ] || [ -z "$gone" ] || unsaved || break
        i=$((i + 1)); [ $i -lt 1500 ] || { echo 'no return to the menu'; tail -8 $L; exit 1; }; sleep .01
    done
    awk "BEGIN{printf \"start to sound %.2f s, exit to menu process %.2f s, game gone %.2f s, saved %.2f s\n\",$t1-$t0,$menu-$t2,$gone-$t2,$(up)-$t2}"
    sleep 2
done
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("core")
    parser.add_argument("file")
    parser.add_argument("-n", type=int, default=1)
    parser.add_argument("--play", type=int, default=8)
    a = parser.parse_args()
    if not a.core.replace("_", "").replace("-", "").isalnum() or "\n" in a.file or a.n < 1 or a.play < 1:
        parser.error("bad core, file, runs or seconds")
    head = f"CORE={a.core}; FILE={shlex.quote(a.file)}; RUNS={a.n}; PLAY={a.play}\n"
    sys.exit(subprocess.run([str(USB), "ssh", "sh -s"], input=(head + UNIT).encode()).returncode)


if __name__ == "__main__":
    main()
