#!/bin/sh
# Run via the enrolled lab wrapper. Keep the trace on the host.
set -eu
count=${1:-41}
case "$count" in ''|*[!0-9]*) exit 2 ;; esac
[ "$count" -ge 2 ] && [ "$count" -le 5760 ] || exit 2
cd /sys/class/power_supply
printf 'uptime_s\tcapacity\tstatus\tbat_uv\tbat_ua\tusb_online\tusb_uv\tusb_limit_ua\tbattery_health\tusb_health\tcharge_max_ua\tblank\tbl_power\tbrightness\tdpms\tcpus\tfreq_khz\ttemp_mc\tboot\n'
while [ "$count" -gt 0 ]; do
    read -r row _ </proc/uptime
    for field in battery/capacity battery/status battery/voltage_now battery/current_now \
        axp20x-usb/online axp20x-usb/voltage_now axp20x-usb/input_current_limit \
        battery/health axp20x-usb/health battery/constant_charge_current_max \
        /sys/class/graphics/fb0/blank /sys/class/backlight/backlight/bl_power \
        /sys/class/backlight/backlight/brightness /sys/class/drm/card*-DSI-1/dpms \
        /sys/devices/system/cpu/online \
        /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq \
        /sys/class/thermal/thermal_zone0/temp /proc/sys/kernel/random/boot_id; do
        read -r value <"$field"
        row="$row	$value"
    done
    printf '%s\n' "$row"
    count=$((count - 1))
    if [ "$count" -gt 0 ]; then sleep 15; fi
done
