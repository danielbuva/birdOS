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

# In memory: a write to the card would hold up what the start still reads from it.
observe_panel >/run/bird/log/first-frame-prep 2>&1 || :
