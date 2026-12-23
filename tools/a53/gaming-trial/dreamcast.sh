#!/bin/bash
# On B, detached. Timed game pictures, sound, and exact pictures for the finished fixes.
# shipped | range (vertex range only) | wait (installed core, its old option on) | both (new core, saved options untouched)
# new (GPU copy) | drv2 (GPU copy + read-back driver)
cd /run/bird-lab; rm -f stop; O=/storage/.config/retroarch/config
F=flycast2021_libretro.so M=mupen64plus_next_libretro.so
on() { : > env; a=(); so=/usr/lib/libretro/$2; s=
  case $1 in range) s=fix/$2 ;; both) s=fix/wait/$2 ;; new|drv2) s=fix/$2 ;; wait) a=(flycast2021_synchronous_rendering=enabled) ;; esac
  case $1 in drv2) echo 'export LIBGL_DRIVERS_PATH=/run/bird-lab/fix/drv2' > env ;; esac
  [ -z "$s" ] || mount --bind /run/bird-lab/$s $so; }
off() { while mountpoint -q $so; do umount $so || sleep 1; done; : > env; : > mode; }
t() { g=$1 c=$2; shift 2; for l; do [ -e stop ] && return; [ ! -e hook.sh ] || { mv hook.sh hook.run; bash hook.run; rm -f hook.run; }; on $l $c || return; echo probe2.so > mode; sed -i '/^flycast2021_wait_for_render/d' $O/Flycast/Flycast.opt; h=$(cat $O/*/*.opt | sha256sum)
  for k in 1 2; do timeout -s TERM -k 40 240 python3 -B opt.py $g $l "${a[@]}" > one.jsonl 2>> fix4b.err && break; done
  cat one.jsonl >> fix4b.jsonl; rm -f one.jsonl; off; [ "$h" = "$(cat $O/*/*.opt | sha256sum)" ] || echo "OPTIONS CHANGED $g $l" >> fix4b.err; done; }
s() { L=$1 r=$2 c=$3; shift 3; for l; do [ -e stop ] && return; [ $l = wait ] && continue; on $l $c || return; : > mode
  CLOCKS="1416 1416" timeout -s TERM -k 40 500 python3 -B scene2.py $L-$l 1 $r 12 20 > one.json 2>> fix4b.err && cat one.json >> sound4b.jsonl; rm -f one.json; off; done; }
x() { g=$1 c=$2; shift 2; for l; do [ -e stop ] && return; case $l in shipped?) w=shipped ;; *) w=$l ;; esac; on $w $c || return; : > mode
  timeout -s TERM -k 40 400 python3 -B pix.py $g $l "${a[@]}" >> pix4b.jsonl 2>> fix4b.err; off; done; }
v() { g=$1 c=$2; shift 2; for l; do [ -e stop ] && return; on ${l%%:*} $c || return; : > mode; timeout -s TERM -k 40 200 python3 -B save4.py $g ${l%%:*}$n ${l#*:} >> save4b.jsonl 2>> fix4b.err; off; done; }
t DC2 $F shipped range wait both both wait range shipped shipped wait both range range both wait shipped
t DC $F shipped both both shipped shipped both
echo TIMED >> fix4b.jsonl
s DC2 DREAMCAST/Soulcalibur.chd $F shipped both; s DC DREAMCAST/CrazyTaxi.chd $F shipped both
x DC2 $F shipped1 shipped2 both; x DC $F shipped1 shipped2 both
for y in "DC2 $F both" "DC $F both"; do set -- $y
 n=1; v $1 $2 $3:save $3:load; n=2; v $1 $2 shipped:save $3:load; n=3; v $1 $2 $3:save shipped:load; done
echo DONE >> fix4b.jsonl
