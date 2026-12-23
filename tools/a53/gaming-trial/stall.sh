#!/bin/bash
# On the unit, detached, lab.sh on. Soulcalibur from power-on, shipped: what each thread did when the sound breaks. LABEL=cold|warm ...
# cold drops the page cache first, warm reads the whole disc image first. Results: snd-LABEL.*, slow-LABEL.txt, stall-LABEL.gz, threads-LABEL.txt
# FIX=core.so tries another core, HOW=fix starts from the saved fight, PIN=1-3 keeps the game to those cores.
# DISC=accurate turns the core's fast disc reads off (they are on in our settings and make every read end at once). DSP=on turns the sound DSP on.
O=/storage/.config/retroarch/config/Flycast/Flycast.opt; fast() { sed -i "s/^\(flycast2021_gdrom_fast_loading = \).*/\1\"$1\"/" $O; grep gdrom_fast $O >> disc.txt; }
[ "$DISC" != accurate ] || fast disabled
dsp() { grep -q enable_dsp $O || echo 'flycast2021_enable_dsp = "disabled"' >> $O; sed -i "s/^\(flycast2021_enable_dsp = \).*/\1\"$1\"/" $O; }
[ "$DSP" != on ] || dsp enabled
cd /run/bird-lab; ROM=/storage/roms/DREAMCAST/Soulcalibur.chd; : > env
for x; do echo run.so:/run/bird-lab/slow.so > mode; rm -f slow.txt ahead.txt; sync; case $x in st-cold*) echo 3 > /proc/sys/vm/drop_caches ;; *) cat $ROM > /dev/null ;; esac
 [ -z "$FIX" ] || mount --bind $FIX /usr/lib/libretro/flycast2021_libretro.so
 timeout -s TERM -k 40 200 python3 -B choppy.py DC2 $x ${HOW:-power} >> choppy.jsonl 2>> choppy.err & c=$!
 for i in $(seq 300); do p=$(pidof retroarch) && break; sleep .1; done; python3 -B threads.py ${TS:-60} threads-$x.txt $PIN & sleep 1; ./sched $(echo $p | cut -d' ' -f1) 62 | gzip -1 > stall-$x.gz
 wait $c; [ -z "$FIX" ] || umount /usr/lib/libretro/flycast2021_libretro.so; mv slow.txt slow-$x.txt; [ ! -e ahead.txt ] || mv ahead.txt ahead-$x.txt; : > mode; echo "DONE $x" >> stall.done; done
[ "$DISC" != accurate ] || fast enabled
[ "$DSP" != on ] || dsp disabled
