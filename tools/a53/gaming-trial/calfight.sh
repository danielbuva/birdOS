#!/bin/bash
# On the unit, lab.sh and shadow.sh on. calfight.sh fixture|left LABEL STEP...   Soulcalibur with the installed core from the saved fight (fixture, with its memory cards) or from the
# position the last run left. Steps: n64cmp.py. The position it leaves stays for the next run.
cd /run/bird-lab; w=$1 l=$2; shift 2; grep -q "bird-shadow.*States" /proc/self/mountinfo || exit; : > env; echo run.so:/run/bird-lab/probe2.so > mode; d=/storage/bird-data/States/flycast2021_p2_s1/DREAMCAST/Soulcalibur.chd
if [ $w = fixture ]; then mkdir -p $d; cp fixture-DREAMCASTSoulcalibur $d/Soulcalibur.state.auto; for f in vmu0/*; do cat $f > /storage/roms/bios/dc/${f##*/}; done; fi
RESUME=1 SRM=none timeout -s TERM -k 40 450 python3 -B n64cmp.py DC2 $l "$@" >> dc.jsonl 2>> dc.err || echo "failed: $l" >> dc.err; : > mode
