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
	get-default-sink)
		count=$(grep -c '^pactl get-default-sink' "$BIRD_TEST_EVENTS")
		case "${BIRD_TEST_ROUTE:-speaker}:$count" in
			queued:*)
				for i in $(seq 1 200); do
					if grep -qx joining "$BIRD_TEST_EVENTS"; then
						echo speaker
						exit 0
					fi
					/bin/sleep 0.01
				done
				exit 1 ;;
			missing:*) exit 1 ;;
			late:1) echo @DEFAULT_SINK@ ;;
			late:2) echo auto_null ;;
			late:3) exit 1 ;;
			late:*) echo audio.volume=35 >"$BIRD_TEST_CONFIG"; echo headphones ;;
			*) echo speaker ;;
		esac ;;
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
	-e "s#/run/bird#$TMP/run/bird#g" \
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
if [ "$1 $2" = '2s flock' ]; then shift; exec "$@"; fi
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
# Boot starts the worker only after joining the connector. Verify that a
# placeholder and a missing default never absorb the saved volume. Changing
# volume while waiting must supersede the value at dispatch.
export BIRD_TEST_CONFIG=$TMP/storage/.config/system/configs/system.cfg
mkdir -p "$TMP/run/bird"
cat >"$TMP/bin/flock" <<'EOF'
#!/usr/bin/env python3
import fcntl, os, sys
if sys.argv[1:] == ['-s', '7']:
    with open(os.environ['BIRD_TEST_EVENTS'], 'a') as log:
        print('joining', file=log)
    fcntl.flock(7, fcntl.LOCK_SH)
else:
    assert sys.argv[1:] == ['-n', '7']
    fcntl.flock(7, fcntl.LOCK_EX | fcntl.LOCK_NB)
EOF
chmod +x "$TMP/bin/flock"
for route in late missing; do
	: >"$BIRD_TEST_EVENTS"
	PATH="$TMP/bin:$PATH" BIRD_TEST_ROUTE=$route "$TMP/volume-test.sh" boot connected \
		>"$TMP/route.log"
	for i in $(seq 1 200); do
		[ -e "$TMP/run/bird/boot-volume-pending" ] || break
		sleep 0.01
	done
	[ ! -e "$TMP/run/bird/boot-volume-pending" ]
	reject_audio_event 'load-module|systemctl|set-sink-mute|^volume |set-sink-volume (auto_null|@DEFAULT_SINK@)'
	if [ "$route" = late ]; then
		[ "$(grep -c '^pactl get-default-sink' "$BIRD_TEST_EVENTS")" = 4 ]
		grep -Fxq 'pactl -- set-sink-volume headphones 35%' "$BIRD_TEST_EVENTS"
		[ "$(grep -c 'set-sink-volume' "$BIRD_TEST_EVENTS")" = 1 ]
		grep -q '^Bird boot volume applied uptime=' "$TMP/route.log"
	else
		[ "$(grep -c '^pactl get-default-sink' "$BIRD_TEST_EVENTS")" = 6 ]
		reject_audio_event 'set-sink-volume'
		grep -Fxq 'Bird autostart step failed: boot-volume status=1' "$TMP/route.log"
	fi
done
# The coordinator must return while the real sink is still unavailable.
# The first app joins the existing worker before checking volume and mute.
printf '%s\n' 'system.audio.volume=50' >"$BIRD_TEST_CONFIG"
: >"$BIRD_TEST_EVENTS"
PATH="$TMP/bin:$PATH" BIRD_TEST_ROUTE=queued "$TMP/volume-test.sh" boot connected \
	>"$TMP/route.log"
PATH="$TMP/bin:$PATH" BIRD_TEST_JACK=off BIRD_TEST_SPEAKER=on \
	"$TMP/volume-test.sh" restore >"$TMP/restore.log"
grep -E '^joining|^pactl -- set-sink-volume|^pactl get-sink-volume' "$BIRD_TEST_EVENTS" \
	>"$TMP/join.actual"
printf '%s\n' joining 'pactl -- set-sink-volume speaker 50%' \
	'pactl get-sink-volume @DEFAULT_SINK@' >"$TMP/join.expected"
cmp "$TMP/join.expected" "$TMP/join.actual"
rmdir "$TMP/run/bird"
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

# Exercise the real media dispatch on success, cancellation and failure.
# Even a file resembling an old bookmark need not belong to the player.
python3 -B - "$RUNNER" "$TMP/storage" <<'PY'
from pathlib import Path
import os
import subprocess
import sys

runner = Path(sys.argv[1]).read_text()
for obsolete in ("install_mpv_input_policy", "/storage/.config/mpv",
                 "/storage/.local/state/mpv", ".bird-watch-later"):
    assert obsolete not in runner
start = runner.index("run_selected() {")
run = runner[start:runner.index("\n}", start) + 2]
root = Path(sys.argv[2])
cfg = root / ".config/mpv"
(cfg / "mpv.conf").write_bytes(b"volume=73\n[custom]\nsave-position-on-quit=no")
(cfg / "custom").write_text("SPACE seek 66\n")
(cfg / "input.conf").symlink_to("custom")
for directory in (cfg, root / ".local/state/mpv"):
    later = directory / "watch_later"
    (later / ("C" * 32)).write_bytes(b"# audio\nstart=12.500000\naid=no\nfuture=keep\n")
    (later / "unrelated").write_bytes(b"personal notes\n")
    (later / "manual").write_bytes(b"start=3\nmute=yes\n")
    (later / "alias").symlink_to("manual")

def snapshot():
    def content(p):
        if p.is_symlink():
            return os.readlink(p)
        if p.is_file():
            return p.read_bytes()
    return {p: (p.lstat().st_ino, p.lstat().st_mtime_ns, content(p))
            for p in root.rglob("*")}

before = snapshot()
for status in (0, 130, 1, 0):
    result = subprocess.run(["bash", "-eu", "-c", run.replace("/storage", str(root)) + """
SESSION_MODE=content KIND=6 DISPLAY_PATH=kiosk MPV_PLAYER='player path'
CONTENT='My movie.mp4'
run_managed() {
    [[ "$#" = 3 && $1 = "$MPV_PLAYER" && $2 = "$CONTENT" && $3 = kiosk ]] || exit 99
    echo launch
    return "$CODE"
}
run_selected
"""], env=dict(os.environ, CODE=str(status)), stdout=subprocess.PIPE)
    assert result.returncode == status and result.stdout == b"launch\n"
    assert snapshot() == before
PY

cc -std=c11 -Wall -Wextra -Werror "$ROOT/kernel/rocknix/tests/mpv-position-host.c" \
	-o "$TMP/mpv-position-test"
mkdir "$TMP/bookmarks"
(cd "$TMP/bookmarks" && "$TMP/mpv-position-test")

printf '%s\n' 'stock-root media/audio policy tests passed'
