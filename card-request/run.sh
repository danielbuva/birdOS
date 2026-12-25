#!/bin/sh
# On A at its menu, as root. Reads only. Keeps the card's controller powered while it is watched, then gives it back.
set -eu
card=$(readlink -f /sys/block/mmcblk0/device/../../..)
[ "$(basename "$card")" = 4020000.mmc ] || { echo "another controller: $card" >&2; exit 1; }
was=$(cat "$card/power/control")
trap 'echo "$was" >"$card/power/control"' EXIT
echo on >"$card/power/control"
sleep 1
[ "$(cat "$card/power/runtime_status")" = active ]
echo "MHz: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq) $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)"
echo "without watching"; ./card-request /dev/mmcblk0 16 200
echo "watched"; ./card-request /dev/mmcblk0 16 200 0x4020000
