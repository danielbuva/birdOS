#!/bin/bash
# On B, detached, after the last test: bash /run/bird-lab/count/count.sh LABEL=SYSTEM/FILE ...   In memory only; takes every mount back at the end.
# Kept code, first look at real games (docs/KEPT_CODE.md), after keptcount's count.sh: two sessions of each game's own opening with a core that only counts.
# The count-*-[12].txt files hold numbers only. The .keys files (one sum for each translated block, to compare two sessions) are deleted here and never leave the handheld.
H=/run/bird-lab/count; cd $H || exit 1; M=$H/s19; mounts= keeper=
[ ! -e /run/bird-shadow ] || { echo "/run/bird-shadow is still there"; exit 1; }
over() { mount --bind "$1" "$2" && mounts="$2 $mounts" || { echo "not over $2"; exit 1; }; }
K=/storage/a53s/out; mkdir -p $K; copy() { cp -u count.log count.jsonl count-*-[12].txt $K/ 2>/dev/null; sync -f $K; }
back() { trap - EXIT TERM INT HUP; pidof retroarch >/dev/null && sleep 20; for m in $mounts; do umount "$m" || echo "still mounted: $m"; done; mountpoint -q $M && umount $M
    [ ! -e /run/bird-shadow ] || bash shadow.sh off | tail -3; [ -n "$(grep bird-shadow /proc/self/mountinfo)" ] || rm -rf /run/bird-shadow; echo "battery $(cat /sys/class/power_supply/*/capacity 2>/dev/null | head -1)%, end $(date -u +%T)"; kill $keeper 2>/dev/null; rm -f /run/bird-lab/kept.env count-*.keys count-*.tmp; copy; }
trap back EXIT TERM INT HUP; (while sleep 60; do copy; done) & keeper=$!
mkdir -p $M; mount -o loop,ro /storage/a53s/SYSTEM19 $M || exit 1
bash shadow.sh on | wc -l
over $M/usr/bin/retroarch /usr/bin/retroarch; over $M/usr/lib/libretro /usr/lib/libretro
export CORE=flycast2021; g=(); for f in "$@"; do [ -e "/storage/roms/${f#*=}" ] && g+=("$f") || echo "not here: $f"; done
bash quiet.sh python3 -B count2.py count.jsonl 2 ${SECONDS_EACH:-240} "${g[@]}"
for f in count-*-[12].txt; do echo "== $f"; cat "$f"; done
