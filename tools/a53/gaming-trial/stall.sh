#!/bin/bash
# On the unit, detached, lab.sh on. Soulcalibur from power-on, shipped: what stands still when the sound breaks. LABEL=cold|warm ...
# cold drops the page cache first, warm reads the whole disc image first. Results: snd-LABEL.*, slow-LABEL.txt, stall-LABEL.gz
cd /run/bird-lab; ROM=/storage/roms/DREAMCAST/Soulcalibur.chd; : > env
for x; do echo run.so:/run/bird-lab/slow.so > mode; rm -f slow.txt; sync
 case $x in st-cold*) echo 3 > /proc/sys/vm/drop_caches ;; *) cat $ROM > /dev/null ;; esac
 timeout -s TERM -k 40 200 python3 -B choppy.py DC2 $x power >> choppy.jsonl 2>> choppy.err & c=$!
 for i in $(seq 300); do p=$(pidof retroarch) && break; sleep .1; done; sleep 1; ./stall $(echo $p | cut -d' ' -f1) 62 | gzip -1 > stall-$x.gz
 wait $c; mv slow.txt slow-$x.txt; : > mode; echo "DONE $x" >> stall.done; done
