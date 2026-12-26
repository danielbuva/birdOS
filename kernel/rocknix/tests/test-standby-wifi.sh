#!/bin/bash
# The radio's rest in standby, on a pretend rfkill file.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
[ "$(uname)" = Linux ] || { echo 'SKIP: needs Linux'; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/standby-wifi.XXXXXX")
trap 'rm -rf -- "$TMP"' EXIT
cc -std=gnu11 -Wall -Wextra -Werror -I"$ROOT/tools/system" \
	-o "$TMP/test" "$ROOT/kernel/rocknix/tests/wifi-rest-host.c"
cd "$TMP" && ./test
