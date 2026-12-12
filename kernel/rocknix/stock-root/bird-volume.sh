#!/bin/sh
# Reconcile the fixed RG34XX-SP audio state without waking a suspended codec
# merely to rewrite values it already has.

set -u

ACTION=${1:-restore}
case "$ACTION" in
	restore|boot|boot-route) ;;
	*)
	/usr/bin/volume "$ACTION" || exit 1
	pactl -- set-sink-mute @DEFAULT_SINK@ 0 || exit 1
	exit 0
		;;
esac

CONFIG=/storage/.config/system/configs/system.cfg
PENDING=/run/bird/boot-volume-pending

saved_volume() {
	[ -r "$CONFIG" ] || {
		printf '%s\n' 50
		return
	}
	awk -F= '
		$1 == "system.audio.volume" { system_volume = $2 }
		$1 == "audio.volume" { local_volume = $2 }
		$1 == "global.audio.volume" { global_volume = $2 }
		END {
			if (system_volume != "") print system_volume
			else if (local_volume != "") print local_volume
			else if (global_volume != "") print global_volume
			else print ""
		}
	' "$CONFIG"
}

normalize_volume() {
	case "$DESIRED_VOLUME" in
		''|*[!0-9]*) DESIRED_VOLUME=50 ;;
		*) [ "$DESIRED_VOLUME" -le 100 ] 2>/dev/null || DESIRED_VOLUME=50 ;;
	esac
}

# PipeWire creates auto_null before WirePlumber publishes the internal
# codec. Even a successful volume write to that sink disappears with it.
# Address the selected output by name so a route change cannot redirect
# the operation to the placeholder. Re-read after waiting for volume keys.
if [ "$ACTION" = boot-route ]; then
	for delay in 0 0.05 0.10 0.20 0.40 0.80; do
		[ "$delay" = 0 ] || sleep "$delay"
		SINK=$(pactl get-default-sink 2>/dev/null) || continue
		# Before a default exists, Pulse can return the unresolved
		# @DEFAULT_SINK@ alias itself, even with a successful exit.
		case "$SINK" in ''|auto_null|@*) continue ;; esac
		DESIRED_VOLUME=$(saved_volume) || exit 1
		normalize_volume
		pactl -- set-sink-volume "$SINK" "$DESIRED_VOLUME%" || continue
		IFS=' ' read -r NOW _ </proc/uptime || NOW=unknown
		printf 'Bird boot volume applied uptime=%s\n' "$NOW"
		exit 0
	done
	exit 1
fi

# Lock before returning to the coordinator. An early content restore can
# join the worker without polling. The lock dies with the last descriptor
# even on an interrupted boot. Late launches only pay an existence check.
start_boot_volume() {
	flock -n 7 || return 1
	(
		trap 'rm -f "$PENDING"' EXIT
		timeout --kill-after=1s 2s "$0" boot-route 7>&- ||
			printf 'Bird autostart step failed: boot-volume status=%s\n' "$?"
	) </dev/null &
}

# The boot coordinator already exports the ROCKNIX profile. Keep its
# Bluetooth switch policy and HDMI routing. This H616 codec has no Master
# mixer, and SYSTEM has no quantum helper. Leave mute and jack reconciliation
# to the existing content and button paths.
if [ "$ACTION" = boot ]; then
	# Only the coordinator that waited for a successful connection passes
	# "connected". A standalone boot still tolerates an unavailable module.
	if [ "${2:-}" != connected ]; then
		systemctl is-active --quiet pipewire-pulse || systemctl start pipewire-pulse || exit 1
		if ! pactl load-module module-switch-on-connect 'blocklist=DirtyWave_M8|hdmi' >/dev/null; then
			[ "${2:-}" != connect ] || exit 1
		fi
		[ "${2:-}" != connect ] || exit 0
	fi
	# The panel-only DTB has one codec. WirePlumber owns the live
	# speaker/headphone route. HDMI builds insert their hotplug helper here.
	# BIRD_HDMI_ROUTE
	if [ -n "${DEVICE_PLAYBACK_PATH_SPK:-}" ]; then
		/usr/bin/amixer -c "${ALSA_PRIMARY_CARD:-0}" cset \
			"name=${DEVICE_PLAYBACK_PATH:-Playback Path}" "$DEVICE_PLAYBACK_PATH_SPK" || exit 1
	fi
fi

if [ "$ACTION" = restore ] && [ -e "$PENDING" ]; then
	# The writer may have already closed and removed the file.
	timeout 2s flock -s 7 2>/dev/null 7<"$PENDING" || :
fi
DESIRED_VOLUME=$(saved_volume 2>/dev/null || printf '%s\n' 50)
# Preserve ROCKNIX's first-boot default and explicit device override. Only
# these cases need the persistent writer. Re-appending an unchanged value
# also forced setup to sort and rewrite system.cfg on the following boot.
if [ "$ACTION" = boot ]; then
	if [ -z "$DESIRED_VOLUME" ]; then
		exec /usr/bin/volume 60
	elif [ -n "${DEVICE_VOLUME:-}" ] && [ "$DEVICE_VOLUME" != "$DESIRED_VOLUME" ]; then
		exec /usr/bin/volume "$DEVICE_VOLUME"
	fi
fi
normalize_volume

if [ "$ACTION" = boot ]; then
	# The prepared coordinator already joined the Pulse connection and
	# completed routing. Only the codec can still be missing. Let profiles
	# finish in parallel, retaining synchronous setup for defaults/overrides.
	if [ "${2:-}" = connected ] && [ -z "${DEVICE_VOLUME:-}" ] &&
		[ -z "${DEVICE_PLAYBACK_PATH_SPK:-}" ] && [ -d /run/bird ] &&
		start_boot_volume 7>"$PENDING"; then
		exit 0
	fi
	# WirePlumber can publish the speaker after Pulse accepts clients. Try
	# the real operation first. Only a failure gets a bounded retry, without
	# loading another switch module, changing mute or rewriting system.cfg.
	pactl -- set-sink-volume @DEFAULT_SINK@ "$DESIRED_VOLUME%" && exit 0
	exec timeout --kill-after=1s 2s sh -c '
		for delay in 0.05 0.10 0.20 0.40 0.80; do
			sleep "$delay"
			pactl -- set-sink-volume @DEFAULT_SINK@ "$1" && exit 0
		done
		exit 1
	' bird-boot-volume "$DESIRED_VOLUME%"
fi

JACK_CONTROL=$(/usr/bin/amixer -c 0 cget \
	"iface=CARD,name='Headphone Jack'" 2>/dev/null || :)
SPEAKER_CONTROL=$(/usr/bin/amixer -c 0 cget "name='Speaker Switch'" 2>/dev/null || :)
JACK_STATE=unknown
SPEAKER_STATE=unknown
ROUTE_ACTION=unchanged
case "$JACK_CONTROL" in
	*'values=on'*) JACK_STATE=on; REQUIRED_SPEAKER=off ;;
	*'values=off'*) JACK_STATE=off; REQUIRED_SPEAKER=on ;;
	*) REQUIRED_SPEAKER=unknown; ROUTE_ACTION=inspect-failed ;;
esac
case "$SPEAKER_CONTROL" in
	*'values=on'*) SPEAKER_STATE=on ;;
	*'values=off'*) SPEAKER_STATE=off ;;
esac
if [ "$REQUIRED_SPEAKER" != unknown ]; then
	if [ "$SPEAKER_STATE" = unknown ]; then
		ROUTE_ACTION=inspect-failed
	elif [ "$SPEAKER_STATE" != "$REQUIRED_SPEAKER" ]; then
		# The sink is normally suspended here. Do not wake it with a PulseAudio
		# mute write before changing the independent fixed speaker amplifier.
		if /usr/bin/amixer -q -c 0 cset "name='Speaker Switch'" \
			"$REQUIRED_SPEAKER"; then
			ROUTE_ACTION=changed
		else
			ROUTE_ACTION=change-failed
		fi
	fi
fi

VOLUME_OUTPUT=$(pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null || :)
CURRENT_VOLUME=$(printf '%s\n' "$VOLUME_OUTPUT" | sed -n \
	'1s#.* /[[:space:]]*\([0-9][0-9]*\)%.*#\1#p')
MUTE_OUTPUT=$(pactl get-sink-mute @DEFAULT_SINK@ 2>/dev/null || :)
case "$MUTE_OUTPUT" in
	*': yes') CURRENT_MUTE=yes ;;
	*': no') CURRENT_MUTE=no ;;
	*) CURRENT_MUTE=unknown ;;
esac

VOLUME_ACTION=unchanged
if [ -z "$CURRENT_VOLUME" ]; then
	VOLUME_ACTION=inspect-failed
elif [ "$CURRENT_VOLUME" != "$DESIRED_VOLUME" ]; then
	if /usr/bin/volume restore; then
		VOLUME_ACTION=changed
	else
		VOLUME_ACTION=change-failed
	fi
fi

MUTE_ACTION=unchanged

case "$CURRENT_MUTE" in
	yes)
		if pactl -- set-sink-mute @DEFAULT_SINK@ 0; then
			MUTE_ACTION=changed
		else
			MUTE_ACTION=change-failed
		fi
		;;
	unknown) MUTE_ACTION=inspect-failed ;;
esac

printf 'Bird audio restore jack=%s speaker=%s route=%s desired_volume=%s current_volume=%s volume=%s mute=%s mute_action=%s\n' \
	"$JACK_STATE" "$SPEAKER_STATE" "$ROUTE_ACTION" "$DESIRED_VOLUME" \
	"${CURRENT_VOLUME:-unknown}" "$VOLUME_ACTION" "$CURRENT_MUTE" \
	"$MUTE_ACTION"

# Audio policy failures are recorded above. They must never prevent a game,
# reader, or other non-audio provider from launching.
exit 0
