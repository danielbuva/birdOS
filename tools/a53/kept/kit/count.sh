#!/bin/bash
# On B, detached: (setsid bash /run/bird-lab/count.sh "DREAMCAST/A.chd" "DREAMCAST/B.chd" >/run/bird-lab/count.log 2>&1 &)
# In memory only; takes every mount and setting back at the end. Made after the optimizer's night.sh: it waits for the queue's
# current run, does its part and starts the queue again, so B never stands idle.
# Kept code, first look at real games (docs/KEPT_CODE.md): two sessions of each game's own opening, four minutes each, with a
# core that only counts. Bring back count.log, count.jsonl and count-*-[12].txt: they hold numbers only. The .keys files (one
# sum for each translated block, for comparing two sessions) are deleted here and never leave the handheld.
# Soulcalibur always; more games as arguments, paths under /storage/roms. SECONDS_EACH=240.
cd /run/bird-lab || exit 1; M=/run/bird-lab/s19; mounts=
[ ! -e /run/bird-shadow ] || { echo "/run/bird-shadow is still there"; exit 1; }
touch /tmp/a53q/stop; n=0; while pgrep -f a53q/queue.sh >/dev/null && [ $n -lt 360 ]; do sleep 5; n=$((n+1)); done
over() { mount --bind "$1" "$2" && mounts="$2 $mounts" || { echo "not over $2"; exit 1; }; }
back() { trap - EXIT TERM INT HUP; pidof retroarch >/dev/null && sleep 20; for m in $mounts; do umount "$m" || echo "still mounted: $m"; done; umount $M; bash shadow.sh off | tail -3
    rm -f /run/bird-lab/kept.env /run/bird-lab/count-*.keys /run/bird-lab/count-*.tmp
    echo "battery $(cat /sys/class/power_supply/*/capacity 2>/dev/null | head -1)%, end $(date -u +%T)"
    rm -f /tmp/a53q/stop; pgrep -f a53q/queue.sh >/dev/null || setsid nohup bash /tmp/a53q/queue.sh 8 </dev/null >/tmp/a53q/queue.log 2>&1 & }
trap back EXIT TERM INT HUP
mkdir -p $M; mount -o loop,ro /storage/a53s/SYSTEM19 $M || exit 1
bash shadow.sh on | wc -l
over $M/usr/bin/retroarch /usr/bin/retroarch; over $M/usr/lib/libretro /usr/lib/libretro
export CORE=flycast2021
g=("SC=DREAMCAST/Soulcalibur.chd"); n=0; for f in "$@"; do n=$((n+1)); g+=("DC$n=$f"); done
bash quiet.sh python3 -B count2.py count.jsonl 2 ${SECONDS_EACH:-240} "${g[@]}"
for f in count-*-[12].txt; do echo "== $f"; cat "$f"; done
echo "counting done $(date -u +%T)"
