#!/bin/bash
# On B, detached. All output to the card, synced per line, with the unit's state every 5 s.
O=/storage/bird-ds; D=/tmp/bird-ds; mkdir -p $O; cd $D
B=/sys/class/power_supply/battery; U=/sys/class/power_supply/axp20x-usb
state() { while :; do echo "$(cut -d' ' -f1 /proc/uptime) soc=$(cat $B/capacity) mv=$(cat $B/voltage_now) $(cat $B/status) usb=$(cat $U/online) $(cat $U/voltage_now 2>/dev/null) mC=$(cat /sys/class/thermal/thermal_zone*/temp | tr '\n' ',') khz=$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq)" >> $O/state.log; sync $O/state.log
  for t in $(cat /sys/class/thermal/thermal_zone*/temp); do [ $t -lt 85000 ] || { echo "HOT, stopped" >> $O/bench.log; kill -TERM -$$; }; done; sleep 5; done; }
state & S=$!; trap 'kill $S; echo STOPPED >> $O/bench.log; sync; exit' TERM
line() { while IFS= read -r l; do printf '%s %s\n' "$(cut -d' ' -f1 /proc/uptime)" "$l" >> $O/bench.log; sync $O/bench.log; done; }
G=/sys/devices/system/cpu/cpufreq/policy0/scaling_governor; g=$(cat $G); echo performance > $G
for n in "$@"; do ROUNDS=3 sh ds-bench.sh "$n" 2>&1 | line; ROUNDS=3 sh ds-only.sh "$n" $D/dsperate-a53-noprofile 2>&1 | line; done
echo $g > $G; kill $S; echo DONE >> $O/bench.log; sync
