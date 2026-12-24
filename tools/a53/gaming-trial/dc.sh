#!/bin/bash
# On the unit, detached, lab.sh on. CORE.so|shipped LABEL STEP...   One Dreamcast game from power-on by the game's own clock (steps: n64cmp.py), so every
# core gets the same presses at the same game moments. ROM=file puts another game over CrazyTaxi.chd for this launch. A log build leaves ahead-LABEL.txt.
cd /run/bird-lab; so=/usr/lib/libretro/flycast2021_libretro.so; core=$1; label=$2; shift 2; R=/storage/roms/DREAMCAST/CrazyTaxi.chd
: > env; echo run.so:/run/bird-lab/probe2.so > mode; rm -f ahead.txt
[ $core = shipped ] || mount --bind $core $so || exit
[ -z "$ROM" ] || mount --bind "$ROM" $R || exit
sync; python3 -c 'import os,sys; os.posix_fadvise(os.open(sys.argv[1], os.O_RDONLY), 0, 0, os.POSIX_FADV_DONTNEED)' "${ROM:-$R}"   # only the game out of memory
SRM=none timeout -s TERM -k 40 400 python3 -B n64cmp.py DC $label "$@" >> dc.jsonl 2>> dc.err || echo "failed: $label" >> dc.err
[ ! -e ahead.txt ] || mv ahead.txt ahead-$label.txt
for f in $so $R; do while mountpoint -q $f; do umount $f || sleep 1; done; done; : > mode
