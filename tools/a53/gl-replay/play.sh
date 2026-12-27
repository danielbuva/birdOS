#!/bin/bash
# On B or C, detached: (setsid bash /run/bird-lab/games23/play.sh XY N64 "Part of the file name" >/run/bird-lab/games23/play-XY.log 2>&1 </dev/null &). In memory only but for the recording and the results; takes every mount back at the end.
# LABEL SYSTEM NAME [PICTURES]: records the graphics calls of that game's start once (2500 pictures), then plays them through the installed driver and the one in new/: every picture has to be the same.
# The recording holds parts of the game: it stays on the unit and is deleted at the end, KEEP=1 keeps it. The last RESULT line says PASSED, DIFFERENT or INCOMPLETE.
[ $# -ge 3 ] || { echo 'play.sh LABEL SYSTEM NAME [PICTURES]'; exit 2; }; T=$1 PICTURES=${4:-2500}; H=/run/bird-lab/games23; cd $H || exit 1; mounts= keeper=
[ -s new/panfrost_dri.so ] && [ -s soft/swrast_dri.so ] || { echo "new/ or soft/ is empty"; exit 1; }
[ ! -e /run/bird-shadow ] || { echo "/run/bird-shadow is still there"; exit 1; }
D=/usr/lib/dri/panfrost_dri.so; mkdir -p was; cp -L $D was/panfrost_dri.so; sha256sum was/panfrost_dri.so new/panfrost_dri.so; ! cmp -s was/panfrost_dri.so new/panfrost_dri.so || { echo "both drivers are the same file"; exit 1; }
K=/storage/a53s/out/play; [ -d /storage/a53s ] || K=/storage/play-out; mkdir -p $K
B=/storage/bird-data; free=$(df -m $B | awk 'END {print $(NF-2)}'); [ "$free" -gt 3000 ] || { echo "less than 3 GB free on $B: $free"; exit 1; }; mkdir -p $B/a53s; export TRACE=$B/a53s/$T.trace
back() { trap - EXIT TERM INT HUP; pidof retroarch ppsspp >/dev/null && sleep 20
    for m in /usr/lib/libEGL.so.1 /usr/lib/libGLESv2.so.2; do m=$(realpath $m); while grep -q " $m " /proc/self/mountinfo; do umount $m || break; done; done
    [ ! -e /run/bird-shadow ] || bash shadow.sh off | tail -3; [ -n "$(grep bird-shadow /proc/self/mountinfo)" ] || rm -rf /run/bird-shadow; grep -c games23 /proc/self/mountinfo
    [ -n "$KEEP" ] || rm -f "$TRACE" "$TRACE.live"; cp play-$T.log $K/ 2>/dev/null; sync -f $K; echo "battery $(cat /sys/class/power_supply/battery/capacity)%, end $(date -u +%T)"; }
trap back EXIT TERM INT HUP
g=; for f in /storage/roms/$2/*"$3"*; do case $f in *.txt|*.xml|*.srm|*.bin|*.png|*.jpg) continue;; esac; [ -f "$f" ] && { g="$T=$2/${f##*/}"; break; }; done; [ -n "$g" ] || { echo "not here: $2 $3"; exit 1; }; echo "$g"
if [ ! -s "$TRACE" ] || [ ! -s "$TRACE.live" ]; then bash shadow.sh on | wc -l; bash quiet.sh python3 -B record.py starts.jsonl $PICTURES "$g"; pidof retroarch ppsspp >/dev/null && sleep 20; bash shadow.sh off | tail -3; [ -n "$(grep bird-shadow /proc/self/mountinfo)" ] || rm -rf /run/bird-shadow; fi
[ -s "$TRACE.live" ] || { echo "RESULT $T INCOMPLETE, nothing recorded"; exit 1; }
c=/sys/devices/system/cpu/cpufreq/policy0/scaling_governor; w=$(cat $c); echo performance >$c; python3 -B play.py "$TRACE" $K OLD=$H/was NEW=$H/new SOFT=$H/soft; r=$?; echo "$w" >$c; exit $r
