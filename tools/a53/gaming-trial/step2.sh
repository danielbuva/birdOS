#!/bin/bash
# On the unit, detached. What is left of the N64 and Dreamcast trial, in order, results in s2/. Needs lab.sh on and one saved position per game.
# arm: shipped | range | both | wait (Dreamcast), shipped | main | repeat (N64), shipped | new (driver and RetroArch, for the controls)
cd /run/bird-lab; mkdir -p s2; rm -f stop; C=/storage/.config/retroarch/config/Flycast; N=/usr/lib/libretro/mupen64plus_next_libretro.so F=/usr/lib/libretro/flycast2021_libretro.so
off() { for so in $N $F; do while mountpoint -q $so; do umount $so || sleep 1; done; done; : > env; : > mode; rm -f $C/CrazyTaxi.opt $C/Soulcalibur.opt; sed -i '/^flycast2021_wait_for_render/d' $C/Flycast.opt; }
drv() { echo 'export LIBGL_DRIVERS_PATH=/run/bird-lab/fix/drv3' > env; }
on() { off; case $1 in
  shipped) ;;
  range) mount --bind fix/flycast2021_libretro.so $F ;; both) mount --bind fix/wait/flycast2021_libretro.so $F ;;
  wait) for g in CrazyTaxi Soulcalibur; do sed 's/^\(flycast2021_synchronous_rendering = \).*/\1"enabled"/' $C/Flycast.opt > $C/$g.opt; done; grep -q '^flycast2021_synchronous_rendering = "enabled"' $C/CrazyTaxi.opt || return 1 ;;
  nothr) sed 's/^\(flycast2021_threaded_rendering = \).*/\1"disabled"/' $C/Flycast.opt > $C/Soulcalibur.opt; grep -q '^flycast2021_threaded_rendering = "disabled"' $C/Soulcalibur.opt || return 1 ;;
  ext) drv; echo 'export MESA_EXTENSION_OVERRIDE="-GL_OES_copy_image -GL_EXT_copy_image -GL_NV_copy_image -GL_ARB_copy_image"' >> env ;;
  extship) echo 'export MESA_EXTENSION_OVERRIDE="-GL_OES_copy_image -GL_EXT_copy_image -GL_NV_copy_image -GL_ARB_copy_image"' > env ;;
  main) drv; echo 'export BIN=/run/bird-lab/fix/ra0/retroarch' >> env; mount --bind fix/mupen64plus_next_libretro.so $N ;;
  repeat) drv; echo 'export BIN=/run/bird-lab/fix/ra/retroarch' >> env; mount --bind fix/repeat/mupen64plus_next_libretro.so $N ;;
  drv) drv ;;
  new) drv; echo 'export BIN=/run/bird-lab/fix/ra/retroarch' >> env ;; esac; }
go() { [ ! -e stop ] || exit; f=$1; shift; timeout -s TERM -k 40 400 python3 -B "$@" >> s2/$f.jsonl 2>> s2/$f.err || echo "failed: $*" >> s2/$f.err; }
RP=run.so:/run/bird-lab/probe2.so
prep() { on shipped; ls /storage/bird-data/States/*_p2_s1/$2/*.state.auto >/dev/null 2>&1 || PREP=${3:-15,0} timeout -s TERM -k 40 200 python3 -B pace2.py $1 1 prep >> s2/prep.jsonl 2>> s2/prep.err; off; }
snd() { on $2 && { echo $RP > mode; go sound sound.py $1 $2 ${3:-10}; }; off; }
sv() { for x in $2; do n=$((n+1)); on ${x%:*}; go $3 save4.py $1 ${x%:*}$n ${x#*:}; off; done; }
px() { for l in $2; do on ${l#*:}; go pix pix.py $1 ${l%:*}; off; done; }
chop() { [ ! -e stop ] || exit; on $2 && { [ -n "$NOHELP" ] || echo ${PAIRS:+$RP}${PAIRS:-run.so} | sed "s/probe2.so[0-9]*/probe2.so/" > mode; timeout -s TERM -k 40 200 python3 -B choppy.py $1 $3 $4 >> choppy.jsonl 2>> choppy.err; }; off; }
for part; do case $part in
chop3) chop DC2 shipped sc-28b fix; chop DC2 range scrange-28b fix; chop DC2 both scboth-28b fix; chop DC2 shipped sc-28c fix ;;
xr) ONE=1 chop N64 repeat smfix-xr-$V fix ;;
ext) for g in N642 N64; do for l in main ext; do on $l; echo run.so > mode; go ext speed.py $g $l; echo glprof.so > mode; rm -f gl.txt; go extgl speed.py $g $l-gl; { echo "== $g $l"; tail -n 60 gl.txt; } >> s2/extgl.txt; off; done; done; on extship; echo run.so > mode; go ext speed.py N642 extship; off ;;
chop1) NOHELP=1 chop DC2 shipped sc-on-bare-28 power; chop DC2 shipped sc-on-28 power; chop DC2 nothr sc-on-nothr-28 power; chop DC2 shipped sc-28 fix; chop N64 shipped sm-28 fix; chop GB shipped gb-28 fix; chop DC shipped ct-28 fix
 chop N64 repeat smfix-28 fix; chop DC2 range scrange-28 fix; chop DC2 both scboth-28 fix ;;
chop2) sh /storage/pw/pipewire-trial.sh on; sleep 8; chop DC2 shipped sc-on-16 power; chop DC2 shipped sc-16 fix; chop N64 shipped sm-16 fix; chop GB shipped gb-16 fix; chop DC shipped ct-16 fix; chop N64 repeat smfix-16 fix; chop DC2 range scrange-16 fix; chop DC2 both scboth-16 fix; sh /storage/pw/pipewire-trial.sh off ;;
prep) prep N64 N64/SuperMario64.z64; prep N643 N64/MarioKart64.z64; prep N642 N64/FZeroX.z64; prep DC2 DREAMCAST/Soulcalibur.chd; prep DC DREAMCAST/CrazyTaxi.chd; prep PS PS/VagrantStory.chd; prep GBA GBA/VRally3.gba ;;
n64snd) export PAIRS=10; for g in N642:fz N643:mk; do chop ${g%:*} shipped ${g#*:}-28 fix; chop ${g%:*} repeat ${g#*:}fix-28 fix; done; unset PAIRS ;;
power) gv=/sys/devices/system/cpu/cpufreq/policy0/scaling_governor; for l in shipped repeat; do on $l; echo run.so > mode; rm -f /storage/bird-data/States/mupen64plus_next_p2_s1/N64/SuperMario64.z64/*.auto speed.txt; echo performance > $gv
  python3 -B drive.py launch:N64/SuperMario64.z64 w:1; { echo "== $l"; ANY=1 XDG_RUNTIME_DIR=/var/run/0-runtime-dir ./dry-sound --presses 0 --settle 0 --listen 60; cat speed.txt; grep -h 'Sample rate' /storage/bird-data/Bird/log/stock-root-content-latest.log; sha256sum /proc/$(pidof retroarch | cut -d' ' -f1)/exe; } >> s2/power.txt 2>&1
  python3 -B drive.py shot:power-$l leave w:3; off; echo ondemand > $gv; done ;;
scpix) px DC2 "old:shipped new:drv" ;;
fz2) export PAIRS=10; chop N642 repeat fzfix-28 fix; unset PAIRS ;;
proof) bash n64-proof.sh ;;
act) on repeat; go act act.py N643 repeat; off ;;
n64save) n=0; sv N64 "repeat:save shipped:load shipped:save repeat:load" n64save ;;
lat) for l in repeat main main repeat; do on $l; echo probe2.so > mode; timeout -s TERM -k 40 200 python3 -B pace2.py N64 10 f1416 | sed "s/\"mode\": \"f1416\"/\"mode\": \"$l\"/" >> s2/lat.jsonl 2>> s2/lat.err; off; done ;;
ctl) for g in PS:vs GBA:vr; do chop ${g%:*} shipped ${g#*:}-28 fix; chop ${g%:*} new ${g#*:}new-28 fix; done; for g in PS GBA; do px $g "shipped1:shipped shipped2:shipped new:new"; done; px DC2 "shipped1:shipped shipped2:shipped drv:drv" ;;
ct) for l in shipped range both both range shipped; do snd DC $l; done ;;
sc) for l in shipped range both; do snd DC2 $l; done ;;
dcsave) for g in DC2 DC; do n=0; sv $g "$WIN:save shipped:load shipped:save $WIN:load" dcsave; px $g "shipped1:shipped shipped2:shipped $WIN:$WIN"; done ;;
esac; echo "DONE $part" >> s2/done; done
