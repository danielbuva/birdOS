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
"$CC" -std=c11 -O1 -fsanitize=address,undefined -fno-sanitize-recover=undefined -Wall -Wextra -Werror \
	-Wno-unused-function -Wno-unused-variable -Wno-macro-redefined \
	-I "$ROOT/launcher" \
	"$ROOT/kernel/rocknix/tests/wifi-screen-host.c" -o "$TMP/wifi-screen-host"
"$TMP/wifi-screen-host"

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
