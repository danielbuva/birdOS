#!/bin/bash
# Host regression coverage for the exact post-frame coordinator sequence.

set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
SCRIPT=$ROOT/kernel/rocknix/stock-root/bird-autostart
FIXED_SWAY=$ROOT/kernel/rocknix/stock-root/bird-fixed-sway.sh
FIXED_PLATFORM=$ROOT/kernel/rocknix/stock-root/bird-fixed-platform.sh
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-fixed-autostart.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

FLASH=$TMP/flash
AUTOSTART=$TMP/autostart
CUSTOM=$TMP/custom
BIN=$TMP/bin
EVENTS=$TMP/events
BOOTLOG=$TMP/boot.log
mkdir -p "$FLASH" "$AUTOSTART/quirks/platforms/H700" \
	"$AUTOSTART/common" "$CUSTOM" "$BIN"
: >"$EVENTS"
: >"$BOOTLOG"

sh -n "$FIXED_SWAY" "$FIXED_PLATFORM"
grep -Fq 'output DSI-1 transform 0' "$FIXED_SWAY"
grep -Fq 'WLR_DRM_DEVICES=/dev/dri/card1' "$FIXED_SWAY"
grep -Fq 'WLR_BACKENDS=drm,libinput' "$FIXED_SWAY"
grep -Fq 'DEVICE_TEMP_SENSOR="/sys/devices/virtual/thermal/thermal_zone2/temp"' \
	"$FIXED_PLATFORM"
grep -Fq 'CPU_FREQ=("/sys/devices/system/cpu/cpufreq/policy0")' \
	"$FIXED_PLATFORM"
grep -Fq 'GPU_FREQ=("/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu")' \
	"$FIXED_PLATFORM"
if grep -Eq 'for .*card|/sys/class/drm/.*[*]|lsblk|udevadm' \
	"$FIXED_SWAY" "$FIXED_PLATFORM"; then
	printf '%s\n' 'fixed platform helpers regained generic hardware discovery' >&2
	exit 1
fi

make_step() {
	STEP_PATH=$1
	STEP_NAME=$2
	STEP_STATUS=${3:-0}
	printf '#!/bin/sh\nprintf "%%s\\n" "%s" >>"$BIRD_TEST_EVENTS"\nexit %s\n' \
		"$STEP_NAME" "$STEP_STATUS" >"$STEP_PATH"
	chmod 0755 "$STEP_PATH"
}

make_step "$FLASH/bird-fixed-platform.sh" fixed-platform
make_step "$FLASH/090-ui_service" ui-selection
make_step "$FLASH/bird-fixed-gpu-overclock.sh" gpu-overclock
make_step "$FLASH/bird-fixed-controller.sh" controller
make_step "$FLASH/bird-fixed-setup.sh" setup 7
make_step "$FLASH/bird-fixed-logging.sh" logging
printf '#!/bin/sh\nprintf "performance-%%s\\n" "$1" >>"$BIRD_TEST_EVENTS"\n' \
	>"$FLASH/bird-fixed-performance.sh"
chmod 0755 "$FLASH/bird-fixed-performance.sh"
make_step "$FLASH/bird-restore-suspend-policy.sh" suspend-policy
make_step "$FLASH/bird-fixed-pico8.sh" pico8
make_step "$FLASH/bird-fixed-rumble.sh" rumble
cat >"$FLASH/bird-volume.sh" <<'EOF'
#!/bin/sh
[ "$*" = boot ] || exit 1
printf 'audio\n' >>"$BIRD_TEST_EVENTS"
EOF
chmod 0755 "$FLASH/bird-volume.sh"
make_step "$FLASH/bird-fixed-turbo.sh" turbo-mode
make_step "$FLASH/bird-fixed-sway.sh" fixed-sway
make_step "$FLASH/999-export" application-ready
make_step "$CUSTOM/010-first" custom-first
make_step "$CUSTOM/020-second" custom-second

printf '#!/bin/sh\nprintf "performance\\n" >>"$BIRD_TEST_EVENTS"\n' \
	>"$BIN/performance"
chmod 0755 "$BIN/performance"

export BIRD_TEST_EVENTS=$EVENTS
export BIRD_PREPARED=$TMP/prepared BIRD_CPU_POLICY=$TMP/policy0
export BIRD_CODEC_UNIT=$TMP/bird-codec.service
export BIRD_USB_KEYS=$TMP/usb-keys BIRD_AUTOSTART_TRACE_FLAG=$TMP/trace
PATH=$BIN:$PATH \
BIRD_FLASH_ROOT=$FLASH \
BIRD_AUTOSTART_ROOT=$AUTOSTART \
BIRD_CUSTOM_ROOT=$CUSTOM \
BIRD_BOOTLOG=$BOOTLOG \
	"$SCRIPT"

cat >"$TMP/expected" <<'EOF'
performance
fixed-platform
ui-selection
gpu-overclock
controller
setup
logging
performance-prepare
suspend-policy
pico8
rumble
audio
turbo-mode
fixed-sway
application-ready
custom-first
custom-second
performance-governor
EOF
cmp "$TMP/expected" "$EVENTS"

# The USB developer link is the last step, and only with the owner's key.
printf '#!/bin/sh\nprintf "usb-link-%%s\\n" "$1" >>"$BIRD_TEST_EVENTS"\n' \
	>"$FLASH/bird-usb-link.sh"
chmod 0755 "$FLASH/bird-usb-link.sh"
for CASE in absent empty present; do
	rm -f "$TMP/usb-keys"
	[ "$CASE" = absent ] || : >"$TMP/usb-keys"
	[ "$CASE" != present ] || printf 'key\n' >"$TMP/usb-keys"
	: >"$EVENTS"
	PATH=$BIN:$PATH \
	BIRD_FLASH_ROOT=$FLASH \
	BIRD_AUTOSTART_ROOT=$AUTOSTART \
	BIRD_CUSTOM_ROOT=$CUSTOM \
	BIRD_BOOTLOG=$BOOTLOG \
	BIRD_USB_KEYS=$TMP/usb-keys \
		"$SCRIPT"
	if [ "$CASE" = present ]; then
		[ "$(tail -n 1 "$EVENTS")" = usb-link-start ]
	else
		cmp "$TMP/expected" "$EVENTS"
	fi
done
grep -Fxq 'Bird autostart step failed: setup status=7' "$BOOTLOG"
[ ! -e "$TMP/start.games" ]
! grep -q 'Bird autostart timing' "$BOOTLOG"

coordinator() {
	PATH=$BIN:$PATH BIRD_FLASH_ROOT=$FLASH BIRD_CUSTOM_ROOT=$CUSTOM \
	BIRD_BOOTLOG=$BOOTLOG BIRD_USB_KEYS=$TMP/absent "$SCRIPT" "$@"
}

# A failed oneshot must invalidate any earlier success and allow a full
# synchronous retry. No user hooks, audio or publication in the first job.
sed -n '2,7p' "$TMP/expected" >"$TMP/early"
printf 'bird-fixed-autostart-v2\n' >"$BIRD_PREPARED"
: >"$EVENTS"
coordinator --prepare
cmp "$TMP/early" "$EVENTS"
[ ! -f "$BIRD_PREPARED" ]
: >"$EVENTS"
coordinator
cmp "$TMP/expected" "$EVENTS"

# Truncated or unrelated handoffs also use the synchronous path.
make_step "$FLASH/bird-fixed-setup.sh" setup
for marker in bird-fixed-autostart-v2 'wrong-version\n'; do
	printf '%b' "$marker" >"$BIRD_PREPARED"
	: >"$EVENTS"
	coordinator
	cmp "$TMP/expected" "$EVENTS"
done

# One successful preparation is consumed by exactly one graphical job.
mkdir "$BIRD_CPU_POLICY"
: >"$BIRD_CPU_POLICY/scaling_governor"
: >"$EVENTS"
coordinator --prepare
cmp "$TMP/early" "$EVENTS"
grep -Fxq bird-fixed-autostart-v2 "$BIRD_PREPARED"
coordinator
tail -n +2 "$TMP/expected" >"$TMP/direct"
cmp "$TMP/direct" "$EVENTS"
grep -Fxq performance "$BIRD_CPU_POLICY/scaling_governor"
[ ! -e "$BIRD_PREPARED" ]
: >"$EVENTS"
coordinator
cmp "$TMP/direct" "$EVENTS"

# The early game contract needs a configured card whose later steps have
# nothing left to rewrite. A failed preparation must withdraw it.
export BIRD_PROFILE_CONTRACT=$TMP/profile-contract BIRD_PROFILE_DIR=$TMP/profile.d
export BIRD_SYSTEM_CONFIG=$TMP/system.cfg BIRD_RUNNER_STATES=$TMP/content-runner-
mkdir "$BIRD_PROFILE_DIR"
: >"$BIRD_PROFILE_DIR/999-export"
: >"$BIRD_PROFILE_DIR/095-sway"
printf 'DEVICE_HAS_DUAL_SCREEN=false\n' >"$BIRD_PROFILE_DIR/080-dual_screen_mode"
sed "s|/proc/uptime|$TMP/contract-uptime|g" "$SCRIPT" >"$TMP/contract-script"
printf '4.10 0.00\n' >"$TMP/contract-uptime"
chmod +x "$TMP/contract-script"
published() {
	printf '%b' "$1" >"$BIRD_SYSTEM_CONFIG"
	(SCRIPT=$TMP/contract-script; coordinator --prepare)
	[ -f "$BIRD_PROFILE_CONTRACT" ]
}
published 'audio.volume=60\nsystem.suspendmode=off\n'
printf 'contract_revision=bird-profiles-v1\npublished_uptime=4.10\n' | cmp - "$BIRD_PROFILE_CONTRACT"
for config in '' 'audio.volume=60\n' 'system.suspendmode=off\n' 'audio.volume=\nsystem.suspendmode=off\n' \
	'audio.volume=60\nsystem.suspendmode=mem\n' 'audio.volume=60\nsystem.suspendmode=off\nsystem.suspendmode=off\n'; do
	if published "$config"; then
		printf 'early game contract accepted: %s\n' "$config" >&2
		exit 1
	fi
done
published 'audio.volume=60\nsystem.suspendmode=off\n'
make_step "$FLASH/bird-fixed-setup.sh" setup 7
if published 'audio.volume=60\nsystem.suspendmode=off\n'; then exit 1; fi
make_step "$FLASH/bird-fixed-setup.sh" setup
# The governor belongs to a running session until it returns.
: >"$BIRD_RUNNER_STATES"token.state
: >"$EVENTS"
coordinator
[ "$(grep -c performance-governor "$EVENTS")" = 0 ]
rm "$BIRD_RUNNER_STATES"token.state

# Prove overlap in both directions. The connector needs the performance
# step to start, and the latter waits for the connector. The audio step
# cannot finish until rumble has run and the connector has exited.
cp "$FLASH/bird-fixed-performance.sh" "$TMP/perf"
cp "$FLASH/bird-volume.sh" "$TMP/volume"
cat >"$FLASH/bird-fixed-performance.sh" <<'EOF'
#!/bin/bash
echo "performance-$1" >>"$BIRD_TEST_EVENTS"
[ "$1" = prepare ] || exit 0
for ((i=0; i<200; ++i)); do
	[ ! -f "$BIRD_TEST_EVENTS.connect" ] || exit 0
	sleep .01
done
echo timeout >>"$BIRD_TEST_EVENTS"
EOF
cat >"$FLASH/bird-volume.sh" <<'EOF'
#!/bin/bash
[ "$1" = boot ] || exit 2
case "${2:-}" in
	connect)
		: >"$BIRD_TEST_EVENTS.connect"
		for ((i=0; i<200; ++i)); do
			if grep -qx rumble "$BIRD_TEST_EVENTS"; then
				echo "$CONNECT_STATUS" >"$BIRD_TEST_EVENTS.done"
				exit "$CONNECT_STATUS"
			fi
			sleep .01
		done
		exit 2 ;;
	connected) [ "$(cat "$BIRD_TEST_EVENTS.done")" = 0 ] || exit 3 ;;
	'') [ "$(cat "$BIRD_TEST_EVENTS.done")" = 1 ] || exit 4 ;;
	*) exit 5 ;;
esac
echo audio >>"$BIRD_TEST_EVENTS"
EOF
: >"$BIRD_CODEC_UNIT"
for CONNECT_STATUS in 0 1; do
	export CONNECT_STATUS
	rm -f "$EVENTS.connect" "$EVENTS.done"
	: >"$EVENTS"
	coordinator --prepare
	[ ! -e "$EVENTS.connect" ]
	coordinator
	cmp "$TMP/direct" "$EVENTS"
done
cp "$TMP/perf" "$FLASH/bird-fixed-performance.sh"
cp "$TMP/volume" "$FLASH/bird-volume.sh"
rm "$BIRD_CODEC_UNIT"

# Trace collection is opt-in and uses builtins only.
: >"$BIRD_AUTOSTART_TRACE_FLAG"
printf '4.13 0.00\n' >"$TMP/uptime"
sed "s|/proc/uptime|$TMP/uptime|g" "$SCRIPT" >"$TMP/trace-script"
SCRIPT=$TMP/trace-script
chmod +x "$SCRIPT"
coordinator --prepare
grep -Fxq 'Bird autostart timing step=setup start=4.13 end=4.13 status=0' "$BOOTLOG"
[ "$(grep -c 'Bird autostart timing' "$BOOTLOG")" = 6 ]
SCRIPT=$ROOT/kernel/rocknix/stock-root/bird-autostart

grep -q '^BIRD_AUTOSTART_REVISION=bird-fixed-autostart-v2$' "$SCRIPT"
if grep -Eq 'autostart/(common|quirks)/[*]|common/001-(controller|setup)|start[.]games|(^|[^[:alnum:]_])date([^[:alnum:]_]|$)|tocon|systemctl' \
	"$SCRIPT"; then
	printf '%s\n' 'fixed coordinator regained generic discovery or helpers' >&2
	exit 1
fi
if grep -Eq 'common/008-perfmode|common/020-rumble|common/095-turbo-mode|400-set_gpu_overclock|get_setting system.cpugovernor' \
	"$SCRIPT"; then
	printf '%s\n' 'generic performance or rumble policy returned' >&2
	exit 1
fi

# The opt-in prewarm must stay off the boot path and stop for a launch.
sed -n '/^prewarm_cancelled() {/,/^}/p;/^prewarm() {/,/^}/p' "$SCRIPT" \
	>"$TMP/prewarm.sh"
head -c 3000000 /dev/zero >"$TMP/prewarm.big"
bash -c '
	# The production functions use the RG34XX-SP procfs and Linux stat.
	cut() { [ "$5" = /proc/uptime ] && printf "1.00\n"; }
	stat() { [ "$1:$2" = -c:%s ] && wc -c <"$3"; }
	. "$1/prewarm.sh"
	BOOTLOG=$1/prewarm.log PREWARM_DELAY=0
	PREWARM_FILES="$1/prewarm.big $1/prewarm.missing" PREWARM_STOP=$1/prewarm.stop
	prewarm
	: >"$1/prewarm.stop"
	prewarm
' prewarm "$TMP"
grep -q '^Bird prewarm complete ' "$TMP/prewarm.log"
grep -q '^Bird prewarm cancelled ' "$TMP/prewarm.log"
grep -q 'prewarm >/dev/null 2>&1 </dev/null &$' "$SCRIPT"
grep -q 'nice -n 19 dd ' "$SCRIPT"

printf '%s\n' 'stock-root fixed autostart tests passed'
