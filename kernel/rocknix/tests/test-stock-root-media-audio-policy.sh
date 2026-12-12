#!/bin/sh
# Host-side checks for fixed audio reconciliation and MPV position-only resume.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
VOLUME=$ROOT/kernel/rocknix/stock-root/bird-volume.sh
RUNNER=$ROOT/kernel/rocknix/stock-root/run-content.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-media-audio.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

mkdir -p "$TMP/bin" "$TMP/storage/.config/system/configs" \
	"$TMP/storage/.config/mpv/watch_later" \
	"$TMP/storage/.local/state/mpv/watch_later"
printf '%s\n' 'system.audio.volume=50' \
	>"$TMP/storage/.config/system/configs/system.cfg"

cat >"$TMP/bin/volume" <<'EOF'
#!/bin/sh
printf 'volume %s\n' "$*" >>"$BIRD_TEST_EVENTS"
[ "${BIRD_TEST_VOLUME_FAIL:-0}" -eq 0 ]
EOF
cat >"$TMP/bin/pactl" <<'EOF'
#!/bin/sh
printf 'pactl %s\n' "$*" >>"$BIRD_TEST_EVENTS"
case "$*" in
	'load-module '*) [ "${BIRD_TEST_MODULE_FAIL:-0}" = 0 ] || exit 1 ;;
	'-- set-sink-volume @DEFAULT_SINK@ 50%')
		if [ -n "${BIRD_TEST_LATE_SINK:-}" ]; then
			count=$(grep -c 'set-sink-volume' "$BIRD_TEST_EVENTS")
			[ "$count" -gt "$BIRD_TEST_LATE_SINK" ] || exit 1
		fi
		;;
	'get-sink-volume @DEFAULT_SINK@')
		printf 'Volume: front-left: 32768 / %s%% / -18.06 dB, front-right: 32768 / %s%% / -18.06 dB\n' \
			"$BIRD_TEST_VOLUME" "$BIRD_TEST_VOLUME"
		;;
	'get-sink-mute @DEFAULT_SINK@') printf 'Mute: %s\n' "$BIRD_TEST_MUTE" ;;
esac
EOF
cat >"$TMP/bin/amixer" <<'EOF'
#!/bin/sh
printf 'amixer %s\n' "$*" >>"$BIRD_TEST_EVENTS"
case "$*" in
	*"cget iface=CARD,name='Headphone Jack'"*)
		[ "$BIRD_TEST_JACK" != fail ] || exit 1
		printf '  : values=%s\n' "$BIRD_TEST_JACK"
		;;
	*"cget name='Speaker Switch'"*)
		[ "$BIRD_TEST_SPEAKER" != fail ] || exit 1
		printf '  : values=%s\n' "$BIRD_TEST_SPEAKER"
		;;
esac
EOF
cat >"$TMP/bin/systemctl" <<'EOF'
#!/bin/sh
printf 'systemctl %s\n' "$*" >>"$BIRD_TEST_EVENTS"
[ "$1" != is-active ] || [ "${BIRD_TEST_ACTIVE:-1}" = 1 ]
EOF
cat >"$TMP/bin/hdmi_sense" <<'EOF'
#!/bin/sh
echo route >>"$BIRD_TEST_EVENTS"
EOF
chmod 0755 "$TMP/bin/systemctl" "$TMP/bin/hdmi_sense"
chmod 0755 "$TMP/bin/volume" "$TMP/bin/pactl" "$TMP/bin/amixer"

sed -e "s#/usr/bin/volume#$TMP/bin/volume#" \
	-e "s#/usr/bin/hdmi_sense#$TMP/bin/hdmi_sense#" \
	-e "s#systemctl#$TMP/bin/systemctl#g" \
	-e "s#pactl#$TMP/bin/pactl#g" \
	-e "s#/usr/bin/amixer#$TMP/bin/amixer#" \
	-e "s#/storage#$TMP/storage#g" "$VOLUME" >"$TMP/volume-test.sh"
chmod 0755 "$TMP/volume-test.sh"
export BIRD_TEST_EVENTS=$TMP/audio-events
export BIRD_TEST_VOLUME=50 BIRD_TEST_MUTE=no

reject_audio_event() {
	if grep -E "$1" "$BIRD_TEST_EVENTS" >&2; then
		echo "unexpected boot audio event matching $1" >&2
		exit 1
	fi
}

run_restore() {
	: >"$BIRD_TEST_EVENTS"
	"$TMP/volume-test.sh" restore >"$TMP/audio-result"
}

# Fixed boot retains Bluetooth and HDMI selection, keeping the saved level
# without issuing a config write, unmuting or touching a nonexistent Master.
: >"$BIRD_TEST_EVENTS"
BIRD_TEST_ACTIVE=0 "$TMP/volume-test.sh" boot
cat >"$TMP/boot.expected" <<'EOF'
systemctl is-active --quiet pipewire-pulse
systemctl start pipewire-pulse
pactl load-module module-switch-on-connect blocklist=DirtyWave_M8|hdmi
pactl -- set-sink-volume @DEFAULT_SINK@ 50%
EOF
cmp "$TMP/boot.expected" "$BIRD_TEST_EVENTS"
# The split boot must produce the same sequence exactly once. The first
# invocation must not restore volume even if the config is missing.
: >"$BIRD_TEST_EVENTS"
mv "$TMP/storage/.config/system/configs/system.cfg" "$TMP/config.saved"
BIRD_TEST_ACTIVE=0 "$TMP/volume-test.sh" boot connect
head -3 "$TMP/boot.expected" >"$TMP/connected.expected"
cmp "$TMP/connected.expected" "$BIRD_TEST_EVENTS"
mv "$TMP/config.saved" "$TMP/storage/.config/system/configs/system.cfg"
"$TMP/volume-test.sh" boot connected
cmp "$TMP/boot.expected" "$BIRD_TEST_EVENTS"
: >"$BIRD_TEST_EVENTS"
if BIRD_TEST_MODULE_FAIL=1 "$TMP/volume-test.sh" boot connect; then
	echo 'premature module failure reported a successful connection' >&2
	exit 1
fi
reject_audio_event 'set-sink-volume'
BIRD_TEST_MODULE_FAIL=1 "$TMP/volume-test.sh" boot
grep -Fxq 'pactl -- set-sink-volume @DEFAULT_SINK@ 50%' "$BIRD_TEST_EVENTS"
# Pulse accepts the module request before the default speaker exists.
# Bound retries and exercise the original failure without host sleeps.
cat >"$TMP/bin/timeout" <<'EOF'
#!/bin/sh
[ "$1 $2" = '--kill-after=1s 2s' ] || exit 2
shift 2
exec "$@"
EOF
cat >"$TMP/bin/sleep" <<'EOF'
#!/bin/sh
printf 'delay %s\n' "$1" >>"$BIRD_TEST_EVENTS"
EOF
chmod +x "$TMP/bin/timeout" "$TMP/bin/sleep"
check_late_sink() {
	failures=$1
	shift
	: >"$BIRD_TEST_EVENTS"
	result=0
	PATH="$TMP/bin:$PATH" BIRD_TEST_LATE_SINK=$failures "$TMP/volume-test.sh" boot "$@" || result=$?
	if [ "${1:-}" = connected ]; then
		reject_audio_event 'load-module|systemctl'
	else
		[ "$(grep -c 'load-module' "$BIRD_TEST_EVENTS")" -eq 1 ]
	fi
	reject_audio_event 'set-sink-mute|^volume '
	if [ "$failures" = 2 ]; then
		[ "$result" -eq 0 ]
		[ "$(grep -c 'set-sink-volume' "$BIRD_TEST_EVENTS")" -eq 3 ]
		[ "$(grep -c '^delay ' "$BIRD_TEST_EVENTS")" -eq 2 ]
	else
		[ "$result" -eq 1 ]
		[ "$(grep -c 'set-sink-volume' "$BIRD_TEST_EVENTS")" -eq 6 ]
		[ "$(grep -c '^delay ' "$BIRD_TEST_EVENTS")" -eq 5 ]
	fi
}
for failures in 2 99; do
	check_late_sink "$failures"
	check_late_sink "$failures" connected
done
: >"$BIRD_TEST_EVENTS"
if grep -Eq '/sys/class/drm|list short sinks|hdmi_sense' "$VOLUME"; then
	printf '%s\n' 'panel audio discovered optional hardware' >&2
	exit 1
fi
sed "s@# BIRD_HDMI_ROUTE@$TMP/bin/hdmi_sense || exit 1@" "$TMP/volume-test.sh" >"$TMP/hdmi.sh"
DEVICE_VOLUME=75 sh "$TMP/hdmi.sh" boot
grep -Fxq route "$BIRD_TEST_EVENTS"
reject_audio_event 'list short sinks'
grep -Fxq 'volume 75' "$BIRD_TEST_EVENTS"
reject_audio_event 'systemctl start'
: >"$BIRD_TEST_EVENTS"
DEVICE_VOLUME=75 sh "$TMP/hdmi.sh" boot connect
reject_audio_event '^route|^volume '
DEVICE_VOLUME=75 sh "$TMP/hdmi.sh" boot connected
[ "$(tail -n 2 "$BIRD_TEST_EVENTS")" = "$(printf 'route\nvolume 75')" ]
: >"$TMP/storage/.config/system/configs/system.cfg"
"$TMP/volume-test.sh" boot
grep -Fxq 'volume 60' "$BIRD_TEST_EVENTS"
printf '%s\n' 'system.audio.volume=50' >"$TMP/storage/.config/system/configs/system.cfg"

# An already-correct speaker route, volume, and mute state must be read-only.
BIRD_TEST_JACK=off; BIRD_TEST_SPEAKER=on
export BIRD_TEST_JACK BIRD_TEST_SPEAKER
run_restore
if grep -Eq ' cset |set-sink-(volume|mute)|^volume ' "$BIRD_TEST_EVENTS"; then
	printf '%s\n' 'correct audio state was rewritten' >&2
	exit 1
fi
grep -Fq 'route=unchanged' "$TMP/audio-result"
grep -Fq 'volume=unchanged' "$TMP/audio-result"

# Non-default saved values must be parsed, not silently replaced by 50. Exercise
# the accepted precedence and ensure matching live audio never invokes restore.
for VOLUME_KEY in global.audio.volume audio.volume system.audio.volume; do
	printf '%s\n' "$VOLUME_KEY=60" \
		>"$TMP/storage/.config/system/configs/system.cfg"
	BIRD_TEST_VOLUME=60
	run_restore
	grep -Fq 'desired_volume=60 current_volume=60 volume=unchanged' \
		"$TMP/audio-result"
	! grep -q '^volume ' "$BIRD_TEST_EVENTS"
done
printf '%s\n' 'global.audio.volume=20' 'audio.volume=30' \
	'system.audio.volume=60' >"$TMP/storage/.config/system/configs/system.cfg"
run_restore
grep -Fq 'desired_volume=60 current_volume=60 volume=unchanged' "$TMP/audio-result"
! grep -q '^volume ' "$BIRD_TEST_EVENTS"
printf '%s\n' 'global.audio.volume=20' 'audio.volume=60' \
	>"$TMP/storage/.config/system/configs/system.cfg"
run_restore
grep -Fq 'desired_volume=60 current_volume=60 volume=unchanged' "$TMP/audio-result"

# A live default of 50 must not conceal a needed restore to saved 60 either.
BIRD_TEST_VOLUME=50
run_restore
grep -Fq 'desired_volume=60 current_volume=50 volume=changed' "$TMP/audio-result"
[ "$(grep -c '^volume restore$' "$BIRD_TEST_EVENTS")" -eq 1 ]

printf '%s\n' 'system.audio.volume=50' \
	>"$TMP/storage/.config/system/configs/system.cfg"
BIRD_TEST_VOLUME=50

# A boot-time headphone mismatch changes only the speaker amplifier. It must
# not wake the suspended PCM sink with a pre-route PulseAudio write.
BIRD_TEST_JACK=on; BIRD_TEST_SPEAKER=on
export BIRD_TEST_JACK BIRD_TEST_SPEAKER
run_restore
[ "$(grep -c ' cset ' "$BIRD_TEST_EVENTS")" -eq 1 ]
if grep -Eq 'set-sink-(volume|mute)|^volume ' "$BIRD_TEST_EVENTS"; then
	printf '%s\n' 'route-only repair woke the PCM sink' >&2
	exit 1
fi
grep -Fq 'route=changed' "$TMP/audio-result"

# Numeric volume and route mute are changed only when they differ.
BIRD_TEST_JACK=off; BIRD_TEST_SPEAKER=on
BIRD_TEST_VOLUME=35; BIRD_TEST_MUTE=yes
export BIRD_TEST_JACK BIRD_TEST_SPEAKER BIRD_TEST_VOLUME BIRD_TEST_MUTE
run_restore
[ "$(grep -c '^volume restore$' "$BIRD_TEST_EVENTS")" -eq 1 ]
[ "$(grep -c 'set-sink-mute @DEFAULT_SINK@ 0' "$BIRD_TEST_EVENTS")" -eq 1 ]
grep -Fq 'volume=changed' "$TMP/audio-result"
grep -Fq 'mute_action=changed' "$TMP/audio-result"

# Unavailable controls are observable but never block unrelated content.
BIRD_TEST_JACK=fail; BIRD_TEST_SPEAKER=fail
BIRD_TEST_VOLUME=50; BIRD_TEST_MUTE=no
export BIRD_TEST_JACK BIRD_TEST_SPEAKER BIRD_TEST_VOLUME BIRD_TEST_MUTE
run_restore
grep -Fq 'route=inspect-failed' "$TMP/audio-result"

# Volume buttons keep their direct accepted path.
: >"$BIRD_TEST_EVENTS"
"$TMP/volume-test.sh" up
[ "$(sed -n '1p' "$BIRD_TEST_EVENTS")" = 'volume up' ]
[ "$(sed -n '2p' "$BIRD_TEST_EVENTS")" = \
	'pactl -- set-sink-mute @DEFAULT_SINK@ 0' ]

# Exercise the exact active MPV migration function in a redirected fixture.
MPV_FUNCTION=$TMP/install-mpv-policy.sh
awk '
	/^install_mpv_input_policy\(\) \{/ { copy=1 }
	/^prepare_fmsx_bios\(\) \{/ { exit }
	copy { print }
' "$RUNNER" | sed \
	-e "s#/flash/bird#$TMP/flash/bird#g" \
	-e "s#/storage#$TMP/storage#g" >"$MPV_FUNCTION"
mkdir -p "$TMP/flash/bird"
printf '%s\n' 'VOLUME_UP ignore' >"$TMP/flash/bird/mpv-input.conf"
cat >"$TMP/storage/.config/mpv/watch_later/AUDIO" <<'EOF'
# audio state
start=12.500000
aid=no
volume=27.000000
speed=1.250000
EOF
cat >"$TMP/storage/.local/state/mpv/watch_later/VIDEO" <<'EOF'
# video state
start=33.000000
sid=2
mute=yes
EOF

. "$MPV_FUNCTION"
install_mpv_input_policy
grep -Eq '^save-position-on-quit=yes$' "$TMP/storage/.config/mpv/mpv.conf"
grep -Eq '^watch-later-options=start$' "$TMP/storage/.config/mpv/mpv.conf"
grep -Eq '^start=12\.500000$' "$TMP/storage/.config/mpv/watch_later/AUDIO"
grep -Eq '^start=33\.000000$' "$TMP/storage/.local/state/mpv/watch_later/VIDEO"
if grep -Eq '^(aid|vid|sid|volume|mute|speed)=' \
	"$TMP/storage/.config/mpv/watch_later/AUDIO" \
	"$TMP/storage/.local/state/mpv/watch_later/VIDEO"; then
	printf '%s\n' 'legacy non-position MPV state survived migration' >&2
	exit 1
fi
[ -e "$TMP/storage/.config/mpv/.bird-watch-later-start-only-v1" ]

printf '%s\n' 'stock-root media/audio policy tests passed'
