#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-fixed-controls.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

CONTROL_SOURCE=$ROOT/kernel/rocknix/stock-root/bird-fixed-controls.c
OSD_SOURCE=$ROOT/kernel/rocknix/stock-root/bird-control-osd.sh
grep -Fq '#define VOLUME_PROGRAM "/flash/bird/bird-volume.sh"' "$CONTROL_SOURCE"
grep -Fq '#define OSD_PROGRAM "/flash/bird/bird-control-osd.sh"' "$CONTROL_SOURCE"
grep -Fq '#define SUSPEND_PROGRAM "/flash/bird/bird-suspend.sh"' "$CONTROL_SOURCE"
grep -Fq '#define BOOT_ID_PATH "/proc/sys/kernel/random/boot_id"' "$CONTROL_SOURCE"
grep -Fq '"\tdecision\t"' "$CONTROL_SOURCE"
grep -Fq '"\tprovider_active\t"' "$CONTROL_SOURCE"
grep -Fq '"\tbl_power\t"' "$CONTROL_SOURCE"
grep -Fq 'O_RDONLY | O_NONBLOCK | O_CLOEXEC' "$CONTROL_SOURCE"
grep -Fq '#define EXIT_HELPER "/flash/bird/bird-fixed-control-exit.sh"' \
	"$CONTROL_SOURCE"

bash -n "$OSD_SOURCE"
grep -Fq '[ -n "$(pgrep -x sway 2>/dev/null)" ] || exit 0' "$OSD_SOURCE"
grep -Fq 'VALUE=$(get_setting audio.volume)' "$OSD_SOURCE"
grep -Fq '/usr/bin/mako-notify "$LABEL: $VALUE%" -no-es' "$OSD_SOURCE"
grep -Fq 'BACKLIGHT=${BIRD_OSD_BACKLIGHT:-/sys/class/backlight/backlight}' \
	"$OSD_SOURCE"
grep -Fq 'VALUE=$(((RAW * 100 + MAX / 2) / MAX))' "$OSD_SOURCE"

# Compositor-free RetroArch sessions receive the message over RetroArch's UDP
# command interface; the kiosk compositor receives a unix datagram.
OSD_CASE=$TMP/osd
mkdir -p "$OSD_CASE/backlight"
printf '%s\n' 150 >"$OSD_CASE/backlight/brightness"
printf '%s\n' 300 >"$OSD_CASE/backlight/max_brightness"
printf '%s\n' 'get_setting() { printf "%s\n" 40; }' >"$OSD_CASE/functions"
printf '%s\n' retroarch >"$OSD_CASE/target"
python3 - "$OSD_CASE" <<'PY' &
import socket, sys, os
case = sys.argv[1]
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", 0))
open(os.path.join(case, "port.tmp"), "w").write(str(s.getsockname()[1]))
os.rename(os.path.join(case, "port.tmp"), os.path.join(case, "port"))
s.settimeout(10)
got = []
for _ in range(2):
    got.append(s.recv(256).decode())
open(os.path.join(case, "udp"), "w").write("\n".join(got) + "\n")
PY
OSD_LISTENER=$!
COUNT=0
while [ ! -s "$OSD_CASE/port" ] && [ "$COUNT" -lt 500 ]; do
	COUNT=$((COUNT + 1)); sleep 0.01
done
for KIND in volume brightness; do
	BIRD_OSD_TARGET=$OSD_CASE/target \
	BIRD_OSD_FUNCTIONS=$OSD_CASE/functions \
	BIRD_OSD_BACKLIGHT=$OSD_CASE/backlight \
	BIRD_RETROARCH_COMMAND_PORT=$(cat "$OSD_CASE/port") \
		bash "$OSD_SOURCE" "$KIND"
done
wait "$OSD_LISTENER"
[ "$(cat "$OSD_CASE/udp")" = 'SHOW_MSG Volume: 40%
SHOW_MSG Brightness: 50%' ]

if command -v socat >/dev/null 2>&1; then
	printf '%s\n' kiosk >"$OSD_CASE/target"
	KIOSK_NAME=bird-kiosk-osd-test-$$
	python3 - "$OSD_CASE" "$KIOSK_NAME" <<'PY' &
import os, socket, sys
case, name = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
s.bind("\0" + name)
open(os.path.join(case, "kiosk.bound"), "w").close()
s.settimeout(10)
got = [s.recv(64).decode() for _ in range(2)]
open(os.path.join(case, "kiosk"), "w").write("".join(got))
PY
	KIOSK_LISTENER=$!
	COUNT=0
	while [ ! -e "$OSD_CASE/kiosk.bound" ] && [ "$COUNT" -lt 500 ]; do
		COUNT=$((COUNT + 1)); sleep 0.01
	done
	for KIND in volume brightness; do
		BIRD_OSD_TARGET=$OSD_CASE/target \
		BIRD_OSD_FUNCTIONS=$OSD_CASE/functions \
		BIRD_OSD_BACKLIGHT=$OSD_CASE/backlight \
		BIRD_KIOSK_OSD_SOCKET=$KIOSK_NAME \
			bash "$OSD_SOURCE" "$KIND"
	done
	wait "$KIOSK_LISTENER"
	[ "$(cat "$OSD_CASE/kiosk")" = 'Volume 40
Brightness 50' ]
fi

NONEXEC=$TMP/non-executable
printf '%s\n' '#!/bin/sh' 'exit 0' >"$NONEXEC"
chmod 0644 "$NONEXEC"

CC=${CC:-clang}
"$CC" -std=c11 -O1 -Wall -Wextra -Werror \
	-Wno-unused-function -Wno-macro-redefined \
	-I "$ROOT/launcher" \
	"$ROOT/kernel/rocknix/tests/fixed-controls-host.c" \
	-o "$TMP/fixed-controls-host"
"$TMP/fixed-controls-host" "$NONEXEC"
