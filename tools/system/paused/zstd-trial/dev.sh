set -eu
cd /run/birdjump; dmesg | grep -q 'All CPU(s) started at EL2'
insmod ./birdjump.ko payload=/run/birdjump/$1
p=/sys/devices/system/cpu/cpufreq/policy0; echo userspace >$p/scaling_governor; echo 1008000 >$p/scaling_setspeed
for c in 1 2 3; do echo 0 >/sys/devices/system/cpu/cpu$c/online; done
[ "$(cat /sys/devices/system/cpu/online)" = 0 ]; [ "$(cat $p/scaling_cur_freq)" = 1008000 ]
echo 1 >/sys/module/birdjump/parameters/armed; dmesg | tail -1; sync
systemctl --no-block start reboot.target
