#!/bin/sh
# Tools > Wi-Fi screen (launcher/bird-wifi-screen.h): host behaviour, and
# a build without Wi-Fi that is byte for byte the input tester without it.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-wifi-screen.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
SOURCE=$ROOT/launcher/bird-input-tester.c
SCREEN=$ROOT/launcher/bird-wifi-screen.h

grep -Fq '#include "bird-wifi-screen.h"' "$SOURCE"
grep -Fq '#define WIFI_HELPER "/flash/bird/bird-network.sh"' "$SCREEN"
# The password reaches the helper on stdin only.
if grep -n 'wifi_argv\[[0-9]\] *= *screen->password' "$SCREEN"; then
	printf '%s\n' 'the password must never be a command-line argument' >&2
	exit 1
fi

CC=${CC:-clang}
check_wifi_screen() {
    "$CC" -std=c11 -O1 -fsanitize=address,undefined -fno-sanitize-recover=undefined \
        -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable -Wno-macro-redefined \
        -I "$ROOT/launcher" "$@" \
        "$ROOT/kernel/rocknix/tests/wifi-screen-host.c" -o "$TMP/wifi-screen-host"
    "$TMP/wifi-screen-host"
}
# The Linux cloud sandbox may refuse LeakSanitizer's process inspection.
# Probe an independent clean binary, not the Wi-Fi test. Retain ASan/UBSan,
# every assertion and the cross-build checks; report the absent facility.
printf 'int main(void) { return 0; }\n' | "$CC" -std=c11 -O1 \
    -fsanitize=address,undefined -fno-sanitize-recover=undefined \
    -x c - -o "$TMP/sanitizer-control"
leak_unavailable=no
status=0
"$TMP/sanitizer-control" >"$TMP/sanitizer-control.log" 2>&1 || status=$?
if [ "$status" -ne 0 ]; then
    if [ "$status" -eq 1 ] &&
       grep -Fq 'LeakSanitizer has encountered a fatal error' "$TMP/sanitizer-control.log" &&
       grep -Fq 'LeakSanitizer does not work under ptrace' "$TMP/sanitizer-control.log" &&
       ! grep -Eq 'ERROR: AddressSanitizer|runtime error:' "$TMP/sanitizer-control.log"; then
        leak_unavailable=yes
        export ASAN_OPTIONS="${ASAN_OPTIONS:+$ASAN_OPTIONS:}detect_leaks=0"
    else
        cat "$TMP/sanitizer-control.log" >&2
        exit "$status"
    fi
fi

check_wifi_screen
for device in rg35xxsp rgcubexx; do
    check_wifi_screen "-DBIRD_CONTRACT_HEADER=\"$ROOT/devices/$device/bird-device-contract.h\""
done

# The device build, with and without Wi-Fi, when an AArch64 toolchain exists.
FLAGS='--target=aarch64-linux-gnu -mcpu=cortex-a53 -Os -ffreestanding -ffunction-sections -fdata-sections -fno-builtin -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -fno-ident -fvisibility=hidden -nostdlib -Wall -Wextra -Werror'
if "$CC" $FLAGS -I "$ROOT/launcher" -c "$SOURCE" -o "$TMP/with.o" 2>/dev/null &&
	"$CC" $FLAGS -DBIRD_NO_WIFI -I "$ROOT/launcher" -c "$SOURCE" -o "$TMP/without.o"; then
	if nm "$TMP/without.o" 2>/dev/null | grep -q wifi; then
		printf '%s\n' 'BIRD_NO_WIFI must leave no Wi-Fi code' >&2
		exit 1
	fi
	printf '%s\n' 'ok - AArch64 builds with and without Wi-Fi'
else
	printf '%s\n' 'skip - no AArch64 clang target on this host'
fi
printf '%s\n' 'wifi screen: ok'
if [ "$leak_unavailable" = yes ]; then
    printf '%s\n' 'SKIP: LeakSanitizer control cannot inspect processes on this host'
    exit 77
fi
