#!/bin/sh
# On-device half of the birdjump harness. Usage: device.sh PAYLOAD
# Stages PAYLOAD for the next restart and restarts. Refuses unless Linux
# started at EL2 and only CPU0 is online (the closed-lid state).
set -eu
cd /run/birdjump
dmesg | grep -q 'CPU: All CPU(s) started at EL2' || { echo 'not EL2'; exit 2; }
# The closed-lid helper parks CPUs 1-3 about 30 s after boot.
n=0; while [ "$(cat /sys/devices/system/cpu/online)" != 0 ] && [ $n -lt 30 ]; do sleep 2; n=$((n + 1)); done
[ "$(cat /sys/devices/system/cpu/online)" = 0 ] || { echo 'secondary CPUs online'; exit 2; }
[ -e /sys/module/birdjump ] && rmmod birdjump
insmod ./birdjump.ko payload="/run/birdjump/$1"
p=/sys/devices/system/cpu/cpufreq/policy0
echo userspace >$p/scaling_governor
echo 1008000 >$p/scaling_setspeed
[ "$(cat $p/scaling_cur_freq)" = 1008000 ] || { echo 'cpufreq'; exit 2; }
echo 1 >/sys/module/birdjump/parameters/armed
dmesg | tail -1
systemctl --no-block start reboot.target
