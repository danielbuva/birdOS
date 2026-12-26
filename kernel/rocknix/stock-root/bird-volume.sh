#!/bin/sh
# Reconcile the fixed RG34XX-SP audio state without waking a suspended codec
# merely to rewrite values it already has.

set -u

ACTION=${1:-restore}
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
		*) [ "$DESIRED_VOLUME" -le 100 ] 2>/dev/null || DESIRED_VOLUME=50
			while [ "${#DESIRED_VOLUME}" -gt 1 ] && [ "${DESIRED_VOLUME#0}" != "$DESIRED_VOLUME" ]; do
				DESIRED_VOLUME=${DESIRED_VOLUME#0}
			done ;;
	esac
}

# The volume worker and both launchers share the same short write section.
# Never hold it while waiting for a route or inspecting an idle sink.
LOCK=/run/bird/volume.lock
TOKEN=${2:-}
export LC_ALL=C

selected_sink() {
	SINK=$(pactl get-default-sink 2>/dev/null) || return 1
	case "$SINK" in ''|auto_null|@*|-*) return 1 ;; esac
}

same_sink() {
	selected=$(pactl get-default-sink 2>/dev/null) && [ "$selected" = "$SINK" ]
}

# Accept only an unambiguous percentage on every channel. In particular a
# matching right channel must never authorize a louder left one.
gain() {
	OUTPUT=$(pactl get-sink-volume "$SINK" 2>/dev/null) || return 1
	printf '%s\n' "$OUTPUT" | awk -F/ '
		/^Volume:/ && NF >= 3 && NF % 2 == 1 {
			for (i = 2; i < NF; i += 2) {
				if ($i !~ /^[[:space:]]*[0-9]+%[[:space:]]*$/) exit 1
				if (i == 2) level = $i + 0
				else if (level != $i + 0) level = "mixed"
			}
			print level
			exit
		}'
}

# A delayed restore belongs to exactly one launch. The native lease is
# version 3, the guarded shell lease is version 2. A standalone diagnostic
# can still request a synchronous restore without a token.
live_request() {
	[ ! -e /run/bird/standby.state ] || return 1
	[ -n "$TOKEN" ] || return 0
	case "$TOKEN" in *[!0-9a-f-]*) return 1 ;; esac
	LEASE=/run/bird/content-runner-$TOKEN.state
	[ -f "$LEASE" ] || return 1
	{
		IFS= read -r version || return 1
		case "$version" in
			version=2) IFS= read -r armed && [ "$armed" = armed=1 ] || return 1 ;;
			version=3) ;;
			*) return 1 ;;
		esac
		IFS= read -r owner && [ "$owner" = "session_token=$TOKEN" ] || return 1
	} <"$LEASE" || return 1
	# The crash guard can still be cleaning up a dead owner.
	pid=${TOKEN#*-}
	pid=${pid%-*}
	case "$pid" in ''|*[!0-9]*) return 1 ;; esac
	IFS= read -r proc <"/proc/$pid/stat" || return 1
	set -- ${proc##*) }
	[ "${1:-Z}" != Z ] && [ "${20:-}" = "${TOKEN##*-}" ]
}

# One key press moves this far: MENU's volume step, 5 without a choice. The
# controls program steps its bar by the same file.
STEP_FILE=/storage/bird-data/Bird/state/volume-step

volume_step() {
	STEP=
	[ ! -r "$STEP_FILE" ] || IFS= read -r STEP <"$STEP_FILE" || :
	case "${STEP%% *}" in 2) STEP=2 ;; 10) STEP=10 ;; *) STEP=5 ;; esac
}

# Only explicit changes persist.
# A key during route discovery must still update the requested level.
volume_key() {
	flock -x 6 || return 1
	DESIRED_VOLUME=$(saved_volume) || return 1
	normalize_volume
	volume_step
	case "$ACTION" in
		up|+) DESIRED_VOLUME=$((DESIRED_VOLUME + STEP)) ;;
		down|-) DESIRED_VOLUME=$((DESIRED_VOLUME - STEP)) ;;
		''|*[!0-9]*) return 1 ;;
		*) DESIRED_VOLUME=$ACTION ;;
	esac
	[ "$DESIRED_VOLUME" -le 100 ] || DESIRED_VOLUME=100
	[ "$DESIRED_VOLUME" -ge 0 ] || DESIRED_VOLUME=0
	if [ -x /usr/bin/bird-gain ]; then
		/usr/bin/bird-gain "$DESIRED_VOLUME" || :
	elif selected_sink && pactl -- set-sink-volume "$SINK" "$DESIRED_VOLUME%" &&
		[ "$(gain)" = "$DESIRED_VOLUME" ] && same_sink && [ ! -e /run/bird/standby.state ]; then
		pactl -- set-sink-mute "$SINK" 0 || :
	fi
	# An explicit system preference takes priority over the bare key.
	key=audio.volume
	grep -q '^system\.audio\.volume=.' "$CONFIG" 2>/dev/null && key=system.audio.volume
	set +u
	. /etc/profile.d/001-functions || return 1
	set_setting "$key" "$DESIRED_VOLUME"
}

case "$ACTION" in
	restore) live_request || exit 0 ;;
	boot|boot-route) ;;
	*) volume_key 6>>"$LOCK"; exit $? ;;
esac

boot_gain() {
	flock -x 6 || return 1
	DESIRED_VOLUME=$(saved_volume) || return 1
	normalize_volume
	if [ -x /usr/bin/bird-gain ]; then
		/usr/bin/bird-gain "$DESIRED_VOLUME" boot
	else
		same_sink && pactl -- set-sink-volume "$SINK" "$DESIRED_VOLUME%"
	fi
}

# Returns once the server answers. The card can still be missing.
audio_server() {
	systemctl is-active --quiet pipewire || systemctl start pipewire
}

# First setup writes through ROCKNIX's helper, which would settle for the
# placeholder. Give the codec up to 0.75 s.
audio_output() {
	audio_server || return 1
	[ -x /usr/bin/bird-gain ] || return 0
	for delay in 0 0.05 0.10 0.20 0.40; do
		[ "$delay" = 0 ] || sleep "$delay"
		! /usr/bin/bird-gain >/dev/null || break
	done
}

# PipeWire creates auto_null before the audio session publishes the internal
# codec. Even a successful volume write to that sink disappears with it.
# Address the selected output by name so a route change cannot redirect
# the operation to the placeholder. Re-read after waiting for volume keys.
if [ "$ACTION" = boot-route ]; then
	audio_server || exit 1
	for delay in 0 0.05 0.10 0.20 0.40 0.80; do
		[ "$delay" = 0 ] || sleep "$delay"
		[ -x /usr/bin/bird-gain ] || selected_sink || continue
		# An early close waits for a real sink before taking mute ownership.
		# Its wake worker will apply the latest preference under the lock.
		if [ -f /run/bird/standby.state ] && [ -x /usr/bin/bird-gain ]; then
			/usr/bin/bird-gain >/dev/null || continue
			if [ -f /run/bird/standby.state ]; then
				printf 'Bird boot volume deferred to standby\n'
				exit 0
			fi
		fi
		boot_gain 6>>"$LOCK" || continue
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

# The audio session owns the live speaker/headphone route, an attached TV's
# (docs/HDMI.md) and a headset's, by priority. Pulse's switch-on-connect
# would pin the speaker as the chosen output when it appears. Leave mute and
# jack reconciliation to the existing content and button paths.
if [ "$ACTION" = boot ]; then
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
		audio_output || exit 1
		exec /usr/bin/volume 60
	elif [ -n "${DEVICE_VOLUME:-}" ] && [ "$DEVICE_VOLUME" != "$DESIRED_VOLUME" ]; then
		audio_output || exit 1
		exec /usr/bin/volume "$DEVICE_VOLUME"
	fi
fi
normalize_volume

if [ "$ACTION" = boot ]; then
	# Applications do not wait for sound. The worker waits for the server
	# and the codec. Defaults and overrides retain synchronous setup.
	if [ -z "${DEVICE_VOLUME:-}" ] &&
		[ -z "${DEVICE_PLAYBACK_PATH_SPK:-}" ] && [ -d /run/bird ] &&
		start_boot_volume 7>"$PENDING"; then
		exit 0
	fi
	# The synchronous fallback observes the same key and route rules.
	exec timeout --kill-after=1s 2s "$0" boot-route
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
# Read the mixer and Pulse state before competing with the keys. Recheck
# the preference, route and lease after all potentially slow observations.
CURRENT_VOLUME=
CURRENT_MUTE=unknown
SINK_ID=
if [ -x /usr/bin/bird-gain ]; then
	if snapshot=$(/usr/bin/bird-gain); then
		IFS=' ' read -r SINK SINK_ID CURRENT_VOLUME CURRENT_MUTE <<EOF
$snapshot
EOF
	fi
elif selected_sink; then
	CURRENT_VOLUME=$(gain) || CURRENT_VOLUME=
	MUTE_OUTPUT=$(pactl get-sink-mute "$SINK" 2>/dev/null) || MUTE_OUTPUT=
	case "$MUTE_OUTPUT" in
		'Mute: yes') CURRENT_MUTE=yes ;;
		'Mute: no') CURRENT_MUTE=no ;;
	esac
fi

VOLUME_ACTION=unchanged
MUTE_ACTION=unchanged
[ -n "$CURRENT_VOLUME" ] || VOLUME_ACTION=inspect-failed
[ "$CURRENT_MUTE" != unknown ] || MUTE_ACTION=inspect-failed
[ "$SPEAKER_STATE" != unknown ] || ROUTE_ACTION=inspect-failed

route() {
	if /usr/bin/amixer -q -c 0 cset "name='Speaker Switch'" "$1"; then
		ROUTE_ACTION=changed
	else
		ROUTE_ACTION=change-failed
		return 1
	fi
}

enable_speaker() {
	case "$SINK" in
		*Headphone*) return 0 ;;
		alsa_output.*5096000.codec*) ;;
		*) return 0 ;;
	esac
	# A jack insertion may also have superseded the initial inspection.
	jack=$(/usr/bin/amixer -c 0 cget "iface=CARD,name='Headphone Jack'" 2>/dev/null) || return 1
	case "$jack" in *'values=off'*) live_request && route on ;; *) return 1 ;; esac
}

restore() {
	flock -x 6 || return 1
	live_request || return 1
	# Shutting off the amplifier for headphones is safe even if Pulse
	# has no output yet. Enabling it can itself clear the codec mute.
	if [ "$REQUIRED_SPEAKER:$SPEAKER_STATE" = off:on ]; then
		route off || return 1
	fi
	[ -n "$CURRENT_VOLUME" ] || return 1
	[ -n "$SINK_ID" ] || same_sink || return 1
	desired=$DESIRED_VOLUME
	DESIRED_VOLUME=$(saved_volume) || return 1
	normalize_volume
	[ "$desired" = "$DESIRED_VOLUME" ] && live_request || return 1
	if [ -n "$SINK_ID" ]; then
		# Give the source helper the observed index, name and port. A
		# mismatch or loss of the foreground lease invalidates the write.
		VOLUME_ACTION=unconfirmed
		/usr/bin/bird-gain "$DESIRED_VOLUME" "$SINK_ID" "${LEASE:-}" || return 1
		VOLUME_ACTION=unchanged
		[ "$CURRENT_VOLUME" = "$DESIRED_VOLUME" ] || VOLUME_ACTION=changed
		[ "$CURRENT_MUTE" != yes ] || MUTE_ACTION=changed
		if [ "$CURRENT_MUTE:$REQUIRED_SPEAKER:$SPEAKER_STATE" = no:on:off ]; then
			same_sink && live_request && enable_speaker || return 1
		fi
		return 0
	fi
	if [ "$CURRENT_VOLUME" != "$DESIRED_VOLUME" ]; then
		VOLUME_ACTION=change-failed
		pactl -- set-sink-volume "$SINK" "$DESIRED_VOLUME%" || return 1
		VOLUME_ACTION=changed
	fi
	if [ "$CURRENT_MUTE" = yes ] || [ "$REQUIRED_SPEAKER:$SPEAKER_STATE" = on:off ]; then
		[ "$(gain)" = "$DESIRED_VOLUME" ] || { VOLUME_ACTION=unconfirmed; return 1; }
		same_sink && live_request || return 1
		# On the source system Pulse drives this same switch. Let it
		# unmute the selected route. Never enable a second output.
		if [ "$CURRENT_MUTE" = yes ]; then
			MUTE_ACTION=change-failed
			pactl -- set-sink-mute "$SINK" 0 || return 1
			MUTE_ACTION=changed
		elif [ "$CURRENT_MUTE" = no ]; then
			enable_speaker || return 1
		fi
	fi
}

if [ "$CURRENT_VOLUME" != "$DESIRED_VOLUME" ] || [ "$CURRENT_MUTE" = yes ] ||
	[ "$REQUIRED_SPEAKER:$SPEAKER_STATE" = off:on ] || [ "$REQUIRED_SPEAKER:$SPEAKER_STATE" = on:off ]; then
	if ! restore 6>>"$LOCK"; then
		[ "$CURRENT_MUTE:$MUTE_ACTION" != yes:unchanged ] || MUTE_ACTION=withheld
		[ "$VOLUME_ACTION" != unchanged ] || VOLUME_ACTION=skipped
	fi
fi

printf 'Bird audio restore jack=%s speaker=%s route=%s desired_volume=%s current_volume=%s volume=%s mute=%s mute_action=%s\n' \
	"$JACK_STATE" "$SPEAKER_STATE" "$ROUTE_ACTION" "$DESIRED_VOLUME" \
	"${CURRENT_VOLUME:-unknown}" "$VOLUME_ACTION" "$CURRENT_MUTE" \
	"$MUTE_ACTION"

# Audio policy failures are recorded above. They must never prevent a game,
# reader, or other non-audio provider from launching.
exit 0
