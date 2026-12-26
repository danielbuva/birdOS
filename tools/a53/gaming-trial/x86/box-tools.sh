#!/bin/bash
# On the unit, under quiet.sh. box-tools.sh OUT   Three x86 programs that come with PortMaster, through old and new Box86 and Box64 by turns: time, and the same bytes.
cd /run/bird-lab; O=$1; P=/storage/roms/Ports/PortMaster; T=/run/bird-lab/bt; mkdir -p $T; c=/sys/devices/system/cpu/cpufreq/policy0; echo performance > $c/scaling_governor
cat /usr/lib/libLLVM*.so* /usr/lib/libmali* /usr/lib/lib[a-f]*.so.* 2>/dev/null | head -c 40000000 > $T/a; { head -c 9000000 $T/a; echo changed; tail -c +12000000 $T/a | head -c 20000000; } > $T/b; ls -l $T | tail -2
run() { local n=$1 a=$2; shift 2; s=$( { TIMEFORMAT='%R %U %S'; time "$@" > $T/log 2>&1; } 2>&1 ); echo "$n $a exit $? s $s"; }
for r in 1 2 3; do for a in old new new old; do export BOX64_LOG=0 BOX86_LOG=0
  rm -f $T/x.7z $T/d; run 7z-pack $a ./box86-$a $P/7zzs.x86_64 a -mx3 -mmt1 -mtm- -mtc- -mta- $T/x.7z $T/b; echo "sum $(sha256sum < $T/x.7z | cut -c1-12) $(grep -c 'Everything is Ok' $T/log)"
  rm -rf $T/o; run 7z-unpack $a ./box86-$a $P/7zzs.x86_64 x -mmt1 -o$T/o $T/x.7z; echo "whole $(cmp $T/o/b $T/b && echo yes)"
  run xdelta-pack $a ./box64-$a $P/xdelta3.x86_64 -e -f -s $T/a $T/b $T/d; echo "sum $(sha256sum < $T/d | cut -c1-12)"
  run xdelta-unpack $a ./box64-$a $P/xdelta3.x86_64 -d -f -s $T/a $T/d $T/e; echo "whole $(cmp $T/e $T/b && echo yes)"
  if [ $r = 1 ]; then run 7z-bench $a ./box86-$a $P/7zzs.x86_64 b 1 -mmt1 -md20; grep -E "^(Avr|Tot)" $T/log; run inno $a ./box64-$a $P/innoextract.x86_64 --version; head -2 $T/log; fi
  t=$(cat /sys/class/thermal/thermal_zone0/temp); echo "heat $t"; done; done > $O 2>&1; rm -rf $T
