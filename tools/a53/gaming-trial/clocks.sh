#!/bin/bash
# On B, detached. G3 in one matched scene: the state is loaded again before each speed. PSP and DS start afresh instead.
cd /run/bird-lab; : > mode; : > env; export MATCH=1 CLOCKS="1416 1200 1008 936 936 1008 1200 1416"
for x in GB:GB/KirbysDreamLand.gb GBA:GBA/VRally3.gba SNES:SNES/YoshisIsland.sfc MD:MD/BatmanRobin.md PS1:PS/VagrantStory.chd N64:N64/SuperMario64.z64 DC:DREAMCAST/CrazyTaxi.chd DCb:DREAMCAST/Soulcalibur.chd; do
 [ -e stop ] && break; python3 -B scene2.py ${x%%:*} 1 ${x#*:} 6 12 > one.json 2>> g3.err && cat one.json >> g3.jsonl || echo "FAILED $x" >> g3.err; rm -f one.json; sleep 3
done; unset MATCH
for x in PSP:PSP/WipeoutPulse.cso DS:NDS/MarioKartDS.nds; do for c in 1416 1200 1008 936; do
 [ -e stop ] && break 2; CLOCKS=$c python3 -B scene2.py ${x%%:*} 1 ${x#*:} 60 20 > one.json 2>> g3.err && cat one.json >> g3.jsonl || echo "FAILED $x $c" >> g3.err; rm -f one.json; sleep 3
done; done; echo DONE >> g3.jsonl
