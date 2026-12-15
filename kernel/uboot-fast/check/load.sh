#!/bin/sh
# Sustained memory, GPU and card load with data checks. Usage: load.sh SECONDS
# SD_RANGES is a list of OFFSET:BYTES on mmcblk0. Run as root on the device.
# Brings the parked CPUs up for the run and parks them again. Read-only.
cd "$(dirname "$0")" || exit 1
T=$1; G=$(echo /sys/class/devfreq/*.gpu); C=/sys/devices/system/cpu
P=$C/cpufreq/policy0
online=$(cat $C/online); gov=$(cat $G/governor); cgov=$(cat $P/scaling_governor)
rail=; for r in /sys/class/regulator/*; do [ "$(cat $r/name)" = vdd-gpu-sys ] && rail=$r/microvolts; done
restore() {
	kill $pids 2>/dev/null; echo "$gov" >$G/governor; echo "$cgov" >$P/scaling_governor
	[ "$online" = 0 ] && for c in 3 2 1; do echo 0 >$C/cpu$c/online; done
}
trap 'restore' EXIT; trap 'exit 1' INT TERM HUP
for c in 1 2 3; do echo 1 >$C/cpu$c/online; done
echo performance >$P/scaling_governor
rm -f out.*; pids=; lines=$(dmesg | wc -l)
for i in 1 2 3; do ./integrity ram 256 $T $((i * 7919)) >out.ram$i 2>&1 & pids="$pids $!"; done
n=0; for x in $SD_RANGES; do n=$((n + 1)); ./integrity sd /dev/mmcblk0 $((${x%:*})) ${x#*:} $T >out.sd$n 2>&1 & pids="$pids $!"; done
./integrity gpu $T >out.gpu 2>&1 & pids="$pids $!"
s=0; maxt=0; volts=; minb=9999999
while [ $s -lt "$T" ]; do
	# Hold each GPU speed for 30 s. The rail follows the speed only if the OS allows the top OPP.
	if [ $((s / 30 % 2)) = 0 ]; then w=performance; else w=powersave; fi
	[ "$(cat $G/governor)" = $w ] || echo $w >$G/governor
	sleep 5; s=$((s + 5))
	t=$(cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1); [ "$t" -gt $maxt ] && maxt=$t
	v=$(cat $rail); case " $volts " in *" $v "*) ;; *) volts="$volts $v" ;; esac
	b=$(cat /sys/class/power_supply/battery/voltage_now); [ "$b" -lt $minb ] && minb=$b
	[ "$(cat /sys/class/power_supply/axp20x-usb/online)" = 1 ] || { echo '{"stop":"usb lost"}'; exit 1; }
	[ "$t" -lt 80000 ] || { echo "{\"stop\":\"$t mC\"}"; exit 1; }
done
wait $pids
cat out.*
echo "{\"max_mc\":$maxt,\"rail_uv\":\"$volts\",\"min_battery_uv\":$minb,\"cpu_khz\":$(cat $P/scaling_cur_freq),\"capacity\":$(cat /sys/class/power_supply/battery/capacity)}"
dmesg | tail -n +$((lines + 1)) | grep -iE "mmc0:.*error|mmc.*timeout|panfrost.*(fault|timeout)|SError|Unable to handle" | tail -5
