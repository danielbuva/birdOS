#!/bin/sh
# Run page-records, beside this script, at the two clocks a start can have. About 20 seconds.
# Governor and highest clock go back to what they were. Never while a game runs.
cd "$(dirname "$0")" || exit 1
cpu=/sys/devices/system/cpu/cpu0/cpufreq
governor=$(cat $cpu/scaling_governor) highest=$(cat $cpu/scaling_max_freq)
state() {
    echo "$1: $(cat $cpu/scaling_governor) $(cat $cpu/scaling_max_freq) kHz, $(cat /sys/class/thermal/thermal_zone0/temp) mC"
}
state before
trap 'echo "$highest" >$cpu/scaling_max_freq; echo "$governor" >$cpu/scaling_governor; state after' EXIT
echo performance >$cpu/scaling_governor
for khz in 1416000 1008000; do
    echo $khz >$cpu/scaling_max_freq
    sleep 1
    state run
    ./page-records 5
done
