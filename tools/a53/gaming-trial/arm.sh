#!/bin/bash
# On the unit, after many-arms.sh, no game open. arm.sh on ARM SYSTEM | off   Lays arms/ARM over the installed build and leaves it there, for driving a game by hand (drive.py). off takes it away.
# saves: what the memory copy of the PSP's own saves holds, name, size and sum, and whatever a cut-off save would have left.
cd /run/bird-lab || exit; D=/storage/roms/PSP/PSP/SAVEDATA
grep -q "bird-shadow.* /storage/roms/PSP/PSP " /proc/self/mountinfo || { echo "the card is not covered"; exit 1; }
case ${1:-} in
on) [ ! -s arm.on ] || { echo "$(wc -l < arm.on) things are laid over already: arm.sh off"; exit 1; }; [ -e arms/$2/binds ] || { echo "no arm $2"; exit 1; }
    while read -r s a b; do [ "$s" = "$3" ] || continue; [ "${a#/}" != "$a" ] || a=$PWD/$a; mount --bind "$a" "$b" || { bash "$0" off; exit 1; }; echo "$b" >> arm.on; done < arms/$2/binds; cat arm.on ;;
off) ! pidof psp-orig ppsspp-202 retroarch >/dev/null || { echo "a game is open: leave it first"; exit 1; }
    [ ! -e arm.on ] || tac arm.on | while read -r b; do umount "$b" || echo "busy: $b"; done; rm -f arm.on; grep -c "bird-lab/arms\|/arms/" /proc/self/mountinfo ;;
saves) find $D -type f | sort | while read -r f; do echo "$(stat -c %s "$f") $(sha256sum < "$f" | cut -c1-12) ${f#$D/}"; done; echo "left over: $(find $D -name '.bird-save-*' | wc -l)" ;;
esac
