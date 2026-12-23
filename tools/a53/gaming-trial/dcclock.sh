#!/bin/bash
# On the unit, detached, lab.sh and shadow.sh on. CORE.so|shipped DC|DC2 CLOCK LABEL STEP...   A Dreamcast game with the console's processor clock (flycast2021_sh4clock) at CLOCK.
# DC: CrazyTaxi, or ROM=file over it, from power-on. DC2: Soulcalibur from the saved fight, with the memory cards that belong to it. Afterwards the option file is as before.
cd /run/bird-lab; so=/usr/lib/libretro/flycast2021_libretro.so; core=$1 game=$2 clock=$3 label=$4; shift 4; R=/storage/roms/DREAMCAST/CrazyTaxi.chd; O=/storage/.config/retroarch/config/Flycast/Flycast.opt; k=flycast2021_sh4clock
grep -q "bird-shadow.*retroarch" /proc/self/mountinfo || exit; cp -p $O opt.before; : > env; echo run.so:/run/bird-lab/probe2.so > mode; rm -f ahead.txt
sed -i "/^$k = /d" $O; echo "$k = \"$clock\"" >> $O
[ $core = shipped ] || mount --bind $core $so || exit
[ -z "$ROM" ] || mount --bind "$ROM" $R || exit
if [ $game = DC2 ]; then export RESUME=1; d=/storage/bird-data/States/flycast2021_p2_s1/DREAMCAST/Soulcalibur.chd; mkdir -p $d; cp fixture-DREAMCASTSoulcalibur $d/Soulcalibur.state.auto; for f in vmu0/*; do cat $f > /storage/roms/bios/dc/${f##*/}; done; fi
SRM=none timeout -s TERM -k 40 300 python3 -B n64cmp.py $game $label "$@" >> dc.jsonl 2>> dc.err || echo "failed: $label" >> dc.err
echo "$label $(grep "^$k" $O)" >> clock.txt   # RetroArch writes the file on leaving: the value it used
for f in $so $R; do while mountpoint -q $f; do umount $f || sleep 1; done; done; cat opt.before > $O; : > mode
