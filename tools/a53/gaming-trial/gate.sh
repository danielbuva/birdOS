#!/bin/bash
# On the unit, lab.sh on. gate.sh DRIVER|shipped LABEL PERIOD COMMAND...   gate.py with another Mesa driver laid over the installed one for this run only: fix/DRIVER.so for 64 bits
# and, where the system has a 32-bit driver, fix/DRIVER-32.so for that.
cd /run/bird-lab || exit; v=$1 l=$2 t=$3; shift 3; on=
off() { for f in $on; do n=0; while mountpoint -q $f && [ $n -lt 20 ]; do umount $f 2>/dev/null || sleep .5; n=$((n+1)); done; mountpoint -q $f && echo "still on: $f" >> gate.err; done; }
trap off EXIT
if [ "$v" != shipped ]; then for f in /usr/lib/dri/{panfrost,sun4i-drm}_dri.so /usr/lib32/dri/{panfrost,sun4i-drm}_dri.so; do
 [ -e $f ] || continue; case $f in /usr/lib32/*) s=fix/$v-32.so ;; *) s=fix/$v.so ;; esac; [ -s $s ] || { echo "no $s" >> gate.err; exit 1; }; mount --bind $s $f && on="$on $f" || exit 1; done; fi
python3 -B gate.py $l $t "$@" 2>> gate.err
