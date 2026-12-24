#!/bin/bash
# On the unit, lab.sh on. drv.sh DRIVER|shipped LABEL START SECONDS COMMAND...   One run with another Mesa driver laid over the installed one (fix/DRIVER.so), in memory and for this run only.
# START seconds after the game's process appears, thr.py measures SECONDS: each thread's share of a core, its waits, memory, and which driver file is loaded.
cd /run/bird-lab || exit; v=$1 l=$2 t=$3 s=$4; shift 4; D=/usr/lib/dri; on=
if [ "$v" != shipped ]; then [ -s fix/$v.so ] || exit; for f in $D/panfrost_dri.so $D/sun4i-drm_dri.so; do mount --bind fix/$v.so $f && on="$on $f" || exit; done; fi
off() { for f in $on; do n=0; while mountpoint -q $f && [ $n -lt 20 ]; do umount $f 2>/dev/null || sleep .5; n=$((n+1)); done; mountpoint -q $f && echo "still on: $f" >> thr-$l.err; done; }
trap off EXIT; python3 -B thr.py thr-$l.json $t $s 2>> thr-$l.err & "$@"; wait $!
