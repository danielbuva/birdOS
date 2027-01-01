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

# RetroArch and the kiosk get a datagram from the controls helper itself
# (fixed-controls-host.c). The script serves an on-demand Sway session.
OSD_CASE=$TMP/osd
mkdir -p "$OSD_CASE/backlight"
printf '%s\n' 150 >"$OSD_CASE/backlight/brightness"
printf '%s\n' 300 >"$OSD_CASE/backlight/max_brightness"
printf '%s\n' 'get_setting() { printf "%s\n" 40; }' >"$OSD_CASE/functions"
printf '%s\n' '#!/bin/sh' "echo \"\$*\" >>'$OSD_CASE/shown'" >"$OSD_CASE/notify"
chmod 755 "$OSD_CASE/notify"
for KIND in volume brightness other; do
	BIRD_OSD_NOTIFY=$OSD_CASE/notify \
	BIRD_OSD_FUNCTIONS=$OSD_CASE/functions \
	BIRD_OSD_BACKLIGHT=$OSD_CASE/backlight \
		bash "$OSD_SOURCE" "$KIND"
done
[ "$(cat "$OSD_CASE/shown")" = 'Volume: 40% -no-es
Brightness: 50% -no-es' ]
grep -Fq '#define KIOSK_SOCKET "bird-kiosk-osd"' "$CONTROL_SOURCE"
grep -Fq '#define OSD_SOCKET_NAME "bird-kiosk-osd"' "$ROOT/kernel/rocknix/stock-root/bird-kiosk.c"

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
"$CC" -std=c11 -O1 -Wall -Wextra -Werror \
    -Wno-unused-function -Wno-macro-redefined \
    -I "$ROOT/launcher" -DBIRD_CONTRACT_HEADER="\"$ROOT/devices/rg35xxsp/bird-device-contract.h\"" \
    "$ROOT/kernel/rocknix/tests/fixed-controls-host.c" \
    -o "$TMP/fixed-controls-sp"
"$TMP/fixed-controls-sp" "$NONEXEC"
