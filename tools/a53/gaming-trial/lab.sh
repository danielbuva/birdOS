#!/bin/bash
# On B, at the menu. lab.sh on | off | state   Puts wrap in front of RetroArch, in memory only, and takes everything back.
# The files of this folder and the trial builds (fix/) are copied to /run/bird-lab first. A restart undoes it all but the
# memory cards and states on the card.
L=/run/bird-lab; dc=/storage/roms/bios/dc; opt=/storage/.config/retroarch/config/Flycast/Flycast.opt
case ${1:-} in
on) cd $L || exit; ! mountpoint -q /usr/bin/retroarch || { echo "already on"; exit 1; }
    chmod 755 wrap; : > mode; : > env; touch retroarch; mount --bind /usr/bin/retroarch retroarch && mount --bind wrap /usr/bin/retroarch || exit
    [ -d vmu0 ] || { mkdir vmu0; cp $dc/vmu_save_?1.bin vmu0/; } ;;   # pull vmu0 to the host too, before the first Dreamcast run
off) cd /; [ ! -e $L/stop ] && touch $L/stop
    ! pidof retroarch >/dev/null || { echo "a game is open: leave it first"; exit 1; }
    for f in /usr/lib/libretro/*.so /usr/bin/retroarch /usr/config/drastic/drastic /usr/bin/ppsspp /flash/bird/bird-kiosk $L/retroarch; do
        while mountpoint -q "$f"; do umount "$f" || { echo "busy: $f"; exit 1; }; done; done
    for f in $L/vmu0/*.bin; do [ ! -e "$f" ] || cat "$f" > $dc/"${f##*/}"; done
    sed -i '/^flycast2021_wait_for_render/d' $opt; sync
    echo "restored; $L can be deleted once its results are on the host" ;;
esac
p=/sys/devices/system/cpu/cpufreq/policy0; g=/sys/class/devfreq/1800000.gpu
echo "cpu $(cat $p/scaling_governor $p/scaling_max_freq | tr '\n' ' ')(ondemand 1416000)  gpu $(cat $g/governor) (simple_ondemand)  tracing $(cat /sys/bus/platform/devices/1800000.gpu/profiling) (0)"
mount | grep "bird-lab\|on /usr/bin/retroarch\|on /usr/lib/libretro" || echo "nothing of ours mounted"; pidof bird-launcher >/dev/null && echo "menu runs"
