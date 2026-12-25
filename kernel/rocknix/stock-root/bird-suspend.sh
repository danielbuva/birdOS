#!/bin/sh
# Source roots own software standby directly. Keep the exact fixed-panel
# wrapper for older roots, custom providers and unknown policy revisions.

BACKLIGHT=${BIRD_BACKLIGHT:-/sys/class/backlight/backlight}
BRIGHTNESS=$BACKLIGHT/brightness
BL_POWER=$BACKLIGHT/bl_power
MAX_BRIGHTNESS=$BACKLIGHT/max_brightness
STATE=${BIRD_SUSPEND_STATE:-/run/bird/bird-pre-suspend-brightness}
STOCK=${BIRD_SUSPEND_PROVIDER:-/usr/bin/rocknix-fake-suspend}
LOG=${BIRD_SUSPEND_LOG:-/storage/bird-data/Bird/log/suspend-latest.log}
SETTLE=${BIRD_SUSPEND_SETTLE:-/usr/bin/usleep}
RESUME_READY=${BIRD_SUSPEND_RESUME_READY:-/run/bird/bird-suspend-resume-ready}
UPTIME=${BIRD_SUSPEND_UPTIME:-/proc/uptime}

log_brightness() {
	snapshot_brightness
	emit_brightness "$1" "$RAW" "$POWER" "$BOOTTIME"
}

snapshot_brightness() {
	RAW=unavailable
	POWER=unavailable
	BOOTTIME=unavailable
	if [ -r "$BRIGHTNESS" ]; then
		IFS= read -r RAW <"$BRIGHTNESS"
	fi
	if [ -r "$BL_POWER" ]; then
		IFS= read -r POWER <"$BL_POWER"
	fi
	if [ -r "$UPTIME" ]; then
		IFS=' ' read -r BOOTTIME _ <"$UPTIME" || BOOTTIME=unavailable
		case "$BOOTTIME" in
			''|*[!0-9.]*) BOOTTIME=unavailable ;;
		esac
	fi
	# The original brightness log was deliberately limited to proving the
	# panel wake/restore sequence.  Append CLOCK_BOOTTIME-like /proc/uptime
	# evidence now so a delayed provider return can be separated from a late
	# panel restore without adding a timer or an idle wakeup.
	:
}

emit_brightness() {
	printf 'bird-suspend stage=%s raw=%s bl_power=%s boottime_s=%s\n' \
		"$1" "$2" "$3" "$4"
	printf 'bird-suspend stage=%s raw=%s bl_power=%s boottime_s=%s\n' \
		"$1" "$2" "$3" "$4" >>"$LOG"
}

normalize_saved_lit_level() {
	CANDIDATE=${1:-}
	MAXIMUM=
	[ -r "$MAX_BRIGHTNESS" ] && IFS= read -r MAXIMUM <"$MAX_BRIGHTNESS"
	case "$CANDIDATE:$MAXIMUM" in
		*[!0-9:]*) SAVED=; return ;;
	esac
	[ -n "$CANDIDATE" ] && [ -n "$MAXIMUM" ] && [ "$MAXIMUM" -gt 0 ] || {
		SAVED=
		return
	}
	if [ "$CANDIDATE" -lt 1 ]; then
		# Raw zero is display-off, never a restorable lit level. Recover to
		# the stable one-percent floor if close raced panel blanking.
		CANDIDATE=$(((MAXIMUM + 50) / 100))
		[ "$CANDIDATE" -gt 0 ] || CANDIDATE=1
	elif [ "$CANDIDATE" -gt "$MAXIMUM" ]; then
		CANDIDATE=$MAXIMUM
	fi
	SAVED=$CANDIDATE
}

is_resume() {
	[ "${1:-}" = lid ] && [ "${2:-}" = open ] && return 0
	[ "${1:-}" = power ] && \
		[ -e /run/power-fake-suspend-active.flag ] && return 0
	return 1
}

bb=/usr/bin/busybox
stock_sha=0cc0e6d9a64fb345ef8e905de1a126fed242bde1816c52b48144728add883142
policy_sha=45fbcee6576a330df92c73a6f182dccf3f7182bd9bcc623130227d64e3c00eec
native_sha=50957ff2949ff04e720b3a2652d35b16cd34ed39ceb7108a028389950b0f8349

# A closed lid can dispatch before the optional service binds its provider.
# That open script keeps running through the 900 s timeout. Use the same
# pinned derivative for this suspend only, without ordering input after it.
early_charge_provider() {
	! [ "$STOCK" -ef /run/bird-screen-off-charge/rocknix-fake-suspend ] || return 1
	units=/storage/.config/system.d
	unit=bird-screen-off-charge.service
	[ "$units/input.service.wants/$unit" -ef "$units/$unit" ] || return 1
	policy=/storage/.config/bird-screen-off-charge/rocknix-fake-suspend
	[ -f "$policy" ] && [ ! -L "$policy" ] || return 1

	# Keep the executable basename for the provider's killall on resume.
	# Check the private copy, never execute a path from writable STORAGE.
	candidate=/run/bird/early-charge/rocknix-fake-suspend
	if [ ! -f "$candidate" ]; then
		"$bb" install -D -m 700 "$policy" "$candidate" || return 1
	fi
	# Select only a pinned derivative, including the previously installed
	# USB helper. Keep the chosen digest for the prepared startup check.
	digest=$("$bb" sha256sum "$STOCK" "$candidate") || return 1
	case "$digest" in
		"$stock_sha  $STOCK
$policy_sha  $candidate") selected_sha=$policy_sha ;;
		"$stock_sha  $STOCK
$native_sha  $candidate") selected_sha=$native_sha ;;
		*) return 1 ;;
	esac
}

# The private image builder calls this same transform for both pinned
# providers. Older images and damaged or stale variants use it here.
render_early_suspend() {
	"$bb" sed -e 's|/var/run/|/run/|g' \
		-e 's/^  pactl set-sink-mute /  timeout 2 pactl set-sink-mute /' \
		-e 's|^  mute_audio$|  timeout 5 head -c 1 /dev/random >/dev/null \& audio_wait=$!|' \
		-e '/^  display_off$/r /dev/stdin' "$STOCK" <<'END' || return 1
  wait "$audio_wait" || :
  for ((i=0; i<50; i++)); do
    [[ -f "$DELAY_FLAG_FILE" ]] || exit 0
    [[ -f /run/bird/application-contract-ready && ! -e /run/bird/boot-volume-pending ]] && break
    sleep 0.1
  done
  [[ -f "$DELAY_FLAG_FILE" ]] || exit 0
  mute_audio
  [[ -f "$DELAY_FLAG_FILE" ]] || exit 0
END
}

# The stock client can select the system socket before PipeWire has a
# sink, blocking the *rest* of suspend for 30 s. Only adapt the pinned
# provider during startup. Leave its HDMI, timeout and resume rules intact.
early_suspend_provider() {
	[ ! -f /run/bird/application-contract-ready ] || return 1
	# Source images prepare both startup variants. Select only after
	# validating the actual stock script or copied USB policy above.
	if [ "$STOCK" = /usr/bin/rocknix-fake-suspend ]; then
		digest=$("$bb" sha256sum "$STOCK") || return 1
		input=${digest%% *}
	else
		# early_charge_provider already checked both hashes.
		[ "$STOCK" = /run/bird/early-charge/rocknix-fake-suspend ] || return 1
		input=$selected_sha
	fi
	case "$input" in
		"$stock_sha") prepared=d8e946172d0a3d6d087216f708bface178111e539e8708fb196e1a6b76a0b5a4 ;;
		"$native_sha") prepared=bb19f845dce92d35f71dd297c2fae6cd1c227d6935843e6fcaf710e892bd7622 ;;
		"$policy_sha") prepared=9d648e8adec3532d189a1dcdbc0e6b2b2b24e812e8322534b857002c436e8f02 ;;
		*) return 1 ;;
	esac
	built=/usr/lib/bird/early-suspend/$prepared/rocknix-fake-suspend
	if [ -f "$built" ] && [ -x "$built" ] && [ ! -L "$built" ] &&
		"$bb" sha256sum -cs <<EOF_HASH
$prepared  $built
EOF_HASH
	then
		STOCK=$built
		export PULSE_SERVER=unix:/run/0-runtime-dir/pulse/native
		return 0
	fi

	# /run exists before tmpfiles creates /var/run. An opener removes
	# this session's delay flag. Never park the cores after that wake.
	early=/run/bird/early-suspend
	"$bb" mkdir -p "$early" || return 1
	# pactl normally starts waiting on kernel randomness at this point.
	# Deferring that wait too delays D-Bus and applications. Keep the
	# read concurrent with blanking, without issuing a stale mute on wake.
	render_early_suspend >"$early/.$$.new" || return 1
	"$bb" chmod 700 "$early/.$$.new" &&
		"$bb" mv -f "$early/.$$.new" "$early/rocknix-fake-suspend" || return 1
	STOCK=$early/rocknix-fake-suspend
	export PULSE_SERVER=unix:/run/0-runtime-dir/pulse/native
}

if [ -z "${BIRD_SUSPEND_PROVIDER:-}" ]; then
	if early_charge_provider; then
		STOCK=$candidate
	fi
	# A policy bind can arrive between close and open. Finish the
	# transaction with its original owner. Never interpret an unknown
	# provider or take over a shell timer that already owns the inputs.
	if [ -x /usr/bin/bird-standby ]; then
		if [ -e /run/bird/standby.state ]; then
			exec /usr/bin/bird-standby stock "$@"
		fi
		native_policy=
		if [ "$STOCK" = /usr/bin/rocknix-fake-suspend ]; then
			digest=$("$bb" sha256sum "$STOCK") || digest=
			selected_sha=${digest%% *}
		fi
		case "$selected_sha" in
			"$stock_sha") native_policy=stock ;;
			"$policy_sha") native_policy=guard ;;
			"$native_sha") native_policy=native ;;
		esac
		for flag in /run/shutdown-delay.flag.*; do
			[ ! -e "$flag" ] || native_policy=
		done
		if [ -n "$native_policy" ]; then
			exec /usr/bin/bird-standby "$native_policy" "$@"
		fi
	fi
	early_suspend_provider || :
fi

# Only bird-standby can save a game and switch off. Older providers would
# take a held button for a second press.
case "${2:-}" in hold|charger|empty) exit 0 ;; esac

mkdir -p "${LOG%/*}" "${RESUME_READY%/*}"
if is_resume "${1:-}" "${2:-}"; then
	rm -f "$RESUME_READY"
	SAVED=
	[ -r "$STATE" ] && IFS= read -r SAVED <"$STATE"
	normalize_saved_lit_level "$SAVED"
	log_brightness resume-request
	# The retained provider kills every rocknix-fake-suspend process as the final
	# resume action, including this child. The wrapper survives that expected
	# signal and restores the exact pre-suspend raw level afterward.
	"$STOCK" "$@" || :
	# Snapshot provider return immediately, but do not put persistent logging
	# ahead of the panel restore or resume-ready handoff.  Emit the preserved
	# observation only after the display is restored and the coordinator can
	# proceed.
	snapshot_brightness
	PROVIDER_RAW=$RAW
	PROVIDER_POWER=$POWER
	PROVIDER_BOOTTIME=$BOOTTIME
	case "$SAVED" in
		''|*[!0-9]*) ;;
		*)
			# The physical gate proves that dim PWM levels remain visible once
			# running but cannot start this panel after DPMS. Raw 250 at max 2499
			# (10 percent) is the first reliable wake level. Strike there for a
			# bounded 50 ms, then restore the exact saved dim value.
			STRIKE=$(((MAXIMUM * 10 + 50) / 100))
			[ "$STRIKE" -gt 0 ] || STRIKE=1
			[ -w "$BL_POWER" ] && printf '0\n' >"$BL_POWER"
			if [ "$SAVED" -lt "$STRIKE" ]; then
				[ -w "$BRIGHTNESS" ] && printf '%s\n' "$STRIKE" >"$BRIGHTNESS"
				log_brightness wake-strike
				"$SETTLE" 50000 2>/dev/null || :
			fi
			[ -w "$BRIGHTNESS" ] && printf '%s\n' "$SAVED" >"$BRIGHTNESS"
			;;
	esac
	rm -f "$STATE"
	log_brightness restored
	: >"$RESUME_READY"
	emit_brightness provider-return "$PROVIDER_RAW" "$PROVIDER_POWER" \
		"$PROVIDER_BOOTTIME"
	exit 0
fi

: >"$LOG"
if [ -r "$BRIGHTNESS" ]; then
	IFS= read -r SAVED <"$BRIGHTNESS"
	normalize_saved_lit_level "$SAVED"
	case "$SAVED" in
		''|*[!0-9]*) ;;
		*)
			mkdir -p "${STATE%/*}"
			printf '%s\n' "$SAVED" >"$STATE"
			;;
	esac
fi
log_brightness saved
exec "$STOCK" "$@"
