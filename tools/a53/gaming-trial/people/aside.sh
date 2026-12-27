#!/bin/bash
# On the unit, at the menu, after shadow.sh on.   aside.sh on | off
# A second player's folders, Recent, Favorites, the switches in Bird/state, kept songs and the menu's own lists lie outside what shadow.sh covers.
# on: a copy of Bird in memory over both of its paths (its big folders show through), one for the players' private folder, one for MEDIA, and rom.py's counting games
# (count/ZZTEST-count.*) beside the real ones in GB, SNES and GBA. NDS too, since DraStic saves there and shadow.sh leaves it open: the saves beside the games are copies, the games can't be written. PORT=FOLDER covers that one folder
# of ports/ the same way: files up to 4 MB are copies, larger ones can't be written. A restart undoes it all but empty folders, which "off" removes and which are listed in made.
# The names inside /run matter: bird-players finds a player's folders by "/Bird/players/" and "/bird-players/" in the mount's own path, and could not take them off otherwise.
S=/run/bird-shadow; B=$S/Bird; P=/storage/.config/bird-players; L=/run/bird-lab; C=/storage/bird-data/Bird; R=/run/bird-data
say() { echo "$*"; }; stop() { say "STOP: $*"; exit 1; }
quiet_now() { ! pidof retroarch ppsspp PPSSPPSDL drastic bird-players >/dev/null || stop "something is open"; ! ls -d /run/bird/unsaved-* /run/bird/saving-* >/dev/null 2>&1 || stop "a save is waiting"; }
sums() { (cd $1 && find . -type f -exec sha256sum {} + | sort -k2); }
folder() { [ -d "$1" ] && return; folder "${1%/*}"; mkdir "$1" && echo "$1" >> $S/made; }   # one the card lacks is written down, to be taken away again
menu() { systemctl restart essway; }
hold() { mount --bind "$1" "$2" && mount -o remount,bind,ro "$2" || stop "$1"; }   # the card's own file, and nothing can be written to it
over() { mount --bind "$1" "$2" && echo "$2" >> $S/over || stop "$2"; }
case ${1:-} in
on) grep -q "bird-shadow.* /storage/bird-data/Saves " /proc/self/mountinfo && grep -q "bird-shadow.* $R/Saves " /proc/self/mountinfo || stop "shadow.sh first"
    [ ! -e $B ] || stop "already on"; quiet_now
    [ ! -e $C/state/player ] && [ ! -e $C/players ] && [ ! -e /run/bird/player ] && [ ! -e $P ] || stop "this card has players of its own: leave them alone"
    ! grep "deleted $C/state\|$S/state" /proc/self/mountinfo || stop "another cover lies over Bird/state: take it off first"
    [ -s $C/state/save-profile ] || stop "Bird/state is not the card's own"   # without its lists the build falls back to its old save places
    : > $S/made; : > $S/over; sums $C/state > $S/lists; mkdir $B $S/apart $S/apart/bird-players $S/media $S/media/LISTEN
    for x in $C/* $C/.[!.]*; do n=${x##*/}
        case $n in state|library|dev) cp -a "$x" $B/ || stop "copy $n" ;; *) if [ -d "$x" ]; then mkdir "$B/$n" && mount --bind "$x" "$B/$n" || stop "$n"; elif [ -f "$x" ]; then cp -a "$x" $B/; fi ;; esac; done
    for d in $C $R/Bird; do mount --rbind $B $d && echo $d >> $S/over || stop "$d"; done
    folder $P; folder /storage/openbor/Saves; over $S/apart/bird-players $P
    # What bird-players makes when it is missing. The covered copies need them too.
    for d in $R/ROMS/savestates $R/ROMS/PSP/PSP/SAVEDATA $R/ROMS/bios/dc /storage/roms/savestates /storage/roms/PSP/PSP/SAVEDATA /storage/roms/bios/dc; do folder $d; done
    if [ -d /storage/media ]; then over $S/media /storage/media; fi
    for x in GB:gb SNES:sfc GBA:gba NDS:nds; do n=${x%:*}; f=$L/count/ZZTEST-count.${x#*:}; [ -d /storage/roms/$n ] || continue   # NDS: DraStic writes its saves beside the games
        d=$S/games/$n; mkdir -p $d; for g in /storage/roms/$n/*; do [ -f "$g" ] || continue
            case ${g,,} in *.dsv|*.sav|*.srm|*.dst|*.ds[0-9]) cp -p "$g" "$d/" || stop "copy $g" ;; *) : > "$d/${g##*/}"; hold "$g" "$d/${g##*/}" ;; esac; done; [ ! -f $f ] || cp $f $d/
        mount --rbind $d /storage/roms/$n && echo /storage/roms/$n >> $S/over || stop "$n"; done
    if [ -n "${PORT:-}" ]; then g=/storage/roms/ports/$PORT; [ -d "$g" ] || stop "no folder $g"
        g=$(cd "$g" && pwd -P)   # Ports or ports: umount only knows the spelling that the kernel shows
        d=$S/games/ports/$PORT; python3 - "$g" "$d" > $S/port-large <<'END' || stop "copy $PORT"
import os, shutil, sys
a, b = sys.argv[1:]; small = 0
for d, _, files in os.walk(a):
    t = os.path.join(b, os.path.relpath(d, a)); os.makedirs(t, exist_ok=True)
    for f in files:
        f, g = os.path.join(d, f), os.path.join(t, f); n = os.path.getsize(f)
        if n > 4 << 20: open(g, 'w').close(); print(os.path.relpath(f, a))
        else: small += n; small < 200 << 20 or sys.exit('more than 200 MB of small files'); shutil.copy2(f, g)
END
        while read -r x; do hold "$g/$x" "$d/$x"; done < $S/port-large
        mount --rbind "$d" "$g" && echo "$g" >> $S/over || stop "$PORT"; fi
    : > $B/aside-test; [ -e $C/aside-test ] && [ -e $R/Bird/aside-test ] || stop "Bird is not covered on both paths"; rm $B/aside-test
    menu; say "covered; folders made on the card: $(wc -l < $S/made)" ;;
off) [ -e $B ] || stop "not on"; quiet_now; rm -f /run/bird/game-switch /run/bird/game-menu /run/bird/song-kept /run/bird/film-* $C/state/player; bird-players enter || stop "bird-players enter"
    ! grep -E "/Bird/players/|/bird-players/" /proc/self/mountinfo || stop "a player's folders are still in place"
    for i in $(tac $S/over); do R1=-R; case $i in */media|*/bird-players) R1=; esac   # MEDIA is a mount of its own below ours, and -R would take both
        umount $R1 "$i" 2>/dev/null || umount $R1 -l "$i" || stop "busy: $i"; done
    grep " $S/" /proc/self/mountinfo | cut -d" " -f5 | tac | while read -r i; do i=$(printf "${i//%/%%}"); umount "$i" 2>/dev/null || umount -l "$i"; done   # \040 is a space; those inside the copies: bird-data's big folders and the games
    ! grep -E " ($S/|/storage/media .*bird-shadow)" /proc/self/mountinfo || stop "left over"
    tac $S/made | while read -r d; do [ ! -d "$d" ] || rmdir "$d" 2>/dev/null || say "not empty, stays: $d"; done
    sums $C/state | diff $S/lists - && say "the card's lists are as before" || stop "the card's lists changed"
    [ ! -e $C/players ] && [ ! -e $P ] || stop "a player's folder is on the card"
    mv $B $S/Bird-done && mv $S/apart $S/apart-done; menu; say "off. shadow.sh off next" ;;
*) sed -n 2p "$0" ;;
esac
