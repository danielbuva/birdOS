#!/bin/bash
# On the unit, before lab.sh on and after lab.sh off. on | off   Lays memory copies over the card's saves, positions, settings and logs,
# so a trial never writes to the card. off refuses while a game or a save is open, and lists every save and position that changed meanwhile:
# if a person played during the trial, that list holds their game. Copy it to the card before deleting the memory copies.
S=/run/bird-shadow; D="/storage/bird-data/States /storage/bird-data/Saves /storage/bird-data/Bird/log /storage/roms/bios/dc /storage/roms/PSP/PSP /storage/roms/savestates /storage/.config/retroarch /storage/.config/ppsspp /storage/.config/drastic /storage/.cache/mesa_shader_cache /storage/.cache/ParallelN64 /storage/roms/bios/Mupen64plus /storage/playlists/logs"
case ${1:-} in
on) [ ! -e $S ] || { echo "already on"; exit 1; }; mkdir $S; i=0
    for d in $D /run/bird-data/States /run/bird-data/Saves /run/bird-data/Bird/log; do [ -d "$d" ] || continue
        case $d in /run/bird-data/*) s=$S/$(grep -n "^/storage/bird-data/${d#/run/bird-data/}$" $S/list | cut -d: -f1) ;; *) i=$((i+1)); echo "$d" >> $S/list; s=$S/$i; cp -a "$d" $s || exit 1 ;; esac
        mount --bind $s "$d" || exit 1; done ;;
off) ! pidof retroarch bird-play ppsspp PPSSPPSDL drastic dsperate >/dev/null || { echo "a game is open"; exit 1; }; ! ls /run/bird/unsaved-* >/dev/null 2>&1 || { echo "a save is waiting"; exit 1; }
    for d in /run/bird-data/Bird/log /storage/bird-data/Bird/log; do ! mountpoint -q $d || umount $d 2>/dev/null || umount -l $d; done # a menu restarted meanwhile keeps logging to memory until the next start
    for d in /run/bird-data/Saves /run/bird-data/States $D; do ! mountpoint -q "$d" || umount "$d" || { echo "busy: $d"; exit 1; }; done; i=0; for d in $D; do i=$((i+1)); case $d in */States|*/Saves|*/dc|*/PSP) diff -rq "$d" $S/$i ;; esac; done; echo "unmounted; $S can be deleted once nothing above is a person's" ;;
esac
grep bird-shadow /proc/self/mountinfo | awk '{print $4, "->", $5}'
