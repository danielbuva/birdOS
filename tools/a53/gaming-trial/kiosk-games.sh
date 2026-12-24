#!/bin/bash
# On the unit, detached. The volume bar with the kiosk under test, then DS and PSP through it: lead 0 against its default, first launch of each thrown away.
cd /run/bird-lab; : > mode; : > env; K=/run/bird-lab/fix/kiosk/bird-kiosk; T=/flash/bird/bird-kiosk
KIOSK=$K timeout -s TERM -k 60 900 python3 -B kiosk2.py kb.jsonl 0:0,3:0,12 4:0,3:0,12 bar 2> kb.err
mount --bind $K $T || exit
PRESS=544 timeout -s TERM -k 60 1500 python3 -B kgame.py kg2.jsonl DS 0 0 3 3 0 2> kg2.err
PRESS=304 timeout -s TERM -k 60 1500 python3 -B kgame.py kg3.jsonl PSP 0 0 3 3 0 2> kg3.err
while mountpoint -q $T; do umount $T || sleep 1; done; echo DONE > kg.done
