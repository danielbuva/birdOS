#!/bin/bash
# Show Bird's volume/brightness notification in an on-demand Sway session,
# through mako. bird-fixed-controls starts this only when Sway runs. RetroArch
# and the kiosk get their message from it directly.

FUNCTIONS=${BIRD_OSD_FUNCTIONS:-/etc/profile.d/001-functions}
BACKLIGHT=${BIRD_OSD_BACKLIGHT:-/sys/class/backlight/backlight}
NOTIFY=${BIRD_OSD_NOTIFY:-/usr/bin/mako-notify}

case "${1:-}" in
	volume)
		. "$FUNCTIONS"
		VALUE=$(get_setting audio.volume)
		case "$VALUE" in ''|*[!0-9]*) exit 0 ;; esac
		LABEL=Volume
		;;
	brightness)
		CURRENT=$BACKLIGHT/brightness
		MAXIMUM=$BACKLIGHT/max_brightness
		[ -r "$CURRENT" ] && [ -r "$MAXIMUM" ] || exit 0
		IFS= read -r RAW <"$CURRENT"
		IFS= read -r MAX <"$MAXIMUM"
		case "$RAW:$MAX" in *[!0-9:]*) exit 0 ;; esac
		[ "$MAX" -gt 0 ] || exit 0
		VALUE=$(((RAW * 100 + MAX / 2) / MAX))
		[ "$VALUE" -gt 0 ] || VALUE=1
		LABEL=Brightness
		;;
	*) exit 0 ;;
esac

"$NOTIFY" "$LABEL: $VALUE%" -no-es
exit 0
