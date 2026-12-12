#!/bin/sh
# Observe the inherited fixed-panel state without writing it. Bird already
# painted and may already have accepted a manual brightness input; no later
# compatibility job is allowed to reset that visible state.

set -u

# Also sourced by the supervisor. Keep its log and shutdown variables intact.
observe_panel() {
	local BACKLIGHT=/sys/class/backlight/backlight NOW UNUSED MAX RAW
	IFS=' ' read -r NOW UNUSED </proc/uptime || NOW=unknown
	printf 'Bird first-frame preparation start uptime=%s\n' "$NOW"
	if [ -r "$BACKLIGHT/max_brightness" ] && [ -r "$BACKLIGHT/brightness" ] &&
		IFS= read -r MAX <"$BACKLIGHT/max_brightness" &&
		IFS= read -r RAW <"$BACKLIGHT/brightness"; then
		printf 'brightness_write=none raw=%s max=%s\n' "$RAW" "$MAX"
	else
		printf 'brightness_device_not_ready=%s\n' "$BACKLIGHT"
	fi
	IFS=' ' read -r NOW UNUSED </proc/uptime || NOW=unknown
	printf 'Bird first-frame preparation ready uptime=%s\n' "$NOW"
}

observe_panel >/storage/bird-data/Bird/log/first-frame-prep-latest.log 2>&1
