#!/bin/bash
# Show Bird's volume/brightness notification on whatever owns the display.
# The content runner publishes /run/bird/osd-target for compositor-free
# sessions: "retroarch" (RetroArch is DRM master and draws the message itself
# through its UDP command interface) or "kiosk" (Bird's kiosk compositor draws
# it). Otherwise the on-demand Sway session shows it through mako. With no
# content session there is nothing to draw on; the launcher shows its own state.

OSD_TARGET=${BIRD_OSD_TARGET:-/run/bird/osd-target}
KIOSK_OSD_SOCKET=${BIRD_KIOSK_OSD_SOCKET:-bird-kiosk-osd}
RETROARCH_COMMAND_PORT=${BIRD_RETROARCH_COMMAND_PORT:-55355}
FUNCTIONS=${BIRD_OSD_FUNCTIONS:-/etc/profile.d/001-functions}
BACKLIGHT=${BIRD_OSD_BACKLIGHT:-/sys/class/backlight/backlight}

TARGET=
if [ -f "$OSD_TARGET" ]; then
	IFS= read -r TARGET <"$OSD_TARGET" || :
fi
if [ -z "$TARGET" ]; then
	[ -n "$(pgrep -x sway 2>/dev/null)" ] || exit 0
	TARGET=sway
fi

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

case "$TARGET" in
	retroarch)
		# One datagram; RetroArch ignores it if it is not listening yet.
		printf 'SHOW_MSG %s: %s%%' "$LABEL" "$VALUE" \
			>"/dev/udp/127.0.0.1/$RETROARCH_COMMAND_PORT" 2>/dev/null
		;;
	kiosk)
		# The kiosk compositor reads "<label> <percent>" datagrams on an
		# abstract unix socket (nothing on disk to go stale after a crash).
		printf '%s %s\n' "$LABEL" "$VALUE" | \
			socat -u - "ABSTRACT-SENDTO:$KIOSK_OSD_SOCKET" 2>/dev/null
		;;
	sway)
		/usr/bin/mako-notify "$LABEL: $VALUE%" -no-es
		;;
esac
exit 0
