#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# What a sleeping handheld draws (docs/CHARGER_START.md). Reads only: one line a
# minute on standard output. The battery's own current says what standby takes
# with the cable out. What a charger feeds with the cable in can't be read on the
# handheld; that needs a USB power meter.
#
#   nohup sh standby-draw.sh >/run/standby-draw.csv &
#
# then unplug, shut the lid for 30 minutes (OFF AFTER longer than that), open,
# plug in and copy the file. Argument: minutes to run, 60 unless given.
P=${BIRD_POWER:-/sys/class/power_supply}
C=${BIRD_CPU:-/sys/devices/system/cpu}
B=${BIRD_PANEL:-/sys/class/backlight/backlight}
every=${BIRD_EVERY:-60}
left=${1:-60}

one() {
	v=
	[ -r "$1" ] && read -r v <"$1"
	printf '%s' "${v:-?}"
}

echo 'seconds,cable,status,percent,microvolts,microamps,cores,panel'
while [ "$left" -gt 0 ]; do
	read -r up _ </proc/uptime
	printf '%s,%s,%s,%s,%s,%s,%s,%s\n' "${up%.*}" "$(one "$P/axp20x-usb/online")" \
		"$(one "$P/battery/status")" "$(one "$P/battery/capacity")" \
		"$(one "$P/battery/voltage_now")" "$(one "$P/battery/current_now")" \
		"$(one "$C/online")" "$(one "$B/bl_power")"
	left=$((left - 1))
	[ "$left" -eq 0 ] || sleep "$every"
done
