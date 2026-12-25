#!/bin/sh
# Run the power worker's own loop with simulated supplies, LEDs, cable
# events and standby. Only the syscall and entry stubs are replaced.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-powerstate.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
SOURCE=${1:-$ROOT/launcher/bird-powerstate.c}
sed -e '/^static long syscall6(/,/^}/d' -e '/^__attribute__((naked/,$d' \
	"$SOURCE" >"$TMP/worker.inc"
${CC:-cc} -std=gnu11 -O1 -Wall -Wextra -Werror -Wno-unused-function -I"$TMP" -I"$ROOT/launcher" \
	"$ROOT/kernel/rocknix/tests/powerstate-host.c" -o "$TMP/power"
shift $(( $# > 0 ))
"$TMP/power" "$@"
# The charger start (docs/CHARGER_START.md), switched off today.
${CC:-cc} -std=gnu11 -O1 -Wall -Wextra -Werror -Wno-unused-function -DBIRD_CHARGER_START=1 -I"$TMP" -I"$ROOT/launcher" \
	"$ROOT/kernel/rocknix/tests/powerstate-host.c" -o "$TMP/power-charger"
"$TMP/power-charger" "$@"
