#!/bin/bash
# On the unit, detached. CORE.so|shipped ARGS of midsave.py...
cd /run/bird-lab; so=/usr/lib/libretro/flycast2021_libretro.so; c=$1; shift; echo run.so > mode; : > env; [ $c = shipped ] || mount --bind $c $so || exit
timeout -s TERM -k 40 240 python3 -B midsave.py "$@" >> midsave.jsonl 2>> midsave.err || echo "failed: $c $*" >> midsave.err
while mountpoint -q $so; do umount $so || sleep 1; done; : > mode
